#!/usr/bin/env python3
"""
Kino 个人影视库入库与维护客户端（仅依赖 Python 标准库）。

支持三种连接方式：
1. 默认 SSH 回环桥接（`--ssh nas`，外出用 `--ssh vps`）：通过单条持久 SSH stdio
   子进程直连目标主机回环 `127.0.0.1:18091`（`/kino/api/*`），无需本地明文令牌、
   配置文件或 CA 证书，且兼容带 `no-port-forwarding` 的 SSH 密钥。
2. 本机/局域网直连（`--direct-url http://127.0.0.1:18091/kino`）：在 `nas` 本机或
   本地开发环境直接访问 `/kino/api/*`。
3. 公网 Bearer Token 通道（`--public-url https://<gateway>/kino --token <token>`）：
   在无 SSH 环境中通过 `/kino/ingest/v1/*` 访问，全部子命令保持一致语义。
"""
from __future__ import annotations

import argparse
import atexit
import base64
import hashlib
import http.client
import json
import mimetypes
import os
import secrets
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode, urlparse

DEFAULT_SSH_HOST = os.environ.get("KINO_SSH_HOST", "nas")
DEFAULT_REMOTE_PORT = int(os.environ.get("KINO_REMOTE_PORT", "18091"))
DEFAULT_PREFIX = "/kino"
DEFAULT_CHUNK_MB = 64

SUBTITLE_EXTS = {".ass", ".ssa", ".srt", ".vtt"}
FONT_EXTS = {".ttf", ".otf", ".ttc", ".woff2", ".woff"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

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

    conn = http.client.HTTPConnection("127.0.0.1", remote_port, timeout=timeout)
    try:
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        write_line({"status": resp.status, "headers": resp_headers, "body_len": len(raw)})
        if raw:
            stdout.write(raw)
            stdout.flush()
    except Exception as exc:
        write_line({"error": str(exc)})
    finally:
        conn.close()
"""


class KinoAPIError(RuntimeError):
    """表示 Kino 服务端返回的 HTTP 错误响应。"""

    def __init__(self, status: int, message: str, payload: Any = None, headers: dict[str, str] | None = None) -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.message = message
        self.payload = payload
        self.headers = headers or {}


def _read_exact(stream: Any, n: int) -> bytes:
    chunks: list[bytes] = []
    rem = n
    while rem > 0:
        buf = stream.read(rem)
        if not buf:
            raise EOFError("SSH 桥接流意外中断")
        chunks.append(buf)
        rem -= len(buf)
    return b"".join(chunks)


def sha256_file(path: Path, show_progress: bool = False) -> tuple[int, str]:
    """流式计算本地文件体积与 SHA-256。"""
    total = path.stat().st_size
    h = hashlib.sha256()
    done = 0
    last_log = 0.0
    with path.open("rb") as f:
        while True:
            buf = f.read(4 * 1024 * 1024)
            if not buf:
                break
            h.update(buf)
            done += len(buf)
            if show_progress and total >= 256 * 1024 * 1024:
                now = time.monotonic()
                if now - last_log >= 2.0 or done == total:
                    pct = (done / total * 100.0) if total else 100.0
                    print(
                        f"[kino] SHA-256 校验中: {pct:.1f}% ({done / (1024**2):.0f}/{total / (1024**2):.0f} MiB)",
                        file=sys.stderr,
                    )
                    last_log = now
    return done, h.hexdigest()


def build_multipart(
    fields: list[tuple[str, str]],
    files: list[tuple[str, str, bytes, str]],
) -> tuple[bytes, str]:
    """纯标准库构建 multipart/form-data 请求体。"""
    boundary = "----KinoBoundary" + secrets.token_hex(12)
    parts: list[bytes] = []
    for name, value in fields:
        parts.append(f"--{boundary}\r\n".encode("ascii"))
        parts.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        parts.append(value.encode("utf-8"))
        parts.append(b"\r\n")
    for field_name, filename, data, content_type in files:
        safe_fn = filename.replace("\\", "_").replace('"', "_")
        parts.append(f"--{boundary}\r\n".encode("ascii"))
        parts.append(
            f'Content-Disposition: form-data; name="{field_name}"; filename="{safe_fn}"\r\n'.encode("utf-8")
        )
        parts.append(f"Content-Type: {content_type}\r\n\r\n".encode("ascii"))
        parts.append(data)
        parts.append(b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode("ascii"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def load_json_arg(path_str: str) -> Any:
    """从文件路径或 `-`（stdin）读取 JSON。"""
    if path_str == "-":
        raw = sys.stdin.read()
    else:
        raw = Path(path_str).expanduser().read_text(encoding="utf-8")
    return json.loads(raw)


def collect_files(paths: list[str], allowed_exts: set[str]) -> list[Path]:
    """收集文件或目录（不递归隐藏文件）下匹配后缀的文件并按名称排序。"""
    found: list[Path] = []
    for raw in paths:
        p = Path(raw).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"路径不存在: {p}")
        if p.is_file():
            if p.suffix.lower() in allowed_exts:
                found.append(p)
        elif p.is_dir():
            for child in sorted(p.iterdir(), key=lambda x: x.name.lower()):
                if child.name.startswith("."):
                    continue
                if child.is_file() and child.suffix.lower() in allowed_exts:
                    found.append(child)
    return found


class KinoClient:
    """Kino HTTP 客户端：统一封装 SSH stdio 桥接、直连与公网 Bearer Token 通道。"""

    def __init__(
        self,
        ssh_host: str | None = None,
        remote_port: int = DEFAULT_REMOTE_PORT,
        direct_url: str = "",
        public_url: str = "",
        token: str = "",
        ca_cert: str = "",
    ) -> None:
        cli_public = (public_url or "").strip().rstrip("/")
        cli_direct = (direct_url or "").strip().rstrip("/")
        cli_ssh = (ssh_host or "").strip() if ssh_host is not None else ""

        self.remote_port = int(remote_port)
        self.token = (token or os.environ.get("KINO_INGEST_TOKEN") or "").strip()
        self.ca_cert = (ca_cert or os.environ.get("KINO_CA_CERT") or "").strip()

        # Explicit CLI flags take priority over environment variables so `--direct-url` or `--ssh`
        # are never silently overridden by an ambient KINO_PUBLIC_URL / KINO_DIRECT_URL.
        if cli_public:
            self.public_url = cli_public
            self.direct_url = ""
            self.ssh_host = DEFAULT_SSH_HOST
        elif cli_direct:
            self.public_url = ""
            self.direct_url = cli_direct
            self.ssh_host = DEFAULT_SSH_HOST
        elif cli_ssh:
            self.public_url = ""
            self.direct_url = ""
            self.ssh_host = cli_ssh
        else:
            self.public_url = (os.environ.get("KINO_PUBLIC_URL") or "").strip().rstrip("/")
            self.direct_url = (os.environ.get("KINO_DIRECT_URL") or "").strip().rstrip("/")
            self.ssh_host = DEFAULT_SSH_HOST

        self._proc: subprocess.Popen[bytes] | None = None
        self._stderr_lines: list[str] = []
        self._stderr_lock = threading.Lock()
        self._ssl_ctx: ssl.SSLContext | None = None

        if self.public_url:
            if not self.token:
                raise ValueError("使用 --public-url 时必须提供 --token 或设置环境变量 KINO_INGEST_TOKEN")
            parsed = urlparse(self.public_url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise ValueError(f"无效的 --public-url: {self.public_url}")
            self.mode = "public-token"
            self.prefix = parsed.path.rstrip("/") or DEFAULT_PREFIX
            self.ns = f"{self.prefix}/ingest/v1"
            self.target = self.public_url
            self._scheme = parsed.scheme
            self._host = parsed.hostname
            self._port = parsed.port or (443 if parsed.scheme == "https" else 80)
        elif self.direct_url:
            parsed = urlparse(self.direct_url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise ValueError(f"无效的 --direct-url: {self.direct_url}")
            self.mode = "direct"
            self.prefix = parsed.path.rstrip("/") or DEFAULT_PREFIX
            self.ns = f"{self.prefix}/api"
            self.target = self.direct_url
            self._scheme = parsed.scheme
            self._host = parsed.hostname
            self._port = parsed.port or (443 if parsed.scheme == "https" else 80)
        else:
            self.mode = "ssh-exec"
            self.prefix = DEFAULT_PREFIX
            self.ns = f"{self.prefix}/api"
            self.target = f"ssh://{self.ssh_host}:127.0.0.1:{self.remote_port}{self.prefix}"
            self._scheme = "http"
            self._host = "127.0.0.1"
            self._port = self.remote_port

        if self._scheme == "https":
            if self.ca_cert:
                self._ssl_ctx = ssl.create_default_context(cafile=str(Path(self.ca_cert).expanduser()))
            else:
                self._ssl_ctx = ssl.create_default_context()

        atexit.register(self.close)

    def _start_stderr_reader(self) -> None:
        if self._proc is None or self._proc.stderr is None:
            return
        pipe = self._proc.stderr

        def _reader() -> None:
            try:
                for raw in pipe:
                    line = raw.decode("utf-8", "ignore").strip()
                    if line:
                        with self._stderr_lock:
                            self._stderr_lines.append(line)
            except Exception:
                pass

        threading.Thread(target=_reader, daemon=True).start()

    def _get_stderr(self) -> str:
        with self._stderr_lock:
            return "\n".join(self._stderr_lines).strip()

    def _ensure_ssh_bridge(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        script_src = f"REMOTE_PORT = {self.remote_port}\n" + REMOTE_HTTP_BRIDGE
        script_b64 = base64.b64encode(script_src.encode("utf-8")).decode("ascii")
        cmd = [
            "ssh",
            "-T",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=10",
            "-o", "ServerAliveInterval=15",
            "-o", "ServerAliveCountMax=3",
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
            self.close()
            raise RuntimeError(f"SSH 桥接 {self.ssh_host} 失败: {self._get_stderr() or exc}") from exc
        if not ready_line:
            time.sleep(0.05)
            err = self._get_stderr()
            self.close()
            raise RuntimeError(f"SSH 桥接 {self.ssh_host} 提前退出: {err or '无输出'}")
        ready = json.loads(ready_line.decode("utf-8"))
        if not ready.get("ready"):
            self.close()
            raise RuntimeError(f"SSH 桥接 {self.ssh_host} 初始化失败: {ready}")

    def close(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.poll() is None and proc.stdin is not None:
                proc.stdin.write(b'{"op":"quit"}\n')
                proc.stdin.flush()
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def raw_request(
        self,
        method: str,
        full_path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 120.0,
    ) -> tuple[int, dict[str, str], bytes]:
        req_headers = dict(headers or {})
        if self.mode == "public-token":
            req_headers["Authorization"] = f"Bearer {self.token}"
        if body is not None and "Content-Length" not in req_headers:
            req_headers["Content-Length"] = str(len(body))

        if self.mode == "ssh-exec":
            self._ensure_ssh_bridge()
            assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
            meta = {
                "method": method,
                "path": full_path,
                "headers": req_headers,
                "body_len": len(body) if body is not None else 0,
                "timeout": timeout,
            }
            self._proc.stdin.write((json.dumps(meta, ensure_ascii=False) + "\n").encode("utf-8"))
            if body:
                self._proc.stdin.write(body)
            self._proc.stdin.flush()
            resp_line = self._proc.stdout.readline()
            if not resp_line:
                err = self._get_stderr()
                self.close()
                raise RuntimeError(f"SSH 桥接请求无响应 ({method} {full_path}): {err}")
            resp_meta = json.loads(resp_line.decode("utf-8"))
            if "error" in resp_meta:
                raise RuntimeError(f"远端请求失败 ({method} {full_path}): {resp_meta['error']}")
            body_len = int(resp_meta.get("body_len", 0))
            raw = _read_exact(self._proc.stdout, body_len) if body_len > 0 else b""
            return int(resp_meta["status"]), dict(resp_meta.get("headers") or {}), raw

        if self._scheme == "https":
            conn: http.client.HTTPConnection = http.client.HTTPSConnection(
                self._host, self._port, timeout=timeout, context=self._ssl_ctx
            )
        else:
            conn = http.client.HTTPConnection(self._host, self._port, timeout=timeout)
        try:
            conn.request(method, full_path, body=body, headers=req_headers)
            resp = conn.getresponse()
            raw = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, resp_headers, raw
        finally:
            conn.close()

    def api_json(
        self,
        method: str,
        rel_path: str,
        payload: Any = None,
        query: dict[str, Any] | None = None,
        timeout: float = 120.0,
        use_root_prefix: bool = False,
    ) -> Any:
        base = self.prefix if use_root_prefix else self.ns
        full_path = f"{base}/{rel_path.lstrip('/')}"
        if query:
            clean_q = {k: str(v) for k, v in query.items() if v is not None and str(v) != ""}
            if clean_q:
                full_path += "?" + urlencode(clean_q)
        body: bytes | None = None
        headers: dict[str, str] = {"Accept": "application/json"}
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        status, resp_headers, raw = self.raw_request(method, full_path, body=body, headers=headers, timeout=timeout)
        parsed: Any = None
        if raw:
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except Exception:
                parsed = raw.decode("utf-8", "replace")
        if status >= 400:
            msg = ""
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                code = parsed["error"].get("code", "")
                em = parsed["error"].get("message", "")
                msg = f"{code}: {em}".strip(": ")
            else:
                msg = str(parsed)[:300]
            raise KinoAPIError(status, msg or "请求失败", payload=parsed, headers=resp_headers)
        return parsed

    def api_multipart(
        self,
        rel_path: str,
        fields: list[tuple[str, str]],
        files: list[tuple[str, str, bytes, str]],
        timeout: float = 300.0,
    ) -> Any:
        body, ctype = build_multipart(fields, files)
        full_path = f"{self.ns}/{rel_path.lstrip('/')}"
        status, resp_headers, raw = self.raw_request(
            "POST",
            full_path,
            body=body,
            headers={"Content-Type": ctype, "Accept": "application/json"},
            timeout=timeout,
        )
        parsed: Any = None
        if raw:
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except Exception:
                parsed = raw.decode("utf-8", "replace")
        if status >= 400:
            msg = ""
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                msg = f"{parsed['error'].get('code', '')}: {parsed['error'].get('message', '')}".strip(": ")
            else:
                msg = str(parsed)[:300]
            raise KinoAPIError(status, msg or "上传失败", payload=parsed, headers=resp_headers)
        return parsed

    def wait_job(self, job_id: str, timeout: float = 1800.0, interval: float = 2.0) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        last_stage = ""
        while True:
            job = self.api_json("GET", f"jobs/{quote(job_id, safe='')}")
            status = str(job.get("status", ""))
            stage = f"{status} {job.get('progressPct', 0)}% {job.get('stageText', '')}".strip()
            if stage != last_stage:
                print(f"[kino] 任务 {job_id}: {stage}", file=sys.stderr)
                last_stage = stage
            if status in ("succeeded", "failed"):
                return job
            if time.monotonic() >= deadline:
                raise TimeoutError(f"等待任务 {job_id} 超时（最后状态: {stage}）")
            time.sleep(interval)

    def wait_preprocess_for_media(self, media_ids: list[str], timeout: float = 1800.0, interval: float = 2.0) -> list[dict[str, Any]]:
        if not media_ids:
            return []
        wanted = set(media_ids)
        # 短暂轮询以发现刚入队的 preprocess 任务（limit=200 + 按 targetId 兜底，避免长番剧漏等）
        job_map: dict[str, str] = {}
        discover_deadline = time.monotonic() + 15.0
        while len(job_map) < len(wanted) and time.monotonic() < discover_deadline:
            jobs = self.api_json("GET", "jobs", query={"kind": "preprocess", "limit": 200}).get("jobs") or []
            for j in jobs:
                tid = str(j.get("targetId", ""))
                if tid in wanted and tid not in job_map:
                    job_map[tid] = str(j["id"])
            if len(job_map) < len(wanted):
                for mid in media_ids:
                    if mid in job_map:
                        continue
                    sub_jobs = self.api_json("GET", "jobs", query={"kind": "preprocess", "targetId": mid, "limit": 5}).get("jobs") or []
                    if sub_jobs:
                        job_map[mid] = str(sub_jobs[0]["id"])
            if len(job_map) < len(wanted):
                time.sleep(0.5)
        results: list[dict[str, Any]] = []
        for mid in media_ids:
            jid = job_map.get(mid)
            if jid:
                results.append(self.wait_job(jid, timeout=timeout, interval=interval))
        return results


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


# --- 子命令实现 ---


def cmd_status(client: KinoClient, _args: argparse.Namespace) -> int:
    health = client.api_json("GET", "healthz")
    telemetry = client.api_json("GET", "system/telemetry")
    _print_json({
        "ok": bool(health.get("ok")),
        "mode": client.mode,
        "target": client.target,
        "namespace": client.ns,
        "healthz": health,
        "telemetry": telemetry,
    })
    return 0


def cmd_diagnostics(client: KinoClient, args: argparse.Namespace) -> int:
    flt = "" if args.filter == "all" else args.filter
    res = client.api_json("GET", "diagnostics", query={"filter": flt})
    _print_json(res)
    return 0


def cmd_lookup(client: KinoClient, args: argparse.Namespace) -> int:
    sha = (args.sha256 or "").strip()
    local_info: dict[str, Any] | None = None
    if args.file:
        fp = Path(args.file).expanduser()
        if not fp.is_file():
            raise FileNotFoundError(f"文件不存在: {fp}")
        size, calc_sha = sha256_file(fp, show_progress=True)
        sha = calc_sha
        local_info = {"file": str(fp), "sizeBytes": size, "sha256": calc_sha}
    res = client.api_json(
        "GET",
        "lookup",
        query={
            "tmdb_id": args.tmdb,
            "imdb_id": args.imdb,
            "douban_id": args.douban,
            "bangumi_id": args.bangumi,
            "sha256": sha,
            "title": args.title,
            "year": args.year if args.year else None,
        },
    )
    if local_info is not None:
        res["localFile"] = local_info
    _print_json(res)
    return 0


def cmd_list_works(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json(
        "GET",
        "works",
        query={
            "kind": args.kind,
            "status": args.status,
            "preset": args.preset,
            "q": args.query,
            "sort": args.sort,
            "collectionId": args.collection_id,
            "personId": args.person_id,
            "tag": args.tag,
            "genre": args.genre,
            "region": args.region,
        },
    )
    _print_json(res)
    return 0


def cmd_get_work(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json("GET", f"works/{quote(args.work_id, safe='')}")
    _print_json(res)
    return 0


def cmd_upsert_work(client: KinoClient, args: argparse.Namespace) -> int:
    data = load_json_arg(args.file)
    if not isinstance(data, dict):
        raise ValueError("作品 JSON 顶层必须是对象")

    work_id = (args.work_id or data.get("workId") or "").strip()
    ext = data.get("externalIds") if isinstance(data.get("externalIds"), dict) else {}
    has_ext = any(str(ext.get(k, "")).strip() for k in ("tmdb", "imdb", "douban", "bangumi"))
    if not work_id and has_ext:
        lk = client.api_json(
            "GET",
            "lookup",
            query={
                "tmdb_id": ext.get("tmdb", ""),
                "imdb_id": ext.get("imdb", ""),
                "douban_id": ext.get("douban", ""),
                "bangumi_id": ext.get("bangumi", ""),
            },
        )
        if lk.get("found") and isinstance(lk.get("work"), dict):
            work_id = str(lk["work"]["id"])
    elif not work_id and str(data.get("title", "")).strip():
        lk = client.api_json(
            "GET",
            "lookup",
            query={
                "title": str(data.get("title", "")).strip(),
                "year": data.get("year") if data.get("year") else None,
            },
        )
        if lk.get("found") and isinstance(lk.get("work"), dict):
            work_id = str(lk["work"]["id"])

    if work_id:
        patch_allowed = {
            "title", "originalTitle", "sortTitle", "aliases", "year", "region",
            "genres", "runtimeMin", "synopsis", "status", "rating", "clearRating",
            "shortReview", "tags", "externalIds", "credits", "defaultAudioPref",
            "defaultSubPref", "hiddenFromContinue", "posterTone", "posterAccent",
        }
        patch_body = {k: v for k, v in data.items() if k in patch_allowed}
        if args.force:
            patch_body["forceOverwrite"] = True
            patch_body["fillEmptyOnly"] = False
        else:
            patch_body["fillEmptyOnly"] = True
            patch_body["forceOverwrite"] = False
        updated = client.api_json("PATCH", f"works/{quote(work_id, safe='')}", payload=patch_body)
        season_results = []
        if isinstance(data.get("seasons"), list) and data.get("seasons"):
            for sea in data["seasons"]:
                if isinstance(sea, dict) and "seasonNumber" in sea:
                    snum = int(sea["seasonNumber"])
                    sea_payload = dict(sea)
                    if args.force:
                        sea_payload["forceOverwrite"] = True
                        sea_payload["fillEmptyOnly"] = False
                    else:
                        sea_payload["fillEmptyOnly"] = True
                        sea_payload["forceOverwrite"] = False
                    season_results.append(
                        client.api_json("POST", f"series/{quote(work_id, safe='')}/seasons/{snum}/batch", payload=sea_payload)
                    )
            updated = client.api_json("GET", f"works/{quote(work_id, safe='')}").get("work", updated)
        out: dict[str, Any] = {"action": "updated", "work": updated}
        if season_results:
            out["seasonsUpserted"] = len(season_results)
        _print_json(out)
        return 0

    created_raw = client.api_json("POST", "works", payload=data)
    work_obj = created_raw.get("work", created_raw) if isinstance(created_raw, dict) else created_raw
    _print_json({"action": "created", "work": work_obj})
    return 0


def cmd_upsert_season(client: KinoClient, args: argparse.Namespace) -> int:
    data = load_json_arg(args.file)
    if args.force:
        data["forceOverwrite"] = True
        data["fillEmptyOnly"] = False
    else:
        data["fillEmptyOnly"] = True
        data["forceOverwrite"] = False
    res = client.api_json(
        "POST",
        f"series/{quote(args.work_id, safe='')}/seasons/{args.season_num}/batch",
        payload=data,
    )
    _print_json(res)
    return 0


def cmd_patch_season(client: KinoClient, args: argparse.Namespace) -> int:
    data = load_json_arg(args.file)
    if args.force:
        data["forceOverwrite"] = True
        data["fillEmptyOnly"] = False
    else:
        data["fillEmptyOnly"] = True
        data["forceOverwrite"] = False
    res = client.api_json("PATCH", f"seasons/{quote(args.season_id, safe='')}", payload=data)
    _print_json(res)
    return 0


def cmd_patch_episode(client: KinoClient, args: argparse.Namespace) -> int:
    data = load_json_arg(args.file)
    if args.force:
        data["forceOverwrite"] = True
        data["fillEmptyOnly"] = False
    else:
        data["fillEmptyOnly"] = True
        data["forceOverwrite"] = False
    res = client.api_json("PATCH", f"episodes/{quote(args.episode_id, safe='')}", payload=data)
    _print_json(res)
    return 0


def cmd_browse_local(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json("GET", "import/local/browse", query={"path": args.path})
    _print_json(res)
    return 0


def cmd_scan_local(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json("POST", "import/local/scan", payload={"path": args.path})
    _print_json(res)
    return 0


def cmd_import_local(client: KinoClient, args: argparse.Namespace) -> int:
    payload: dict[str, Any] = {
        "path": args.path,
        "transferMode": args.transfer_mode,
        "replace": bool(args.replace),
    }
    if args.work_id:
        payload["targetWorkId"] = args.work_id
    if args.episode_id:
        payload["episodeId"] = args.episode_id
    if args.season is not None:
        payload["seasonNumber"] = args.season
    if args.title:
        payload["title"] = args.title
    if args.year:
        payload["year"] = args.year

    job = client.api_json("POST", "import/local/commit", payload=payload)
    if not args.wait:
        _print_json({"job": job})
        return 0

    final_job = client.wait_job(str(job["id"]), timeout=args.timeout, interval=args.interval)
    out: dict[str, Any] = {"job": final_job}
    if final_job.get("status") != "succeeded":
        _print_json(out)
        return 1

    prep_failed = False
    if not args.no_wait_preprocess and final_job.get("resultJson"):
        try:
            res_obj = json.loads(final_job["resultJson"])
        except Exception:
            res_obj = {}
        media_ids = res_obj.get("mediaFileIds") or []
        if media_ids:
            prep_jobs = client.wait_preprocess_for_media(
                [str(x) for x in media_ids], timeout=args.timeout, interval=args.interval
            )
            out["preprocessJobs"] = prep_jobs
            if any(j.get("status") != "succeeded" for j in prep_jobs):
                prep_failed = True
    _print_json(out)
    return 1 if prep_failed else 0


def _save_state(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def cmd_upload_media(client: KinoClient, args: argparse.Namespace) -> int:
    fp = Path(args.file).expanduser()
    if not fp.is_file():
        raise FileNotFoundError(f"视频文件不存在: {fp}")

    size, sha = sha256_file(fp, show_progress=True)
    if not args.skip_hash_check:
        lk = client.api_json("GET", "lookup", query={"sha256": sha})
        if lk.get("found"):
            _print_json({
                "duplicate": True,
                "sha256": sha,
                "sizeBytes": size,
                "existingWork": lk.get("work"),
            })
            return 2

    chunk_mb = max(1, min(128, int(args.chunk_mb)))
    chunk_size = chunk_mb * 1024 * 1024
    state_path = Path(args.state_file).expanduser() if args.state_file else None
    upload_id = (args.upload_id or "").strip()

    if not upload_id and state_path and state_path.is_file():
        try:
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            if (
                saved.get("sha256") == sha
                and saved.get("sizeBytes") == size
                and saved.get("target") == client.target
                and saved.get("workId") == (args.work_id or "")
                and saved.get("episodeId") == (args.episode_id or "")
                and bool(saved.get("replace", False)) == bool(args.replace)
            ):
                upload_id = str(saved.get("uploadId", "")).strip()
        except Exception:
            upload_id = ""

    def _create_new_session() -> tuple[str, int]:
        created = client.api_json(
            "POST",
            "uploads",
            payload={
                "filename": fp.name,
                "expectedSize": size,
                "chunkSize": chunk_size,
                "expectedSha256": sha,
                "purpose": "media_replace" if args.replace else "media_import",
                "targetWorkId": args.work_id or "",
                "targetEpisodeId": args.episode_id or "",
            },
        )
        uid = str(created["uploadId"])
        off = int(created.get("offset", 0))
        if state_path:
            _save_state(
                state_path,
                {
                    "uploadId": uid,
                    "target": client.target,
                    "file": str(fp),
                    "sizeBytes": size,
                    "sha256": sha,
                    "workId": args.work_id or "",
                    "episodeId": args.episode_id or "",
                    "replace": bool(args.replace),
                },
            )
        return uid, off

    offset = 0
    if upload_id:
        head_path = f"{client.ns}/uploads/{quote(upload_id, safe='')}"
        st, hdrs, _ = client.raw_request("HEAD", head_path, timeout=30.0)
        if st == 200 and "upload-offset" in hdrs:
            offset = int(hdrs["upload-offset"])
            print(f"[kino] 断点续传 {upload_id}，从偏移 {offset}/{size} 继续", file=sys.stderr)
        else:
            print(f"[kino] 旧上传会话 {upload_id} 不可续传（HTTP {st}），将创建新会话", file=sys.stderr)
            upload_id = ""
            if state_path and state_path.is_file():
                try:
                    state_path.unlink()
                except Exception:
                    pass

    if not upload_id:
        upload_id, offset = _create_new_session()

    patch_path = f"{client.ns}/uploads/{quote(upload_id, safe='')}"
    recreated = False
    with fp.open("rb") as f:
        offset_retries = 0
        net_retries = 0
        while offset < size:
            f.seek(offset)
            chunk = f.read(chunk_size)
            if not chunk:
                break
            try:
                st, hdrs, raw = client.raw_request(
                    "PATCH",
                    patch_path,
                    body=chunk,
                    headers={
                        "Content-Type": "application/octet-stream",
                        "Upload-Offset": str(offset),
                    },
                    timeout=660.0,
                )
            except (RuntimeError, OSError, EOFError, http.client.HTTPException) as exc:
                if net_retries >= 3:
                    raise
                net_retries += 1
                backoff = float(2 ** (net_retries - 1))
                print(f"[kino] 分片网络/SSH 传输中断 ({exc})，{backoff:.0f}s 后重试 ({net_retries}/3)...", file=sys.stderr)
                client.close()
                time.sleep(backoff)
                h_st, h_hdrs, _ = client.raw_request("HEAD", patch_path, timeout=30.0)
                if h_st == 200 and "upload-offset" in h_hdrs:
                    offset = int(h_hdrs["upload-offset"])
                continue

            if st == 409 and "upload-offset" in hdrs and offset_retries < 3:
                offset = int(hdrs["upload-offset"])
                offset_retries += 1
                print(f"[kino] 偏移对齐至服务端权威偏移 {offset}", file=sys.stderr)
                continue
            if st in (404, 409, 410) and not recreated:
                print(f"[kino] 上传会话 {upload_id} 已失效（HTTP {st}），清理旧状态并重建会话", file=sys.stderr)
                recreated = True
                if state_path and state_path.is_file():
                    try:
                        state_path.unlink()
                    except Exception:
                        pass
                upload_id, offset = _create_new_session()
                patch_path = f"{client.ns}/uploads/{quote(upload_id, safe='')}"
                offset_retries = 0
                net_retries = 0
                continue
            if st >= 400:
                raise KinoAPIError(st, raw.decode("utf-8", "replace")[:300], headers=hdrs)
            offset_retries = 0
            net_retries = 0
            offset = int(hdrs.get("upload-offset", str(offset + len(chunk))))
            pct = (offset / size * 100.0) if size else 100.0
            print(
                f"[kino] 分片已上传: {pct:.1f}% ({offset / (1024**2):.1f}/{size / (1024**2):.1f} MiB)",
                file=sys.stderr,
            )

    complete_res = client.api_json(
        "POST",
        f"uploads/{quote(upload_id, safe='')}/complete",
        payload={
            "sha256": sha,
            "mode": "replace" if args.replace else "bind",
            "workId": args.work_id or "",
            "episodeId": args.episode_id or "",
        },
        timeout=660.0,
    )
    if state_path and state_path.is_file():
        try:
            state_path.unlink()
        except Exception:
            pass

    out: dict[str, Any] = {"uploadId": upload_id, "result": complete_res}
    prep_failed = False
    if args.wait and complete_res.get("jobId"):
        pj = client.wait_job(
            str(complete_res["jobId"]), timeout=args.timeout, interval=args.interval
        )
        out["preprocessJob"] = pj
        if pj.get("status") != "succeeded":
            prep_failed = True
    _print_json(out)
    return 1 if prep_failed else 0


def cmd_upload_artwork(client: KinoClient, args: argparse.Namespace) -> int:
    fp = Path(args.file).expanduser()
    if not fp.is_file():
        raise FileNotFoundError(f"图片文件不存在: {fp}")
    if fp.suffix.lower() not in IMAGE_EXTS:
        raise ValueError(f"不支持的图片格式: {fp.suffix}（仅支持 jpg/jpeg/png/webp）")
    ctype = mimetypes.guess_type(fp.name)[0] or "image/jpeg"
    res = client.api_multipart(
        f"targets/{quote(args.target_id, safe='')}/artwork/{quote(args.kind, safe='')}",
        fields=[],
        files=[("file", fp.name, fp.read_bytes(), ctype)],
    )
    _print_json(res)
    return 0


def cmd_upload_subtitle(client: KinoClient, args: argparse.Namespace) -> int:
    fp = Path(args.file).expanduser()
    if not fp.is_file():
        raise FileNotFoundError(f"字幕文件不存在: {fp}")
    if fp.suffix.lower() not in SUBTITLE_EXTS:
        raise ValueError(f"不支持的字幕格式: {fp.suffix}（仅支持 ass/ssa/srt/vtt）")
    fields: list[tuple[str, str]] = []
    if args.episode_id:
        fields.append(("episodeId", args.episode_id))
    if args.lang:
        fields.append(("lang", args.lang))
    if args.label:
        fields.append(("label", args.label))
    if args.forced:
        fields.append(("forced", "true"))
    res = client.api_multipart(
        f"targets/{quote(args.work_id, safe='')}/subtitles",
        fields=fields,
        files=[("file", fp.name, fp.read_bytes(), "text/plain; charset=utf-8")],
    )
    _print_json(res)
    return 0


def cmd_batch_subtitles(client: KinoClient, args: argparse.Namespace) -> int:
    files = collect_files(args.paths, SUBTITLE_EXTS)
    if not files:
        raise ValueError("未找到受支持的字幕文件（.ass/.ssa/.srt/.vtt）")
    total_matched = 0
    all_results: list[Any] = []
    batch: list[tuple[str, str, bytes, str]] = []
    batch_bytes = 0
    for fp in files:
        raw = fp.read_bytes()
        if batch and (len(batch) >= 30 or batch_bytes + len(raw) > 50 * 1024 * 1024):
            res = client.api_multipart(f"seasons/{quote(args.season_id, safe='')}/subtitles/batch", [], batch)
            total_matched += int(res.get("matched", 0))
            all_results.extend(res.get("results") or [])
            batch = []
            batch_bytes = 0
        batch.append(("files", fp.name, raw, "application/octet-stream"))
        batch_bytes += len(raw)
    if batch:
        res = client.api_multipart(f"seasons/{quote(args.season_id, safe='')}/subtitles/batch", [], batch)
        total_matched += int(res.get("matched", 0))
        all_results.extend(res.get("results") or [])
    _print_json({"matched": total_matched, "total": len(files), "results": all_results})
    return 0


def cmd_list_fonts(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json("GET", "fonts", query={"workId": args.work_id})
    _print_json(res)
    return 0


def cmd_upload_font(client: KinoClient, args: argparse.Namespace) -> int:
    if args.scope == "work" and not args.work_id:
        raise ValueError("--scope work 时必须指定 --work-id")
    files = collect_files(args.paths, FONT_EXTS)
    if not files:
        raise ValueError("未找到受支持的字体文件（.ttf/.otf/.ttc/.woff2/.woff）")
    fields = [("scope", args.scope)]
    if args.work_id:
        fields.append(("workId", args.work_id))
    added: list[Any] = []
    errors: list[str] = []
    batch: list[tuple[str, str, bytes, str]] = []
    batch_bytes = 0
    for fp in files:
        raw = fp.read_bytes()
        if batch and (len(batch) >= 20 or batch_bytes + len(raw) > 40 * 1024 * 1024):
            res = client.api_multipart("fonts", fields, batch)
            added.extend(res.get("added") or res.get("fonts") or [])
            errors.extend(res.get("errors") or [])
            batch = []
            batch_bytes = 0
        batch.append(("files", fp.name, raw, "application/octet-stream"))
        batch_bytes += len(raw)
    if batch:
        res = client.api_multipart("fonts", fields, batch)
        added.extend(res.get("added") or res.get("fonts") or [])
        errors.extend(res.get("errors") or [])
    out: dict[str, Any] = {"count": len(added), "fonts": added}
    if errors:
        out["errors"] = errors
    _print_json(out)
    return 0


def cmd_list_jobs(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json("GET", "jobs", query={"kind": args.kind})
    _print_json(res)
    return 0


def cmd_wait_job(client: KinoClient, args: argparse.Namespace) -> int:
    job = client.wait_job(args.job_id, timeout=args.timeout, interval=args.interval)
    _print_json(job)
    return 0 if job.get("status") == "succeeded" else 1


def _parse_csv_ids(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [x.strip() for x in raw.split(",") if x.strip()]


def cmd_list_collections(client: KinoClient, _args: argparse.Namespace) -> int:
    _print_json(client.api_json("GET", "collections"))
    return 0


def cmd_create_collection(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json(
        "POST",
        "collections",
        payload={
            "name": args.name,
            "kind": args.kind,
            "description": args.description or "",
            "workIds": _parse_csv_ids(args.work_ids),
        },
    )
    _print_json(res)
    return 0


def cmd_update_collection(client: KinoClient, args: argparse.Namespace) -> int:
    payload: dict[str, Any] = {}
    if args.name is not None:
        payload["name"] = args.name
    if args.kind is not None:
        payload["kind"] = args.kind
    if args.description is not None:
        payload["description"] = args.description
    res = client.api_json("PATCH", f"collections/{quote(args.collection_id, safe='')}", payload=payload)
    _print_json(res)
    return 0


def cmd_reorder_collection(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json(
        "PUT",
        f"collections/{quote(args.collection_id, safe='')}/order",
        payload={"workIds": _parse_csv_ids(args.work_ids)},
    )
    _print_json(res)
    return 0


def cmd_add_collection_items(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json(
        "POST",
        f"collections/{quote(args.collection_id, safe='')}/items",
        payload={"workIds": _parse_csv_ids(args.work_ids)},
    )
    _print_json(res)
    return 0


def cmd_remove_collection_item(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json(
        "DELETE",
        f"collections/{quote(args.collection_id, safe='')}/items/{quote(args.work_id, safe='')}",
    )
    _print_json(res)
    return 0


def cmd_list_persons(client: KinoClient, _args: argparse.Namespace) -> int:
    _print_json(client.api_json("GET", "persons"))
    return 0


def cmd_merge_person(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json(
        "POST",
        f"persons/{quote(args.target_id, safe='')}/merge",
        payload={"sourcePersonId": args.source},
    )
    _print_json(res)
    return 0


def cmd_list_logs(client: KinoClient, args: argparse.Namespace) -> int:
    res = client.api_json(
        "GET",
        "diary/logs",
        query={"workId": args.work_id, "year": args.year if args.year else None},
    )
    _print_json(res)
    return 0


def cmd_add_log(client: KinoClient, args: argparse.Namespace) -> int:
    if args.file:
        payload = load_json_arg(args.file)
    else:
        if not args.work_id:
            raise ValueError("未传 --file 时必须指定 --work-id")
        payload = {
            "workId": args.work_id,
            "scope": args.scope,
            "date": args.date or "",
            "roundLabel": args.round_label or "",
            "sourceType": args.source_type or "manual",
            "sourceLabel": args.source_label or "",
            "note": args.note or "",
        }
        if args.season_id:
            payload["seasonId"] = args.season_id
        if args.episode_id:
            payload["episodeId"] = args.episode_id
        if args.rating is not None:
            payload["rating"] = args.rating
        if args.duration_min:
            payload["durationMin"] = args.duration_min
    res = client.api_json("POST", "diary/logs", payload=payload)
    _print_json(res)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kino_client.py",
        description="Kino 个人影视库入库、诊断补全与片库维护客户端（纯 Python 标准库）。",
    )
    p.add_argument("--ssh", default=None, help="SSH 目标主机别名（默认 nas，外出可用 vps）")
    p.add_argument("--remote-port", type=int, default=DEFAULT_REMOTE_PORT, help="远端回环端口（默认 18091）")
    p.add_argument("--direct-url", default="", help="直接访问的 HTTP/HTTPS 根地址（如 http://127.0.0.1:18091/kino）")
    p.add_argument("--public-url", default="", help="公网 /ingest/v1/ 根地址（需配合 --token 或 KINO_INGEST_TOKEN）")
    p.add_argument("--token", default="", help="导入专用 Bearer Token（优先建议通过环境变量 KINO_INGEST_TOKEN 传入）")
    p.add_argument("--ca-cert", default="", help="可选自定义 CA 证书路径")

    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="检查 Kino 健康状态与系统概览").set_defaults(func=cmd_status)

    sp = sub.add_parser("diagnostics", help="只读片库诊断查询")
    sp.add_argument(
        "--filter",
        default="all",
        choices=["all", "archive_want", "missing_zh_sub", "missing_meta"],
        help="诊断过滤器",
    )
    sp.set_defaults(func=cmd_diagnostics)

    sp = sub.add_parser("lookup", help="按外部 ID、标题年份或文件 SHA-256 查重")
    sp.add_argument("--tmdb", default="", help="TMDB ID")
    sp.add_argument("--imdb", default="", help="IMDb ID（如 tt1160419）")
    sp.add_argument("--douban", default="", help="豆瓣 ID")
    sp.add_argument("--bangumi", default="", help="Bangumi ID")
    sp.add_argument("--sha256", default="", help="视频原件 SHA-256")
    sp.add_argument("--file", default="", help="本地视频文件路径（自动计算 SHA-256 查重）")
    sp.add_argument("--title", default="", help="片名或原名")
    sp.add_argument("--year", type=int, default=0, help="首映年份")
    sp.set_defaults(func=cmd_lookup)

    sp = sub.add_parser("list-works", help="列出或筛选片库作品")
    sp.add_argument("--kind", default="", choices=["", "movie", "series"])
    sp.add_argument("--status", default="", choices=["", "want", "watching", "watched", "dropped"])
    sp.add_argument("--preset", default="")
    sp.add_argument("--q", dest="query", default="", help="搜索词")
    sp.add_argument("--sort", default="recent")
    sp.add_argument("--collection-id", default="")
    sp.add_argument("--person-id", default="")
    sp.add_argument("--tag", default="")
    sp.add_argument("--genre", default="")
    sp.add_argument("--region", default="")
    sp.set_defaults(func=cmd_list_works)

    sp = sub.add_parser("get-work", help="获取单个作品完整详情（含季集、媒体、字幕与日志）")
    sp.add_argument("work_id", help="作品 ID（work_...）")
    sp.set_defaults(func=cmd_get_work)

    sp = sub.add_parser("upsert-work", help="幂等创建或增量补全作品（默认不覆盖已有非空字段）")
    sp.add_argument("--file", required=True, help="作品 JSON 文件路径（或 - 从 stdin 读取）")
    sp.add_argument("--work-id", default="", help="显式指定已有作品 ID")
    sp.add_argument("--force", action="store_true", help="显式强制覆盖已有非空字段（须先获用户确认）")
    sp.set_defaults(func=cmd_upsert_work)

    sp = sub.add_parser("upsert-season", help="批量创建或更新剧集单季及分集元数据（含 Season 0，默认不覆盖已有非空字段）")
    sp.add_argument("work_id", help="剧集作品 ID")
    sp.add_argument("season_num", type=int, help="季号（0 表示特别篇/OVA）")
    sp.add_argument("--file", required=True, help="单季 JSON 文件路径（或 -）")
    sp.add_argument("--force", action="store_true", help="显式强制覆盖已有非空字段")
    sp.set_defaults(func=cmd_upsert_season)

    sp = sub.add_parser("patch-season", help="增量补全或修改单季元数据")
    sp.add_argument("season_id", help="季 ID（sea_...）")
    sp.add_argument("--file", required=True, help="JSON 文件路径（或 -）")
    sp.add_argument("--force", action="store_true", help="强制覆盖已有非空字段")
    sp.set_defaults(func=cmd_patch_season)

    sp = sub.add_parser("patch-episode", help="增量补全或修改单集元数据")
    sp.add_argument("episode_id", help="单集 ID（ep_...）")
    sp.add_argument("--file", required=True, help="JSON 文件路径（或 -）")
    sp.add_argument("--force", action="store_true", help="强制覆盖已有非空字段")
    sp.set_defaults(func=cmd_patch_episode)

    sp = sub.add_parser("browse-local", help="浏览 nas 本机或已挂载移动硬盘目录")
    sp.add_argument("--path", default="", help="nas 绝对目录路径（默认浏览配置的根目录）")
    sp.set_defaults(func=cmd_browse_local)

    sp = sub.add_parser("scan-local", help="扫描 nas 路径下的电影/剧集候选与同目录字幕字体")
    sp.add_argument("path", help="nas 绝对路径")
    sp.set_defaults(func=cmd_scan_local)

    sp = sub.add_parser("import-local", help="从 nas 本机或外接盘零分片直导视频原件")
    sp.add_argument("--path", required=True, help="nas 上的视频文件或整季文件夹绝对路径")
    sp.add_argument("--work-id", default="", help="绑定的作品 ID")
    sp.add_argument("--episode-id", default="", help="绑定的单集 ID（单集导入时填写）")
    sp.add_argument("--season", type=int, default=None, help="整季导入默认季号")
    sp.add_argument("--title", default="", help="未指定 work-id 时的作品标题")
    sp.add_argument("--year", type=int, default=0, help="未指定 work-id 时的年份")
    sp.add_argument("--transfer-mode", default="copy", choices=["copy", "move", "hardlink"], help="导入传输模式（默认只读安全 copy）")
    sp.add_argument("--replace", action="store_true", help="洗版替换已有原件（旧原件移入回收站）")
    sp.add_argument("--wait", action="store_true", help="等待导入与预处理任务完成")
    sp.add_argument("--no-wait-preprocess", action="store_true", help="仅等待 local_import 完成，不等 preprocess")
    sp.add_argument("--timeout", type=float, default=1800.0, help="等待超时秒数（默认 1800）")
    sp.add_argument("--interval", type=float, default=2.0, help="轮询间隔秒数（默认 2）")
    sp.set_defaults(func=cmd_import_local)

    sp = sub.add_parser("upload-media", help="将本地大视频文件以 64 MiB 分片断点续传至 Kino")
    sp.add_argument("file", help="本地视频文件路径")
    sp.add_argument("--work-id", required=True, help="目标作品 ID")
    sp.add_argument("--episode-id", default="", help="目标单集 ID（剧集单集上传时填写）")
    sp.add_argument("--replace", action="store_true", help="洗版替换已有原件（旧原件移入回收站）")
    sp.add_argument("--chunk-mb", type=int, default=DEFAULT_CHUNK_MB, help="单片大小 MiB（1..128，默认 64）")
    sp.add_argument("--upload-id", default="", help="显式续传已有的 uploadId")
    sp.add_argument("--state-file", default="", help="保存断点续传状态的私有 JSON 文件路径")
    sp.add_argument("--skip-hash-check", action="store_true", help="跳过上传前 SHA-256 查重预检")
    sp.add_argument("--wait", action="store_true", help="等待 preprocess 预处理完成")
    sp.add_argument("--timeout", type=float, default=1800.0, help="等待超时秒数")
    sp.add_argument("--interval", type=float, default=2.0, help="轮询间隔秒数")
    sp.set_defaults(func=cmd_upload_media)

    sp = sub.add_parser("upload-artwork", help="上传作品海报/背景图或单集剧照")
    sp.add_argument("target_id", help="作品 ID（poster/backdrop）或单集 ID（still）")
    sp.add_argument("kind", choices=["poster", "backdrop", "still"], help="素材类型")
    sp.add_argument("file", help="本地图片路径")
    sp.set_defaults(func=cmd_upload_artwork)

    sp = sub.add_parser("upload-subtitle", help="上传单条外挂字幕（自动转无 BOM UTF-8）")
    sp.add_argument("work_id", help="作品 ID")
    sp.add_argument("file", help="本地字幕文件路径")
    sp.add_argument("--episode-id", default="", help="剧集单集 ID")
    sp.add_argument("--lang", default="", help="语言代码（如 zh / zh-Hant / en / ja）")
    sp.add_argument("--label", default="", help="显示标签（如 简英双语 / 简体中文）")
    sp.add_argument("--forced", action="store_true", help="标记为强制注释字幕")
    sp.set_defaults(func=cmd_upload_subtitle)

    sp = sub.add_parser("batch-subtitles", help="批量上传整季外挂字幕并按集号自动配对")
    sp.add_argument("season_id", help="季 ID（sea_...）")
    sp.add_argument("paths", nargs="+", help="字幕文件或包含字幕的目录路径")
    sp.set_defaults(func=cmd_batch_subtitles)

    sp = sub.add_parser("list-fonts", help="查询已有全局/作品/内封字体库")
    sp.add_argument("--work-id", default="", help="按作品过滤")
    sp.set_defaults(func=cmd_list_fonts)

    sp = sub.add_parser("upload-font", help="上传 ASS/SSA 字幕字体至全局或作品字体库")
    sp.add_argument("paths", nargs="+", help="字体文件或字体目录路径")
    sp.add_argument("--scope", default="global", choices=["global", "work"], help="字体作用域")
    sp.add_argument("--work-id", default="", help="scope=work 时的作品 ID")
    sp.set_defaults(func=cmd_upload_font)

    sp = sub.add_parser("list-jobs", help="列出近期后台任务")
    sp.add_argument("--kind", default="", choices=["", "local_import", "preprocess", "export_mp4", "sha256_audit"])
    sp.set_defaults(func=cmd_list_jobs)

    sp = sub.add_parser("wait-job", help="轮询等待指定后台任务完成")
    sp.add_argument("job_id", help="任务 ID（job_...）")
    sp.add_argument("--timeout", type=float, default=1800.0)
    sp.add_argument("--interval", type=float, default=2.0)
    sp.set_defaults(func=cmd_wait_job)

    sub.add_parser("list-collections", help="列出全部合集与片单").set_defaults(func=cmd_list_collections)

    sp = sub.add_parser("create-collection", help="新建有序系列或主题片单")
    sp.add_argument("--name", required=True, help="合集名称")
    sp.add_argument("--kind", default="curated", choices=["ordered", "curated"], help="ordered=有序系列, curated=主题片单")
    sp.add_argument("--description", default="", help="合集简介")
    sp.add_argument("--work-ids", default="", help="逗号分隔的作品 ID 列表")
    sp.set_defaults(func=cmd_create_collection)

    sp = sub.add_parser("update-collection", help="修改合集名称、类型或简介")
    sp.add_argument("collection_id", help="合集 ID（col_...）")
    sp.add_argument("--name", default=None)
    sp.add_argument("--kind", default=None, choices=["ordered", "curated"])
    sp.add_argument("--description", default=None)
    sp.set_defaults(func=cmd_update_collection)

    sp = sub.add_parser("reorder-collection", help="原子同步合集内完整作品列表与顺序")
    sp.add_argument("collection_id", help="合集 ID（col_...）")
    sp.add_argument("--work-ids", required=True, help="逗号分隔的完整作品 ID 顺序列表")
    sp.set_defaults(func=cmd_reorder_collection)

    sp = sub.add_parser("add-collection-items", help="向合集末尾追加一个或多个作品")
    sp.add_argument("collection_id", help="合集 ID（col_...）")
    sp.add_argument("--work-ids", required=True, help="逗号分隔的作品 ID 列表")
    sp.set_defaults(func=cmd_add_collection_items)

    sp = sub.add_parser("remove-collection-item", help="从合集中移除指定作品")
    sp.add_argument("collection_id", help="合集 ID（col_...）")
    sp.add_argument("work_id", help="待移除的作品 ID（work_...）")
    sp.set_defaults(func=cmd_remove_collection_item)

    sub.add_parser("list-persons", help="列出全部影人及其作品数与重复候选").set_defaults(func=cmd_list_persons)

    sp = sub.add_parser("merge-person", help="将重复源影人原子合并至主影人")
    sp.add_argument("target_id", help="保留的主影人 ID（per_...）")
    sp.add_argument("--source", required=True, help="待合并移除的源影人 ID（per_...）")
    sp.set_defaults(func=cmd_merge_person)

    sp = sub.add_parser("list-logs", help="查询观影多刷日志")
    sp.add_argument("--work-id", default="", help="按作品过滤")
    sp.add_argument("--year", type=int, default=0, help="按年份过滤")
    sp.set_defaults(func=cmd_list_logs)

    sp = sub.add_parser("add-log", help="新增一条观影/多刷/影院补录日志")
    sp.add_argument("--file", default="", help="日志 JSON 文件路径（或 -）；省略则使用下方命令行参数")
    sp.add_argument("--work-id", default="")
    sp.add_argument("--season-id", default="")
    sp.add_argument("--episode-id", default="")
    sp.add_argument("--scope", default="work", choices=["work", "season", "episode"])
    sp.add_argument("--date", default="", help="观影日期 YYYY-MM-DD")
    sp.add_argument("--round-label", default="", help="如 首刷 / 二刷")
    sp.add_argument("--source-type", default="manual", help="如 cinema / manual / online / external")
    sp.add_argument("--source-label", default="", help="来源补充说明（如 IMAX / 豆瓣迁移）")
    sp.add_argument("--rating", type=float, default=None, help="当时评分 0.5..5.0")
    sp.add_argument("--note", default="", help="观影短评")
    sp.add_argument("--duration-min", type=int, default=0, help="片长（分钟）")
    sp.set_defaults(func=cmd_add_log)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    client = KinoClient(
        ssh_host=args.ssh,
        remote_port=args.remote_port,
        direct_url=args.direct_url,
        public_url=args.public_url,
        token=args.token,
        ca_cert=args.ca_cert,
    )
    try:
        return int(args.func(client, args))
    except KinoAPIError as exc:
        _print_json({"ok": False, "status": exc.status, "error": exc.message, "detail": exc.payload})
        return 1
    except Exception as exc:
        print(f"[kino] 错误: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
