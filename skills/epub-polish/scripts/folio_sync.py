#!/usr/bin/env python3
"""
Folio <-> epub-polish bridge CLI.

Connects to the personal Folio service over an authorized SSH session
(default host: `nas`, remote loopback `127.0.0.1:18090`) using Python's
standard library only.

By default (`--transport auto` / `ssh-exec`), requests are bridged over a
single persistent SSH stdio helper directly to `127.0.0.1:18090` on the host,
which starts in <1s and works even when the SSH key sets `no-port-forwarding`.
Use `--transport tunnel` for local `-L` TCP forwarding or `--direct-url` when
running directly on the Folio host.

Subcommands:
  list           List/search EPUB books in Folio
  audit          On-demand EPUB quality audit (runs over loopback on the host)
  pull           Download a Folio book's original EPUB + metadata snapshot
  replace        Upload a polished EPUB and replace an existing Folio book in place
  publish-split  Upload split volume EPUBs and move the source omnibus to Trash
  upload         Upload one or more new polished EPUBs into Folio
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

CHUNK_SIZE = 16 * 1024 * 1024  # 16 MiB (Folio limit is 32 MiB)
DEFAULT_SSH_HOST = os.environ.get("FOLIO_SSH_HOST", "nas")
DEFAULT_REMOTE_PORT = int(os.environ.get("FOLIO_REMOTE_PORT", "18090"))
DEFAULT_TRANSPORT = os.environ.get("FOLIO_TRANSPORT", "auto")
DEFAULT_PREFIX = "/folio"

REMOTE_HTTP_BRIDGE = r"""
import http.client, json, sys

remote_port = int(REMOTE_PORT)
stdin = sys.stdin.buffer
stdout = sys.stdout.buffer

def read_exact(n):
    chunks = []
    rem = n
    while rem > 0:
        b = stdin.read(rem)
        if not b:
            raise EOFError("unexpected EOF on stdin")
        chunks.append(b)
        rem -= len(b)
    return b"".join(chunks)

def write_line(obj):
    stdout.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    stdout.flush()

write_line({"ready": True})

while True:
    line = stdin.readline()
    if not line:
        break
    req = json.loads(line.decode("utf-8"))
    if req.get("op") == "quit":
        break
    body_len = int(req.get("body_len", 0))
    body = read_exact(body_len) if body_len > 0 else None
    method = req["method"]
    path = req["path"]
    headers = req.get("headers") or {}
    timeout = float(req.get("timeout", 120))
    stream_resp = bool(req.get("stream_resp", False))

    conn = http.client.HTTPConnection("127.0.0.1", remote_port, timeout=timeout)
    try:
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        if stream_resp:
            if resp.status != 200:
                err_body = resp.read()
                write_line({"status": resp.status, "stream": False, "body_len": len(err_body)})
                if err_body:
                    stdout.write(err_body)
                    stdout.flush()
            else:
                write_line({"status": resp.status, "stream": True})
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    write_line({"chunk_len": len(chunk)})
                    stdout.write(chunk)
                    stdout.flush()
                write_line({"chunk_len": 0})
        else:
            raw = resp.read()
            write_line({"status": resp.status, "body_len": len(raw)})
            if raw:
                stdout.write(raw)
                stdout.flush()
    except Exception as exc:
        write_line({"error": str(exc)})
    finally:
        conn.close()
"""

FORWARD_REJECT_PATTERNS = (
    "administratively prohibited",
    "open failed",
    "forwarding failed",
    "port forwarding",
    "not allowed",
)


def _read_exact(stream: Any, n: int) -> bytes:
    chunks: list[bytes] = []
    rem = n
    while rem > 0:
        buf = stream.read(rem)
        if not buf:
            raise EOFError("Unexpected EOF from SSH bridge")
        chunks.append(buf)
        rem -= len(buf)
    return b"".join(chunks)


def sha256_file(path: Path) -> tuple[int, str]:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as f:
        while True:
            buf = f.read(1024 * 1024)
            if not buf:
                break
            size += len(buf)
            h.update(buf)
    return size, h.hexdigest()


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class FolioClient:
    """HTTP client talking to Folio directly, over SSH stdio bridge, or via SSH -L tunnel."""

    def __init__(
        self,
        ssh_host: str = DEFAULT_SSH_HOST,
        remote_port: int = DEFAULT_REMOTE_PORT,
        direct_url: str = "",
        prefix: str = DEFAULT_PREFIX,
        transport: str = DEFAULT_TRANSPORT,
    ) -> None:
        self.ssh_host = ssh_host
        self.remote_port = remote_port
        self.direct_url = direct_url.rstrip("/")
        self.prefix = "/" + prefix.strip("/")
        self.transport = transport or "auto"
        self._proc: subprocess.Popen[bytes] | None = None
        self._mode: str = ""
        self._stderr_lines: list[str] = []
        self._stderr_lock = threading.Lock()
        self._stderr_thread: threading.Thread | None = None
        self.base_url: str = ""

    def _start_stderr_reader(self) -> None:
        if self._proc is None or self._proc.stderr is None:
            return
        stderr_pipe = self._proc.stderr

        def _reader() -> None:
            try:
                for raw_line in stderr_pipe:
                    line = raw_line.decode("utf-8", "ignore").strip()
                    if line:
                        with self._stderr_lock:
                            self._stderr_lines.append(line)
            except Exception:
                pass

        self._stderr_thread = threading.Thread(target=_reader, daemon=True)
        self._stderr_thread.start()

    def _get_stderr(self) -> str:
        with self._stderr_lock:
            return "\n".join(self._stderr_lines).strip()

    def _start_ssh_exec(self) -> None:
        script_src = f"REMOTE_PORT = {self.remote_port}\n" + REMOTE_HTTP_BRIDGE
        script_b64 = base64.b64encode(script_src.encode("utf-8")).decode("ascii")
        cmd = [
            "ssh",
            "-T",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            self.ssh_host,
            "python3 -u -c 'import sys; exec(sys.stdin.buffer.readline())'",
        ]
        self._stderr_lines = []
        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._start_stderr_reader()
        assert self._proc.stdin is not None and self._proc.stdout is not None
        bootstrap = f"import base64; exec(base64.b64decode('{script_b64}'))\n".encode("ascii")
        try:
            self._proc.stdin.write(bootstrap)
            self._proc.stdin.flush()
            ready_line = self._proc.stdout.readline()
        except Exception as exc:
            self._cleanup_proc()
            err = self._get_stderr()
            raise RuntimeError(f"SSH bridge to {self.ssh_host} failed: {err or exc}") from exc

        if not ready_line:
            rc = self._proc.wait(timeout=3) if self._proc.poll() is None else self._proc.returncode
            time.sleep(0.05)
            err = self._get_stderr()
            self._cleanup_proc()
            raise RuntimeError(f"SSH bridge to {self.ssh_host} exited early (code {rc}): {err}")
        try:
            ready = json.loads(ready_line.decode("utf-8"))
        except Exception as exc:
            err = self._get_stderr()
            self._cleanup_proc()
            raise RuntimeError(
                f"Unexpected SSH bridge greeting from {self.ssh_host}: {ready_line!r} ({err})"
            ) from exc
        if not ready.get("ready"):
            self._cleanup_proc()
            raise RuntimeError(f"SSH bridge to {self.ssh_host} failed to initialize: {ready}")
        self._mode = "ssh-exec"

    def _start_tunnel(self) -> None:
        local_port = find_free_port()
        cmd = [
            "ssh",
            "-N",
            "-o",
            "ExitOnForwardFailure=yes",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            "-L",
            f"127.0.0.1:{local_port}:127.0.0.1:{self.remote_port}",
            self.ssh_host,
        ]
        self._stderr_lines = []
        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        self._start_stderr_reader()
        self.base_url = f"http://127.0.0.1:{local_port}"

        deadline = time.monotonic() + 12.0
        last_err = ""
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                time.sleep(0.05)
                stderr = self._get_stderr()
                self._cleanup_proc()
                raise RuntimeError(f"SSH tunnel to {self.ssh_host} exited early: {stderr}")
            stderr_now = self._get_stderr()
            if stderr_now and any(pat in stderr_now.lower() for pat in FORWARD_REJECT_PATTERNS):
                self._cleanup_proc()
                raise RuntimeError(
                    f"SSH port forwarding to {self.ssh_host} was rejected: {stderr_now}. "
                    f"Use --transport ssh-exec (default) or run directly on {self.ssh_host}."
                )
            try:
                with urllib.request.urlopen(f"{self.base_url}/healthz", timeout=1.5) as resp:
                    if resp.status == 200:
                        self._mode = "tunnel"
                        return
            except Exception as exc:
                last_err = str(exc)
                time.sleep(0.15)

        stderr_final = self._get_stderr()
        self._cleanup_proc()
        detail = f"{last_err}; ssh stderr: {stderr_final}" if stderr_final else last_err
        raise RuntimeError(f"Timed out waiting for Folio tunnel on {self.ssh_host}: {detail}")

    def _cleanup_proc(self) -> None:
        if self._proc is not None:
            try:
                if self._mode == "ssh-exec" and self._proc.stdin and not self._proc.stdin.closed:
                    try:
                        self._proc.stdin.write(b'{"op":"quit"}\n')
                        self._proc.stdin.flush()
                    except Exception:
                        pass
                    try:
                        self._proc.stdin.close()
                    except Exception:
                        pass
                    self._proc.wait(timeout=3)
                else:
                    self._proc.terminate()
                    self._proc.wait(timeout=3)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None

    def __enter__(self) -> "FolioClient":
        if self.direct_url:
            self.base_url = self.direct_url
            self._mode = "direct"
            return self

        if self.transport == "tunnel":
            self._start_tunnel()
            return self

        if self.transport == "ssh-exec":
            self._start_ssh_exec()
            return self

        # auto: prefer ssh-exec (fast, works with no-port-forwarding); fall back to tunnel only if remote python3 is missing
        try:
            self._start_ssh_exec()
            return self
        except RuntimeError as exc:
            msg = str(exc).lower()
            if "python3" in msg and ("not found" in msg or "code 127" in msg):
                self._start_tunnel()
                return self
            raise

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self._cleanup_proc()

    def _api_path(self, path: str) -> str:
        if not path.startswith("/"):
            path = "/" + path
        return f"{self.prefix}/api{path}"

    def _api(self, path: str) -> str:
        return f"{self.base_url}{self._api_path(path)}"

    def _bridge_request(
        self,
        method: str,
        api_path: str,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
        timeout: int = 120,
    ) -> tuple[int, bytes]:
        assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
        req_meta = {
            "method": method,
            "path": api_path,
            "headers": headers or {},
            "body_len": len(body) if body else 0,
            "timeout": timeout,
            "stream_resp": False,
        }
        self._proc.stdin.write((json.dumps(req_meta, ensure_ascii=False) + "\n").encode("utf-8"))
        if body:
            self._proc.stdin.write(body)
        self._proc.stdin.flush()

        resp_line = self._proc.stdout.readline()
        if not resp_line:
            err = self._get_stderr()
            raise RuntimeError(f"SSH bridge closed unexpectedly: {err}")
        resp_meta = json.loads(resp_line.decode("utf-8"))
        if "error" in resp_meta:
            raise RuntimeError(f"Remote Folio HTTP error ({method} {api_path}): {resp_meta['error']}")
        body_len = int(resp_meta.get("body_len", 0))
        raw = _read_exact(self._proc.stdout, body_len) if body_len > 0 else b""
        return int(resp_meta["status"]), raw

    def request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        timeout: int = 120,
    ) -> tuple[int, dict[str, Any]]:
        data = None
        headers: dict[str, str] = {}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"

        if self._mode == "ssh-exec":
            status, raw = self._bridge_request(method, self._api_path(path), headers=headers, body=data, timeout=timeout)
            try:
                body = json.loads(raw.decode("utf-8")) if raw else {}
            except Exception:
                body = {"error": raw.decode("utf-8", "ignore")}
            return status, body

        url = self._api(path)
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                body = json.loads(raw.decode("utf-8")) if raw else {}
                return resp.status, body
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                body = json.loads(raw.decode("utf-8")) if raw else {}
            except Exception:
                body = {"error": raw.decode("utf-8", "ignore")}
            return exc.code, body

    def download_to(self, path: str, dest: Path) -> str:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        h = hashlib.sha256()
        try:
            if self._mode == "ssh-exec":
                assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
                req_meta = {
                    "method": "GET",
                    "path": self._api_path(path),
                    "headers": {},
                    "body_len": 0,
                    "timeout": 300,
                    "stream_resp": True,
                }
                self._proc.stdin.write((json.dumps(req_meta, ensure_ascii=False) + "\n").encode("utf-8"))
                self._proc.stdin.flush()

                resp_line = self._proc.stdout.readline()
                if not resp_line:
                    raise RuntimeError(f"SSH bridge closed during download: {self._get_stderr()}")
                resp_meta = json.loads(resp_line.decode("utf-8"))
                if "error" in resp_meta:
                    raise RuntimeError(f"Remote Folio download error: {resp_meta['error']}")
                if not resp_meta.get("stream"):
                    blen = int(resp_meta.get("body_len", 0))
                    err_raw = _read_exact(self._proc.stdout, blen) if blen > 0 else b""
                    raise RuntimeError(
                        f"Download failed ({resp_meta.get('status')}): {err_raw.decode('utf-8', 'ignore')}"
                    )
                with tmp.open("wb") as out:
                    while True:
                        hline = self._proc.stdout.readline()
                        if not hline:
                            raise RuntimeError(f"SSH bridge closed mid-stream: {self._get_stderr()}")
                        chunk_len = int(json.loads(hline.decode("utf-8"))["chunk_len"])
                        if chunk_len == 0:
                            break
                        chunk = _read_exact(self._proc.stdout, chunk_len)
                        out.write(chunk)
                        h.update(chunk)
            else:
                url = self._api(path)
                with urllib.request.urlopen(url, timeout=300) as resp, tmp.open("wb") as out:
                    while True:
                        chunk = resp.read(1024 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                        h.update(chunk)
            tmp.replace(dest)
        except Exception:
            if tmp.exists():
                tmp.unlink()
            raise
        return h.hexdigest()

    def upload_file(
        self,
        epub_path: Path,
        replace_book_id: str = "",
        preserve_custom_cover: bool = False,
        preserve_tags: bool = False,
        scope: str = "normal",
    ) -> dict[str, Any]:
        if not epub_path.is_file():
            raise FileNotFoundError(f"File not found: {epub_path}")
        total_size, file_sha = sha256_file(epub_path)
        norm_scope = "hidden" if scope == "hidden" else "normal"

        status, start_res = self.request_json(
            "POST",
            f"/uploads?{urllib.parse.urlencode({'scope': norm_scope})}",
            {
                "sha256": file_sha,
                "filename": epub_path.name,
                "totalSize": total_size,
                "scope": norm_scope,
            },
        )
        if status not in (200, 201):
            raise RuntimeError(f"StartUpload failed ({status}): {start_res}")

        if start_res.get("duplicate"):
            existing = start_res.get("book") or {}
            if replace_book_id and existing.get("id") != replace_book_id:
                raise RuntimeError(
                    f"Conflict: {epub_path.name} (sha256={file_sha[:12]}) already exists in Folio as another book "
                    f"{existing.get('id')} ({existing.get('title')})"
                )
            return {
                "book": existing,
                "duplicate": True,
                "replaced": False,
                "existingHidden": start_res.get("existingHidden", existing.get("hidden")),
                "trashed": start_res.get("trashed", bool(existing.get("trashedAt"))),
            }

        upload = start_res["upload"]
        upload_id = upload["id"]
        offset = int(upload.get("uploadedOffset", 0))

        parsed_url = urllib.parse.urlparse(self.base_url) if self.base_url else None
        host = (parsed_url.hostname if parsed_url else None) or "127.0.0.1"
        port = (parsed_url.port if parsed_url else None) or (
            443 if (parsed_url and parsed_url.scheme == "https") else 80
        )

        with epub_path.open("rb") as f:
            if offset > 0:
                f.seek(offset)
            while offset < total_size:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                headers = {
                    "Upload-Offset": str(offset),
                    "Content-Type": "application/octet-stream",
                    "Content-Length": str(len(chunk)),
                }
                if self._mode == "ssh-exec":
                    resp_status, raw = self._bridge_request(
                        "PATCH",
                        self._api_path(f"/uploads/{upload_id}"),
                        headers=headers,
                        body=chunk,
                        timeout=600,
                    )
                    if resp_status != 200:
                        raise RuntimeError(
                            f"AppendUpload failed ({resp_status}) at offset {offset}: {raw.decode('utf-8', 'ignore')}"
                        )
                    ack = json.loads(raw.decode("utf-8"))
                    offset = int(ack["upload"]["uploadedOffset"])
                else:
                    conn = http.client.HTTPConnection(host, port, timeout=600)
                    try:
                        conn.request(
                            "PATCH",
                            self._api_path(f"/uploads/{upload_id}"),
                            body=chunk,
                            headers=headers,
                        )
                        resp = conn.getresponse()
                        raw = resp.read()
                        if resp.status != 200:
                            raise RuntimeError(
                                f"AppendUpload failed ({resp.status}) at offset {offset}: {raw.decode('utf-8', 'ignore')}"
                            )
                        ack = json.loads(raw.decode("utf-8"))
                        offset = int(ack["upload"]["uploadedOffset"])
                    finally:
                        conn.close()

        complete_payload: dict[str, Any] | None = None
        if replace_book_id:
            complete_payload = {
                "replaceBookId": replace_book_id,
                "preserveCustomCover": preserve_custom_cover,
                "preserveTags": preserve_tags,
            }

        status, complete_res = self.request_json(
            "POST",
            f"/uploads/{upload_id}/complete",
            payload=complete_payload,
            timeout=300,
        )
        if status != 200:
            raise RuntimeError(f"CompleteUpload failed ({status}): {complete_res}")
        return complete_res


def format_size(num: int) -> str:
    if num >= 1024 * 1024:
        return f"{num / (1024 * 1024):.2f} MB"
    return f"{num / 1024:.0f} KB"


def scopes_for(scope: str) -> tuple[str, ...]:
    if scope == "normal":
        return ("normal",)
    if scope == "hidden":
        return ("hidden",)
    return ("normal", "hidden")


def book_scope(book: dict[str, Any]) -> str:
    return "hidden" if book.get("hidden") else "normal"


def sort_merged_books(books: list[dict[str, Any]], sort: str) -> list[dict[str, Any]]:
    if sort == "title":
        return sorted(books, key=lambda b: ((b.get("title") or "").lower(), b.get("id") or ""))
    if sort == "progress":
        return sorted(
            books,
            key=lambda b: (
                float(b.get("progressPercent") or 0),
                b.get("lastReadAt") or "",
                b.get("addedAt") or "",
                b.get("id") or "",
            ),
            reverse=True,
        )
    if sort == "added":
        return sorted(
            books,
            key=lambda b: (b.get("addedAt") or "", b.get("id") or ""),
            reverse=True,
        )
    return sorted(
        books,
        key=lambda b: (b.get("lastReadAt") or b.get("addedAt") or "", b.get("id") or ""),
        reverse=True,
    )


def fetch_books_across_scopes(
    client: FolioClient,
    params: dict[str, str],
    scope: str = "all",
    limit: int = 0,
    sort: str = "",
) -> tuple[list[dict[str, Any]], int]:
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    total = 0
    for sc in scopes_for(scope):
        sc_params = dict(params)
        sc_params["scope"] = sc
        if limit > 0:
            sc_params["limit"] = str(limit)
        qs = urllib.parse.urlencode(sc_params)
        status, data = client.request_json("GET", f"/books?{qs}")
        if status != 200:
            raise RuntimeError(f"Query failed ({status}): {data}")
        total += int(data.get("total", len(data.get("books") or [])))
        for b in data.get("books") or []:
            bid = b.get("id")
            if bid and bid not in seen:
                seen.add(bid)
                merged.append(b)
    if len(scopes_for(scope)) > 1:
        merged = sort_merged_books(merged, sort)
    if limit > 0:
        merged = merged[:limit]
    return merged, total


def resolve_single_book(
    client: FolioClient,
    book_id: str,
    query: str,
    scope: str = "all",
    fmt: str = "epub",
) -> dict[str, Any]:
    if book_id:
        last_status = 404
        last_data: dict[str, Any] = {}
        for sc in scopes_for(scope):
            qs = urllib.parse.urlencode({"scope": sc})
            status, data = client.request_json("GET", f"/books/{urllib.parse.quote(book_id)}?{qs}")
            if status == 200:
                return data["book"]
            last_status, last_data = status, data
        raise RuntimeError(f"Book {book_id} not found ({last_status}): {last_data}")

    params: dict[str, str] = {"q": query}
    if fmt and fmt != "all":
        params["format"] = fmt
    books, _ = fetch_books_across_scopes(client, params, scope=scope)
    if not books:
        label = f"{fmt.upper()} " if fmt and fmt != "all" else ""
        raise RuntimeError(f"No {label}book in Folio matched query: {query!r}")
    if len(books) > 1:
        exact = [b for b in books if b.get("title", "").strip().lower() == query.strip().lower()]
        if len(exact) == 1:
            return exact[0]
        lines = [f"Multiple books matched {query!r}; specify --book-id:"]
        for b in books:
            hid = " [hidden]" if b.get("hidden") else ""
            bfmt = b.get("format", "")
            lines.append(f"  {b['id']}  [{bfmt}] {b['title']}  ({b.get('author', '')}){hid}")
        raise RuntimeError("\n".join(lines))
    return books[0]


def cmd_list(args: argparse.Namespace) -> int:
    params: dict[str, str] = {}
    if args.format and args.format != "all":
        params["format"] = args.format
    if args.query:
        params["q"] = args.query
    if args.series:
        params["series"] = args.series
    if args.trashed:
        params["trashed"] = "true"
    sort = "added" if args.recent else (args.sort or "")
    if sort:
        params["sort"] = sort

    with FolioClient(args.host, args.remote_port, args.direct_url, transport=args.transport) as client:
        books, total = fetch_books_across_scopes(
            client,
            params,
            scope=args.scope,
            limit=args.recent or 0,
            sort=sort,
        )

    if args.json:
        print(json.dumps(books, ensure_ascii=False, indent=2))
        return 0

    print(f"Folio books ({len(books)} / total {total}):")
    for b in books:
        series = b.get("series") or ""
        if series and b.get("seriesIndex") is not None:
            idx = b["seriesIndex"]
            idx_str = str(int(idx)) if float(idx).is_integer() else str(idx)
            series = f"{series} #{idx_str}"
        prog = f"{b.get('progressPercent', 0)}%" if b.get("progressPercent", 0) > 0 else "-"
        mins = round(b.get("readingSeconds", 0) / 60)
        read_info = f"{prog} ({mins}m)" if mins > 0 else prog
        hid = "  [hidden]" if b.get("hidden") else ""
        print(
            f"  {b['id']}  [{b.get('format','?'):4s}]  {format_size(int(b.get('fileSizeBytes', 0))):>8s}  "
            f"cov={b.get('coverSource','none'):8s}  read={read_info:10s}  "
            f"{b.get('title','')} — {b.get('author','')}"
            + (f"  [{series}]" if series else "")
            + hid
        )
    return 0


REMOTE_AUDIT_SCRIPT = r"""
import base64, io, json, posixpath, re, struct, sys, urllib.parse, urllib.request, xml.etree.ElementTree as ET, zipfile

base = sys.argv[1].rstrip("/")
filter_json = json.loads(base64.b64decode(sys.argv[2]).decode("utf-8"))

def get_json(path):
    with urllib.request.urlopen(base + path, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))

def image_dims(data):
    # PNG
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", data[16:24])
        return w, h
    # JPEG
    if len(data) >= 4 and data[:2] == b"\xff\xd8":
        i = 2
        n = len(data)
        while i + 9 < n:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                return w, h
            if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
                i += 2
                continue
            seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
            if seg_len < 2:
                break
            i += 2 + seg_len
    # WebP
    if len(data) >= 30 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8 " and len(data) >= 30:
            w, h = struct.unpack("<HH", data[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if chunk == b"VP8L" and len(data) >= 25:
            b0, b1, b2, b3 = data[21:25]
            w = 1 + (((b1 & 0x3F) << 8) | b0)
            h = 1 + (((b3 & 0xF) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
            return w, h
        if chunk == b"VP8X" and len(data) >= 30:
            w = 1 + int.from_bytes(data[24:27], "little")
            h = 1 + int.from_bytes(data[27:30], "little")
            return w, h
    return 0, 0

base_params = {"format": "epub"}
if filter_json.get("query"):
    base_params["q"] = filter_json["query"]
if filter_json.get("series"):
    base_params["series"] = filter_json["series"]
if filter_json.get("recent"):
    base_params["sort"] = "added"
    base_params["limit"] = str(filter_json["recent"])

scopes = filter_json.get("scopes") or ["normal", "hidden"]
books = []
seen_ids = set()
for sc in scopes:
    p = dict(base_params)
    p["scope"] = sc
    for b in get_json("/folio/api/books?" + urllib.parse.urlencode(p)).get("books") or []:
        bid = b.get("id")
        if bid and bid not in seen_ids:
            seen_ids.add(bid)
            books.append(b)
if filter_json.get("recent"):
    books.sort(key=lambda b: (b.get("addedAt") or "", b.get("id") or ""), reverse=True)
    books = books[: int(filter_json["recent"])]

want_ids = set(filter_json.get("book_ids") or [])
if want_ids:
    books = [b for b in books if b.get("id") in want_ids]

NS_C = {"c": "urn:oasis:names:tc:opendocument:xmlns:container"}
NS_OPF = {"opf": "http://www.idpf.org/2007/opf", "dc": "http://purl.org/dc/elements/1.1/"}
DARK_INK_RE = re.compile(r"color\s*:\s*(#000(?:000)?|#111(?:111)?|#222(?:222)?|#333(?:333)?|black|rgb\(\s*0\s*,\s*0\s*,\s*0\s*\))\b", re.I)
BAD_FONT_RE = re.compile(r"(?:res:///|file:///)", re.I)
OMNIBUS_RE = re.compile(r"(合集|全集|全本|三部曲|全套|套装|全[二三四五六七八九十0-9]+册|omnibus|complete\s+collection)", re.I)

results = []
for b in books:
    bid = b["id"]
    issues = []
    score = 0
    opf_ver = "?"
    cover_dims = [0, 0]
    has_nav = False
    noterefs = 0

    try:
        with urllib.request.urlopen(f"{base}/folio/api/books/{bid}/file", timeout=60) as r:
            raw = r.read()
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            names = set(zf.namelist())
            infos = zf.infolist()
            if not infos or infos[0].filename != "mimetype" or infos[0].compress_type != zipfile.ZIP_STORED:
                issues.append("bad_mimetype")
                score += 2

            opf_path = ""
            if "META-INF/container.xml" in names:
                c = ET.fromstring(zf.read("META-INF/container.xml"))
                rf = c.find(".//c:rootfile", NS_C)
                if rf is not None:
                    opf_path = rf.attrib.get("full-path", "")
            if not opf_path or opf_path not in names:
                issues.append("missing_opf")
                score += 4
            else:
                opf_dir = posixpath.dirname(opf_path)
                opf = ET.fromstring(zf.read(opf_path))
                opf_ver = opf.attrib.get("version", "?")
                if not opf_ver.startswith("3"):
                    issues.append(f"epub{opf_ver}")
                    score += 2

                meta_el = opf.find("opf:metadata", NS_OPF)
                def dc_vals(tag):
                    if meta_el is None:
                        return []
                    return [(el.text or "").strip() for el in meta_el.findall(f"dc:{tag}", NS_OPF) if (el.text or "").strip()]

                if not dc_vals("description"):
                    issues.append("no_desc")
                    score += 1
                if not dc_vals("publisher"):
                    issues.append("no_publisher")
                    score += 1
                if not dc_vals("date"):
                    issues.append("no_date")
                    score += 1
                if not dc_vals("subject"):
                    issues.append("no_tags")
                    score += 1

                cover_id = ""
                if meta_el is not None:
                    for m in meta_el.findall("opf:meta", NS_OPF):
                        if m.attrib.get("name") == "cover" and m.attrib.get("content"):
                            cover_id = m.attrib["content"]

                manifest = {}
                cover_href = ""
                css_paths = []
                xhtml_paths = []
                for it in opf.findall(".//opf:manifest/opf:item", NS_OPF):
                    iid = it.attrib.get("id", "")
                    href = urllib.parse.unquote(it.attrib.get("href", ""))
                    mt = it.attrib.get("media-type", "")
                    props = set(it.attrib.get("properties", "").split())
                    full = posixpath.normpath(posixpath.join(opf_dir, href)) if opf_dir else posixpath.normpath(href)
                    manifest[iid] = (full, mt, props)
                    if "nav" in props:
                        has_nav = True
                    if "cover-image" in props:
                        cover_href = full
                    elif iid == cover_id and not cover_href:
                        cover_href = full
                    if mt == "text/css" and full in names:
                        css_paths.append(full)
                    elif mt in ("application/xhtml+xml", "text/html") and full in names:
                        xhtml_paths.append(full)

                if not has_nav:
                    issues.append("no_epub3_nav")
                    score += 1

                if not cover_href or cover_href not in names:
                    issues.append("no_cover")
                    score += 3
                else:
                    w, h = image_dims(zf.read(cover_href))
                    cover_dims = [w, h]
                    if w > 0 and w < 500:
                        issues.append(f"lowres_cover({w}x{h})")
                        score += 2

                # Inspect CSS for hardcoded dark ink, device font URLs, calibre/epubBuilder artifacts
                has_dark_ink = False
                has_bad_font = False
                has_rough_gen = False
                for cp in css_paths:
                    css = zf.read(cp).decode("utf-8", "ignore")
                    if DARK_INK_RE.search(css):
                        has_dark_ink = True
                    if BAD_FONT_RE.search(css):
                        has_bad_font = True
                    if "calibre" in css.lower() or "epubbuilder" in css.lower():
                        has_rough_gen = True
                if has_dark_ink:
                    issues.append("hardcoded_dark_ink")
                    score += 2
                if has_bad_font:
                    issues.append("device_font_url")
                    score += 2
                if has_rough_gen:
                    issues.append("calibre_or_legacy_css")
                    score += 1

                # Sample up to 8 XHTML docs for blank/<title>未知</title> and noteref presence
                bad_titles = 0
                sample = xhtml_paths[:8] if len(xhtml_paths) <= 8 else (xhtml_paths[:4] + xhtml_paths[len(xhtml_paths)//2 : len(xhtml_paths)//2 + 4])
                for xp in sample:
                    doc = zf.read(xp).decode("utf-8", "ignore")
                    m = re.search(r"<title[^>]*>(.*?)</title>", doc, re.S | re.I)
                    if not m or m.group(1).strip() in ("", "未知", "Unknown", "Untitled"):
                        bad_titles += 1
                    if "noteref" in doc:
                        noterefs += 1
                if bad_titles > 0:
                    issues.append("placeholder_titles")
                    score += 1

        if b.get("seriesIndex") is None and (OMNIBUS_RE.search(b.get("title", "")) or int(b.get("wordCount", 0)) > 600000):
            issues.append("possible_omnibus")
            score += 1
    except Exception as exc:
        issues.append(f"audit_error:{exc}")
        score += 5

    priority = "high" if score >= 5 else ("medium" if score >= 2 else "low")
    results.append({
        "id": bid,
        "title": b.get("title", ""),
        "author": b.get("author", ""),
        "series": b.get("series", ""),
        "hidden": bool(b.get("hidden")),
        "sizeBytes": b.get("fileSizeBytes", 0),
        "wordCount": b.get("wordCount", 0),
        "opfVersion": opf_ver,
        "coverSource": b.get("coverSource", "none"),
        "coverDims": cover_dims,
        "progressPercent": b.get("progressPercent", 0),
        "readingSeconds": b.get("readingSeconds", 0),
        "score": score,
        "priority": priority,
        "issues": issues,
    })

results.sort(key=lambda r: (-r["score"], r["title"]))
print(json.dumps(results, ensure_ascii=False))
"""


def cmd_audit(args: argparse.Namespace) -> int:
    filt = {
        "query": args.query or "",
        "series": args.series or "",
        "recent": args.recent or 0,
        "book_ids": args.book_id or [],
        "scopes": list(scopes_for(args.scope)),
    }
    filt_b64 = base64.b64encode(json.dumps(filt, ensure_ascii=False).encode("utf-8")).decode("ascii")
    if args.direct_url:
        proc = subprocess.run(
            [sys.executable, "-c", REMOTE_AUDIT_SCRIPT, args.direct_url, filt_b64],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    else:
        remote_base = f"http://127.0.0.1:{args.remote_port}"
        proc = subprocess.run(
            [
                "ssh",
                "-T",
                "-o",
                "BatchMode=yes",
                args.host,
                "python3",
                "-",
                remote_base,
                filt_b64,
            ],
            input=REMOTE_AUDIT_SCRIPT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    if proc.returncode != 0:
        print(f"Audit failed:\n{proc.stderr}", file=sys.stderr)
        return proc.returncode

    rows = json.loads(proc.stdout)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0

    counts = {"high": 0, "medium": 0, "low": 0}
    for r in rows:
        counts[r["priority"]] = counts.get(r["priority"], 0) + 1
    print(
        f"Folio EPUB audit ({len(rows)} books) — "
        f"high: {counts['high']}, medium: {counts['medium']}, low: {counts['low']}"
    )
    for r in rows:
        if args.only_issues and r["priority"] == "low" and not r["issues"]:
            continue
        dims = f"{r['coverDims'][0]}x{r['coverDims'][1]}" if r["coverDims"][0] else "-"
        iss = ", ".join(r["issues"]) if r["issues"] else "clean"
        hid = " [hidden]" if r.get("hidden") else ""
        print(
            f"  [{r['priority'].upper():6s}] {r['id']}  epub{r['opfVersion']:<3s}  "
            f"cov={dims:9s}  {r['title']} ({r['author']}){hid}  -> {iss}"
        )
    return 0


def cmd_pull(args: argparse.Namespace) -> int:
    if not args.book_id and not args.query:
        print("Specify --book-id or --query", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    with FolioClient(args.host, args.remote_port, args.direct_url, transport=args.transport) as client:
        book = resolve_single_book(
            client,
            args.book_id or "",
            args.query or "",
            scope=args.scope,
            fmt=getattr(args, "format", "epub"),
        )
        bid = book["id"]
        book_fmt = (book.get("format") or "epub").lower()
        expected_ext = f".{book_fmt}" if re.fullmatch(r"[a-z0-9]+", book_fmt) else ".epub"
        orig_name = book.get("originalFilename") or f"{bid}{expected_ext}"
        safe_name = re.sub(r'[\\/:*?"<>|]+', "_", orig_name).strip() or f"{bid}{expected_ext}"
        if not safe_name.lower().endswith(expected_ext):
            safe_name += expected_ext
        dest = out_dir / safe_name
        if dest.exists() and not args.overwrite:
            dest = out_dir / f"{dest.stem}_{bid[-6:]}{dest.suffix}"

        actual_sha = client.download_to(f"/books/{urllib.parse.quote(bid)}/download", dest)
        expected_sha = (book.get("sha256") or "").lower()
        if expected_sha and actual_sha != expected_sha:
            dest.unlink(missing_ok=True)
            raise RuntimeError(f"Downloaded SHA-256 mismatch: expected {expected_sha}, got {actual_sha}")

        meta_path = out_dir / f"{bid}.folio.json"
        meta_path.write_text(json.dumps(book, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    result = {
        "bookId": bid,
        "title": book.get("title"),
        "author": book.get("author"),
        "series": book.get("series"),
        "seriesIndex": book.get("seriesIndex"),
        "hidden": bool(book.get("hidden")),
        "shelfStatus": book.get("shelfStatus"),
        "progressPercent": book.get("progressPercent", 0),
        "readingSeconds": book.get("readingSeconds", 0),
        "coverSource": book.get("coverSource"),
        "sha256": actual_sha,
        "format": book_fmt,
        "filePath": str(dest),
        "epubPath": str(dest),
        "metaPath": str(meta_path),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_replace(args: argparse.Namespace) -> int:
    epub_path = Path(args.epub).expanduser().resolve()
    with FolioClient(args.host, args.remote_port, args.direct_url, transport=args.transport) as client:
        before = resolve_single_book(client, args.book_id, "", scope="all")
        res = client.upload_file(
            epub_path,
            replace_book_id=args.book_id,
            preserve_custom_cover=args.preserve_custom_cover,
            preserve_tags=args.preserve_tags,
            scope=book_scope(before),
        )
    after = res.get("book") or {}
    summary = {
        "replaced": bool(res.get("replaced")),
        "duplicate": bool(res.get("duplicate")),
        "bookId": after.get("id"),
        "before": {
            "title": before.get("title"),
            "hidden": bool(before.get("hidden")),
            "sha256": before.get("sha256"),
            "sizeBytes": before.get("fileSizeBytes"),
            "coverSource": before.get("coverSource"),
        },
        "after": {
            "title": after.get("title"),
            "author": after.get("author"),
            "series": after.get("series"),
            "seriesIndex": after.get("seriesIndex"),
            "hidden": bool(after.get("hidden")),
            "sha256": after.get("sha256"),
            "sizeBytes": after.get("fileSizeBytes"),
            "coverSource": after.get("coverSource"),
            "shelfStatus": after.get("shelfStatus"),
            "progressPercent": after.get("progressPercent", 0),
            "readingSeconds": after.get("readingSeconds", 0),
            "epubUrl": after.get("epubUrl"),
        },
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_publish_split(args: argparse.Namespace) -> int:
    epub_paths = [Path(p).expanduser().resolve() for p in args.epubs]
    for p in epub_paths:
        if not p.is_file():
            print(f"Missing EPUB file: {p}", file=sys.stderr)
            return 2

    uploaded: list[dict[str, Any]] = []
    with FolioClient(args.host, args.remote_port, args.direct_url, transport=args.transport) as client:
        source = resolve_single_book(client, args.source_book_id, "", scope="all")
        source_scope = book_scope(source)
        upload_scope = args.scope or source_scope
        for p in epub_paths:
            res = client.upload_file(p, scope=upload_scope)
            bk = res.get("book") or {}
            uploaded.append(
                {
                    "file": p.name,
                    "bookId": bk.get("id"),
                    "title": bk.get("title"),
                    "series": bk.get("series"),
                    "seriesIndex": bk.get("seriesIndex"),
                    "hidden": bool(bk.get("hidden")),
                    "duplicate": bool(res.get("duplicate")),
                }
            )

        source_trashed = False
        if not args.keep_source:
            qs = urllib.parse.urlencode({"scope": source_scope})
            status, trash_res = client.request_json(
                "DELETE", f"/books/{urllib.parse.quote(args.source_book_id)}?{qs}"
            )
            if status != 200:
                raise RuntimeError(f"All volumes uploaded, but trashing source {args.source_book_id} failed ({status}): {trash_res}")
            source_trashed = True

    summary = {
        "sourceBookId": args.source_book_id,
        "sourceTitle": source.get("title"),
        "sourceHidden": bool(source.get("hidden")),
        "uploadScope": upload_scope,
        "sourceTrashed": source_trashed,
        "volumes": uploaded,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_upload(args: argparse.Namespace) -> int:
    epub_paths = [Path(p).expanduser().resolve() for p in args.epubs]
    for p in epub_paths:
        if not p.is_file():
            print(f"Missing EPUB file: {p}", file=sys.stderr)
            return 2

    uploaded: list[dict[str, Any]] = []
    with FolioClient(args.host, args.remote_port, args.direct_url, transport=args.transport) as client:
        for p in epub_paths:
            res = client.upload_file(p, scope=args.scope)
            bk = res.get("book") or {}
            uploaded.append(
                {
                    "file": p.name,
                    "bookId": bk.get("id"),
                    "title": bk.get("title"),
                    "series": bk.get("series"),
                    "seriesIndex": bk.get("seriesIndex"),
                    "hidden": bool(bk.get("hidden")),
                    "duplicate": bool(res.get("duplicate")),
                }
            )
    print(json.dumps({"uploaded": uploaded}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Folio <-> epub-polish sync CLI")
    p.add_argument("--host", default=DEFAULT_SSH_HOST, help="SSH alias for Folio host (default: nas)")
    p.add_argument("--remote-port", type=int, default=DEFAULT_REMOTE_PORT, help="Remote Folio loopback port (default: 18090)")
    p.add_argument("--direct-url", default="", help="Direct Folio HTTP origin (skips SSH, e.g. http://127.0.0.1:18090)")
    p.add_argument(
        "--transport",
        default=DEFAULT_TRANSPORT,
        choices=["auto", "ssh-exec", "tunnel"],
        help="SSH transport mode (default: auto -> persistent SSH stdio bridge; use 'tunnel' for ssh -L)",
    )

    sub = p.add_subparsers(dest="command", required=True)

    sp_list = sub.add_parser("list", help="List or search books in Folio")
    sp_list.add_argument("--query", "-q", default="", help="Filter by title/author/series")
    sp_list.add_argument("--series", default="", help="Filter by exact series name")
    sp_list.add_argument("--format", default="epub", help="Format filter (default: epub; use 'all' for all)")
    sp_list.add_argument("--scope", default="all", choices=["all", "normal", "hidden"], help="Visibility scope (default: all)")
    sp_list.add_argument("--recent", type=int, default=0, help="Show the N most recently added books")
    sp_list.add_argument("--sort", default="", choices=["", "title", "progress", "added"], help="Sort order")
    sp_list.add_argument(
        "--trashed", action="store_true",
        help="List trashed books instead (Folio ignores query, series, and format filters in Trash)",
    )
    sp_list.add_argument("--json", action="store_true", help="Output raw JSON")
    sp_list.set_defaults(func=cmd_list)

    sp_audit = sub.add_parser("audit", help="On-demand EPUB quality audit on Folio library")
    sp_audit.add_argument("--query", "-q", default="", help="Filter by title/author/series")
    sp_audit.add_argument("--series", default="", help="Filter by exact series name")
    sp_audit.add_argument("--scope", default="all", choices=["all", "normal", "hidden"], help="Visibility scope (default: all)")
    sp_audit.add_argument("--recent", type=int, default=0, help="Audit only the N most recently added EPUBs")
    sp_audit.add_argument("--book-id", action="append", help="Audit specific book ID(s)")
    sp_audit.add_argument("--only-issues", action="store_true", help="Hide clean low-priority books")
    sp_audit.add_argument("--json", action="store_true", help="Output JSON")
    sp_audit.set_defaults(func=cmd_audit)

    sp_pull = sub.add_parser("pull", help="Download a Folio book original + metadata snapshot")
    sp_pull.add_argument("--book-id", default="", help="Exact Folio book ID (b_...)")
    sp_pull.add_argument("--query", "-q", default="", help="Search query when unique")
    sp_pull.add_argument("--format", default="epub", help="Format filter when using --query (default: epub; use 'pdf' or 'all')")
    sp_pull.add_argument("--scope", default="all", choices=["all", "normal", "hidden"], help="Visibility scope to search (default: all)")
    sp_pull.add_argument("--out-dir", required=True, help="Local directory to save source EPUB/PDF and metadata JSON")
    sp_pull.add_argument("--overwrite", action="store_true", help="Overwrite existing filename in out-dir")
    sp_pull.set_defaults(func=cmd_pull)

    sp_rep = sub.add_parser("replace", help="Upload a polished EPUB to replace an existing Folio book in place")
    sp_rep.add_argument("--book-id", required=True, help="Target Folio book ID to replace in place")
    sp_rep.add_argument("--epub", required=True, help="Path to verified polished EPUB")
    sp_rep.add_argument("--preserve-custom-cover", action="store_true", help="Keep existing custom cover if present")
    sp_rep.add_argument("--preserve-tags", action="store_true", help="Keep existing Folio tags instead of replacing from OPF")
    sp_rep.set_defaults(func=cmd_replace)

    sp_split = sub.add_parser("publish-split", help="Upload split volume EPUBs and move source omnibus to Trash")
    sp_split.add_argument("--source-book-id", required=True, help="Original omnibus book ID in Folio")
    sp_split.add_argument("--scope", default="", choices=["", "normal", "hidden"], help="Target visibility scope for split volumes (default: inherit from source)")
    sp_split.add_argument("--keep-source", action="store_true", help="Do not trash the source omnibus after upload")
    sp_split.add_argument("epubs", nargs="+", help="Paths to verified polished volume EPUBs (in order)")
    sp_split.set_defaults(func=cmd_publish_split)

    sp_up = sub.add_parser("upload", help="Upload one or more polished EPUBs as new books in Folio")
    sp_up.add_argument("--scope", default="normal", choices=["normal", "hidden"], help="Target visibility scope (default: normal)")
    sp_up.add_argument("epubs", nargs="+", help="Paths to verified polished EPUBs")
    sp_up.set_defaults(func=cmd_upload)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
