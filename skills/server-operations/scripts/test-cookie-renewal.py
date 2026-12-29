#!/usr/bin/env python3
"""使用隔离的 Nginx 与合成凭据检查共享鉴权 Cookie 转发行为。"""
import argparse
import http.server
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--locations', required=True, type=Path)
parser.add_argument('--auth', required=True, type=Path)
parser.add_argument('--nginx', default='nginx')
parser.add_argument('--apps', nargs='+', help='仅测试指定应用（默认测试全部 11 个业务应用）')
args = parser.parse_args()
cookie = '__Host-portal_device=synthetic; Path=/; Max-Age=34560000; HttpOnly; Secure; SameSite=Strict'


class Upstream(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/auth/check':
            authorized = self.headers.get('Cookie') == '__Host-portal_device=synthetic'
            self.send_response(204 if authorized else 401)
            if authorized:
                self.send_header('Set-Cookie', cookie)
        else:
            self.send_response(401 if self.path == '/auth/required' else 200)
        self.end_headers()

    def log_message(self, *unused):
        pass


upstream = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Upstream)
thread = threading.Thread(target=upstream.serve_forever, daemon=True)
thread.start()
process = None
try:
    with tempfile.TemporaryDirectory(prefix='portal-cookie-check-') as directory:
        temporary = Path(directory)
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            port = reservation.getsockname()[1]
        all_apps = [
            ('ledger', 18080), ('feetable', 18081), ('fabric', 18082),
            ('recipebox', 18083), ('yuyan', 18084), ('aicalendar', 18086),
            ('aura', 18087), ('curio', 18088), ('lilt', 18089),
            ('folio', 18090), ('kino', 18091),
        ]
        if args.apps:
            known = {name for name, _ in all_apps}
            unknown = [name for name in args.apps if name not in known]
            if unknown:
                parser.error(f'Unknown application(s) in --apps: {", ".join(unknown)}')
            apps = [(name, p) for name, p in all_apps if name in args.apps]
        else:
            apps = all_apps
        locations = []
        for app, app_port in apps:
            locations.append((args.locations / (app + '.conf')).read_text(encoding='utf-8').replace(
                '127.0.0.1:' + str(app_port), '127.0.0.1:' + str(upstream.server_port)))
        auth = args.auth.read_text(encoding='utf-8').replace('127.0.0.1:18085', '127.0.0.1:' + str(upstream.server_port))
        upstreams = (
            f'upstream portal_auth_upstream {{ server 127.0.0.1:{upstream.server_port}; keepalive 8; }}\n'
            f'upstream folio_upstream {{ server 127.0.0.1:{upstream.server_port}; keepalive 8; }}\n'
            f'upstream lilt_upstream {{ server 127.0.0.1:{upstream.server_port}; keepalive 8; }}\n'
        )
        config = temporary / 'nginx.conf'
        config.write_text('daemon off; master_process off;\n'
                          f'pid {temporary}/pid; error_log {temporary}/error.log;\n'
                          'events {}\nhttp { access_log off;\n' + upstreams + 'server {\n'
                          f'listen 127.0.0.1:{port};\n' + auth + '\n' + '\n'.join(locations) + '\n}}')
        command = [args.nginx, '-p', str(temporary) + '/', '-c', str(config)]
        subprocess.run(command + ['-t'], check=True, capture_output=True)
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=.2):
                    break
            except OSError:
                time.sleep(.05)
        checks = 0
        for app, _ in apps:
            for credential in ['synthetic', '', 'invalid']:
                headers = {'Cookie': '__Host-portal_device=' + credential} if credential else {}
                request = urllib.request.Request(f'http://127.0.0.1:{port}/{app}/healthz', headers=headers)
                try:
                    response = urllib.request.urlopen(request, timeout=3)
                except urllib.error.HTTPError as error:
                    response = error
                with response:
                    assert response.status == (200 if credential == 'synthetic' else 401), app
                    assert response.headers.get_all('Set-Cookie', []) == ([cookie] if credential == 'synthetic' else []), app
                checks += 1
        print(f'PASS {checks} checks: all {len(apps)} apps renew only valid credentials, once, preserving cookie attributes.')
finally:
    if process is not None and process.poll() is None:
        process.terminate()
        process.wait(timeout=5)
    upstream.shutdown()
    thread.join(timeout=5)
    upstream.server_close()
