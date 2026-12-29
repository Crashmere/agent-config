#!/usr/bin/env python3
"""AICalendar v1 客户端：仅依赖标准库，默认通过 SSH stdio 桥接直连 nas 回环端口，免去本地配置、令牌与 CA 证书。"""
import argparse
import atexit
from contextlib import contextmanager
import datetime as dt
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading
import time
from urllib.parse import urlencode, urlparse


DEFAULT_SSH_HOST = os.environ.get('AICALENDAR_SSH_HOST', 'nas')
DEFAULT_REMOTE_PORT = int(os.environ.get('AICALENDAR_REMOTE_PORT', '18086'))
DEFAULT_BASE_PATH = '/aicalendar'

REMOTE_HTTP_BRIDGE = r"""
import http.client, json, sys

remote_port = int(sys.argv[1])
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
                    chunk = resp.read(384 * 1024)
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


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def load(path):
    return json.loads(Path(path).expanduser().read_text(encoding='utf-8'))


def private_write(path, value):
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # 计划文件不可变：绝不覆盖已有计划或符号链接。
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as out:
        json.dump(value, out, ensure_ascii=False, indent=2)
        out.write('\n')


def _read_exact(stream, n):
    chunks = []
    rem = n
    while rem > 0:
        buf = stream.read(rem)
        if not buf:
            raise EOFError('Unexpected EOF from SSH bridge')
        chunks.append(buf)
        rem -= len(buf)
    return b''.join(chunks)


def _resolve_ssh_origin(host):
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', host):
        raise ValueError(f'Invalid SSH host alias: {host}')
    proc = subprocess.run(
        ['ssh', '-G', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', host],
        capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=10,
    )
    if proc.returncode != 0:
        raise ValueError(f'ssh -G {host} failed: {proc.stderr.strip()}')
    match = re.search(r'(?m)^hostname\s+(.+)$', proc.stdout)
    hostname = match.group(1).strip() if match else host
    public_host = f'[{hostname}]' if ':' in hostname else hostname
    port = ':8443' if host == 'vps' else ''
    return f'https://{public_host}{port}'


class _BridgeStreamReader:
    def __init__(self, stdout):
        self._stdout = stdout
        self._buf = bytearray()
        self._eof = False

    def read(self, size=-1):
        while not self._eof and (size < 0 or len(self._buf) < size):
            line = self._stdout.readline()
            if not line:
                raise EOFError('Unexpected EOF while streaming archive download')
            meta = json.loads(line.decode('utf-8'))
            chunk_len = int(meta.get('chunk_len', 0))
            if chunk_len == 0:
                self._eof = True
                break
            self._buf.extend(_read_exact(self._stdout, chunk_len))
        if size < 0 or size >= len(self._buf):
            data = bytes(self._buf)
            self._buf.clear()
            return data
        data = bytes(self._buf[:size])
        del self._buf[:size]
        return data


class Client:
    def __init__(self, ssh_host=None, direct_url=None, remote_port=DEFAULT_REMOTE_PORT, origin=None):
        self.direct_url = (direct_url or os.environ.get('AICALENDAR_DIRECT_URL') or '').rstrip('/')
        self.ssh_host = ssh_host or DEFAULT_SSH_HOST
        self.remote_port = int(remote_port)
        self._proc = None
        self._stderr_lines = []
        self._stderr_lock = threading.Lock()
        self._upload_ready = False

        if self.direct_url:
            parsed = urlparse(self.direct_url)
            if parsed.scheme not in ('http', 'https') or not parsed.hostname:
                raise ValueError(f'Invalid --direct-url: {self.direct_url}')
            self.base = self.direct_url
            self.origin = origin or f'{parsed.scheme}://{parsed.netloc}'
            self.calendar_url = self.direct_url + '/'
            self._direct_host = parsed.hostname
            self._direct_port = parsed.port or (443 if parsed.scheme == 'https' else 80)
            self._direct_scheme = parsed.scheme
            self._base_path = parsed.path.rstrip('/')
        else:
            self.origin = origin or _resolve_ssh_origin(self.ssh_host)
            self.base = f'ssh://{self.ssh_host}:{self.remote_port}{DEFAULT_BASE_PATH}'
            self.calendar_url = f'{self.origin}{DEFAULT_BASE_PATH}/'
            self._base_path = DEFAULT_BASE_PATH

        atexit.register(self.close)

    def _ensure_bridge(self):
        if self._proc is not None and self._proc.poll() is None:
            return
        self._stderr_lines.clear()
        remote_cmd = f'python3 -u -c {shlex.quote(REMOTE_HTTP_BRIDGE)} {self.remote_port}'
        cmd = [
            'ssh',
            '-o', 'BatchMode=yes',
            '-o', 'StrictHostKeyChecking=yes',
            '-o', 'ConnectTimeout=10',
            '-o', 'ServerAliveInterval=15',
            '-o', 'ServerAliveCountMax=3',
            self.ssh_host,
            remote_cmd,
        ]
        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        def _drain_stderr(stream):
            for raw in iter(stream.readline, b''):
                line = raw.decode('utf-8', errors='replace').rstrip()
                if line:
                    with self._stderr_lock:
                        self._stderr_lines.append(line)
                        if len(self._stderr_lines) > 20:
                            self._stderr_lines.pop(0)

        threading.Thread(target=_drain_stderr, args=(self._proc.stderr,), daemon=True).start()
        ready_line = self._proc.stdout.readline()
        if not ready_line:
            time.sleep(0.1)
            with self._stderr_lock:
                err = ' | '.join(self._stderr_lines)
            self.close()
            raise ValueError(f'SSH bridge to {self.ssh_host} failed to start: {err or "empty response"}')
        meta = json.loads(ready_line.decode('utf-8'))
        if not meta.get('ready'):
            self.close()
            raise ValueError(f'Unexpected SSH bridge handshake: {meta}')

    def close(self):
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.poll() is None and proc.stdin:
                proc.stdin.write(b'{"op":"quit"}\n')
                proc.stdin.flush()
                proc.stdin.close()
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def _raw_http(self, method, api_path, data=None, headers=None, timeout=35, stream_resp=False):
        full_path = f'{self._base_path}/api/v1/{api_path}'
        req_headers = dict(headers or {})
        if method not in ('GET', 'HEAD', 'OPTIONS'):
            req_headers.setdefault('Origin', self.origin)
        if self.direct_url:
            conn_cls = http.client.HTTPSConnection if self._direct_scheme == 'https' else http.client.HTTPConnection
            conn = conn_cls(self._direct_host, self._direct_port, timeout=timeout)
            try:
                conn.request(method, full_path, body=data, headers=req_headers)
                resp = conn.getresponse()
                if stream_resp and resp.status == 200:
                    return resp.status, resp, conn
                raw = resp.read()
                conn.close()
                return resp.status, raw, None
            except Exception:
                conn.close()
                raise

        self._ensure_bridge()
        meta = {
            'method': method,
            'path': full_path,
            'headers': req_headers,
            'timeout': timeout,
            'body_len': len(data) if data is not None else 0,
            'stream_resp': stream_resp,
        }
        self._proc.stdin.write((json.dumps(meta, ensure_ascii=False) + '\n').encode('utf-8'))
        if data:
            self._proc.stdin.write(data)
        self._proc.stdin.flush()

        resp_line = self._proc.stdout.readline()
        if not resp_line:
            with self._stderr_lock:
                err = ' | '.join(self._stderr_lines)
            self.close()
            raise OSError(f'SSH bridge disconnected ({self.ssh_host}): {err}')
        resp_meta = json.loads(resp_line.decode('utf-8'))
        if 'error' in resp_meta:
            raise OSError(resp_meta['error'])
        status = int(resp_meta['status'])
        if stream_resp and resp_meta.get('stream'):
            return status, _BridgeStreamReader(self._proc.stdout), None
        body_len = int(resp_meta.get('body_len', 0))
        raw = _read_exact(self._proc.stdout, body_len) if body_len > 0 else b''
        return status, raw, None

    def network_error(self, error):
        self._upload_ready = False
        route = self.direct_url or f'ssh:{self.ssh_host}'
        return ValueError(f'Request via {route} failed: {error}. Preserve the original plan and files; resume when reachable.')

    def request(self, path, body=None, retry=False, timeout=None):
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
        if data is not None and len(data) > 1048576:
            raise ValueError('Batch exceeds 1 MiB')
        if data is not None and not self._upload_ready:
            self.request('imports', timeout=10)
            self._upload_ready = True
        method = 'GET' if data is None else 'POST'
        headers = {'Content-Type': 'application/json'} if data is not None else {}
        attempts = 3 if retry else 1
        request_timeout = timeout if timeout is not None else (35 if data is not None else 15)
        for attempt in range(attempts):
            try:
                status, raw, _ = self._raw_http(method, path, data=data, headers=headers, timeout=request_timeout)
            except (OSError, EOFError, TimeoutError, http.client.HTTPException) as error:
                if attempt + 1 < attempts:
                    time.sleep(attempt + 1)
                    continue
                raise self.network_error(error) from None
            if 200 <= status < 300:
                return json.loads(raw.decode('utf-8')) if raw else {}
            try:
                payload = json.loads(raw.decode('utf-8'))
            except ValueError:
                payload = {'error': raw.decode('utf-8', errors='replace') or 'non-JSON response'}
            if status in (429, 502, 503, 504) and attempt + 1 < attempts:
                time.sleep(attempt + 1)
                continue
            raise ValueError(json.dumps({'http_status': status, 'response': payload}, ensure_ascii=False))

    @contextmanager
    def download(self, path):
        conn = None
        try:
            status, reader, conn = self._raw_http('GET', path, timeout=120, stream_resp=True)
            if status != 200:
                try:
                    payload = json.loads(reader.decode('utf-8'))
                except Exception:
                    payload = {'error': 'download failed'}
                raise ValueError(json.dumps({'http_status': status, 'response': payload}, ensure_ascii=False))
            yield reader
        except (OSError, EOFError, TimeoutError, http.client.HTTPException) as error:
            self.close()
            raise self.network_error(error) from None
        except Exception:
            if conn is None:
                self.close()
            raise
        finally:
            if conn is not None:
                conn.close()

    def activities(self, source=None):
        items = []
        while True:
            query = {'offset': len(items), 'limit': 1000, 'include_hidden': 'true'}
            if source:
                query['source'] = source
            page = self.request('activities?' + urlencode(query), retry=True)
            items.extend(page['items'])
            if len(items) >= page['total'] or not page['items']:
                return items


def validate(payload):
    records = payload.get('records')
    if payload.get('schema_version') != 1 or not isinstance(records, list):
        raise ValueError('Expected schema_version=1 and records array')
    keys = set()
    for index, record in enumerate(records):
        required = {'source', 'external_id', 'activity_date', 'timezone', 'title', 'summary', 'tags', 'spans', 'quality', 'provenance', 'record_state', 'user_message_count', 'first_activity_at', 'last_activity_at'}
        if required - record.keys():
            raise ValueError(f'Record {index + 1} missing fields: {sorted(required - record.keys())}')
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}', record['source']):
            raise ValueError('Invalid source namespace')
        key = (record['source'], record['external_id'])
        if key in keys or not key[1]:
            raise ValueError('Missing or duplicate external_id in this input')
        keys.add(key)
        dt.date.fromisoformat(record['activity_date'])
        count = record['user_message_count']
        if count is not None and (type(count) is not int or count < 0):
            raise ValueError('user_message_count must be a nonnegative integer or null')
        if (count is None) != (record['quality']['count'] == 'unknown'):
            raise ValueError('Unknown counts require null and quality.count=unknown')
        if record['record_state'] not in ('partial', 'final'):
            raise ValueError('Invalid record_state')
        if not record['title'].strip():
            raise ValueError('Title cannot be empty')
    if not records and not payload.get('coverage'):
        raise ValueError('No records or coverage supplied')
    return records


def prepare(payload, client, upsert):
    records = validate(payload)
    if upsert:
        existing = {}
        for source in sorted({r['source'] for r in records}):
            for item in client.activities(source):
                existing[(source, item['record']['external_id'])] = item
        for record in records:
            record.pop('expected_version', None)
            item = existing.get((record['source'], record['external_id']))
            if item:
                if not record.get('source_label') and item['record'].get('source_label'):
                    record['source_label'] = item['record']['source_label']
                record['expected_version'] = item['version']
    else:
        for record in records:
            record.pop('expected_version', None)
    batches = []
    current = []

    def batch(rows, coverage=None):
        value = {'schema_version': 1, 'mode': 'upsert' if upsert else 'insert_only', 'records': rows}
        if coverage:
            value['coverage'] = coverage
        value['idempotency_key'] = 'skill-' + digest(value)
        return value

    for record in records:
        trial = batch(current + [record])
        if len(trial['records']) > 200 or len(json.dumps(trial, ensure_ascii=False).encode('utf-8')) > 850000:
            if not current:
                raise ValueError('A single record exceeds the batch size')
            batches.append(batch(current))
            current = []
        current.append(record)
    if current:
        batches.append(batch(current))
    # 覆盖范围声明仅在所有记录批次全部成功后提交。
    coverage = payload.get('coverage', [])
    for i in range(0, len(coverage), 40):
        batches.append(batch([], coverage[i:i + 40]))
    plan = {'plan_version': 1, 'base_url': client.base if client else None, 'created_at': dt.datetime.now(dt.timezone.utc).isoformat(), 'batches': batches}
    plan['digest'] = digest(batches)
    return plan


def add_connection_args(parser):
    parser.add_argument('--ssh', default=None, help=f'SSH 主机别名（默认 {DEFAULT_SSH_HOST}，外出可用 vps）')
    parser.add_argument('--direct-url', default=None, help='直接访问的基地址（如在 nas 本机使用 http://127.0.0.1:18086/aicalendar）')
    parser.add_argument('--remote-port', type=int, default=DEFAULT_REMOTE_PORT, help=f'远端回环端口（默认 {DEFAULT_REMOTE_PORT}）')
    parser.add_argument('--origin', default=None, help='覆盖写入请求使用的 Origin 头（默认由 SSH 主机名自动推导）')


def make_client(args):
    return Client(ssh_host=args.ssh, direct_url=args.direct_url, remote_port=args.remote_port, origin=args.origin)


def run(args):
    if args.command == 'validate':
        value = load(args.file)
        records = validate(value)
        return {'valid': True, 'records': len(records), 'note': 'Core offline validation passed; server preview performs authoritative validation.'}
    client = make_client(args)
    try:
        if args.command == 'status':
            return client.request('imports', retry=True)
        if args.command == 'lookup':
            return {'items': client.activities(args.source)}
        if args.command == 'prepare':
            plan = prepare(load(args.file), client, args.upsert)
            private_write(args.out, plan)
            return {'plan': str(Path(args.out).expanduser()), 'batches': len(plan['batches']), 'records': sum(len(b['records']) for b in plan['batches']), 'digest': plan['digest']}
        plan = load(args.plan)
        if plan.get('plan_version') != 1 or plan.get('digest') != digest(plan['batches']):
            raise ValueError('Plan integrity check failed; create a new plan from reviewed input')
        if plan['base_url'] != client.base:
            raise ValueError('Plan destination differs from current client target')
        if args.command == 'preview':
            results = [client.request('imports/preview', batch, retry=True) for batch in plan['batches']]
            return {'batches': results, 'conflicts': sum(r['conflicts'] for r in results)}
        results = []
        committed_versions = {}
        for i, batch in enumerate(plan['batches']):
            preview = client.request('imports/preview', batch, retry=True)
            if preview['conflicts']:
                raise ValueError(json.dumps({'stopped_at_batch': i + 1, 'completed_batches': len(results), 'preview': preview}, ensure_ascii=False))
            result = client.request('imports', batch, retry=True)
            receipt = client.request('imports/' + result['id'], retry=True)
            if not receipt['committed'] or receipt['id'] != result['id']:
                raise ValueError('Import receipt verification failed')
            for item in receipt['items']:
                committed_versions[(item['source'], item['external_id'])] = item['version']
            results.append(result)
            print(json.dumps({'progress': i + 1, 'total_batches': len(plan['batches']), 'id': result['id'], 'replay': result['replay']}, ensure_ascii=False), file=sys.stderr)
        expected = {(r['source'], r['external_id']): r for b in plan['batches'] for r in b['records']}
        checked = 0
        superseded = []
        for source in sorted({key[0] for key in expected}):
            found = {(a['record']['source'], a['record']['external_id']): a for a in client.activities(source)}
            for key, record in expected.items():
                if key[0] != source:
                    continue
                activity = found.get(key)
                version = committed_versions[key]
                if activity is None or activity['version'] < version:
                    raise ValueError(f'Committed record missing or version regressed for {key}; inspect service state before retrying')
                if activity['version'] > version:
                    superseded.append({'source': key[0], 'external_id': key[1], 'committed_version': version, 'current_version': activity['version']})
                    continue
                stored = activity['record']
                if any(stored.get(k) != record.get(k) for k in ('activity_date', 'user_message_count', 'record_state', 'timezone', 'quality')) or stored.get('source_label', '') != (record.get('source_label') or '').strip() or any(stored.get(k) != record[k].strip() for k in ('title', 'summary')) or stored.get('tags', []) != sorted({tag.strip() for tag in record['tags'] if tag.strip()}):
                    raise ValueError(f'Readback differs for {key}; inspect concurrent updates before retrying')
                checked += 1
        return {'committed': True, 'exact_current': not superseded, 'verified_records': checked, 'superseded_records': superseded, 'batches': [{'id': r['id'], 'inserted': r['inserted'], 'updated': r['updated'], 'unchanged': r['unchanged'], 'replay': r['replay']} for r in results], 'calendar_url': client.calendar_url}
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_connection_args(parser)
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('validate')
    p.add_argument('--file', required=True)
    p = commands.add_parser('prepare')
    p.add_argument('--file', required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--upsert', action='store_true')
    for name in ('preview', 'submit'):
        p = commands.add_parser(name)
        p.add_argument('--plan', required=True)
    commands.add_parser('status')
    p = commands.add_parser('lookup')
    p.add_argument('--source', required=True)
    try:
        args = parser.parse_args()
        result = run(args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.command == 'preview' and result['conflicts']:
            raise SystemExit(2)
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
