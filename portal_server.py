#!/usr/bin/env python3
"""Loopback-only static server with an explicit runtime file allowlist."""
import argparse
import http.client
import http.server
import json
import os
import re
from pathlib import Path
from queue import Empty, Full, Queue
import ssl
import stat
import hashlib
import tempfile
import threading
from urllib.parse import parse_qs, unquote, urlsplit, urlparse
import xml.etree.ElementTree as ET

RUNTIME_FILES = ('index.html', 'bootstrap.js', 'config.js', 'services.js', 'shares.js',
                 'visuals.js', 'service-presentation.js', 'card-media.js', 'card-media.css', 'card-media.json', 'instance.json', 'services.json', 'shares.json', 'artwork.json')


CLI_BROWSERS = {'chrome', 'edge', 'firefox', 'safari', 'other'}
CLI_ID = re.compile(r'[A-Za-z0-9_-]{32}')
PROBE_TIMEOUT = 15  # Allow for slow TCP/TLS handshakes on relayed connections.
OPTIONAL_FILES = {'card-media.json'}
IMAGE_TYPES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
               '.webp': 'image/webp', '.avif': 'image/avif'}


def is_image_path(name):
    # Match the client-side raster asset contract, rejecting dot/empty segments.
    return re.fullmatch(r'assets/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.(?:png|jpe?g|webp|avif)', name, re.I) is not None


def read_runtime_file(root, name):
    if name not in RUNTIME_FILES and not is_image_path(name):
        raise ValueError('不允许读取此文件')
    root = root.resolve()
    parts = name.split('/')
    target = root
    for part in parts:
        target = target / part
        if target.is_symlink():
            raise ValueError('运行文件和目录不允许符号链接')
    if not target.resolve().is_relative_to(root):
        raise ValueError('运行文件必须在项目目录内')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    if os.open in os.supports_dir_fd and hasattr(os, 'O_NOFOLLOW'):
        # Open each directory relative to its descriptor: a directory swapped for
        # a symlink between validation and open must not escape the project.
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for part in parts[:-1]:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
                os.close(directory)
                directory = child
            descriptor = os.open(parts[-1], flags, dir_fd=directory)
        finally:
            os.close(directory)
    else:
        descriptor = os.open(target, flags)
    with os.fdopen(descriptor, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError(f'{name} 不是普通文件')
        data = stream.read()
    if not data.strip():
        raise ValueError(f'{name} 为空')
    return data


def runtime_snapshot(root, overrides=None):
    result = {name: read_runtime_file(root, name) for name in RUNTIME_FILES if name not in OPTIONAL_FILES}
    result.update(overrides or {})
    data = {name: json.loads(result[name]) for name in result if name.endswith('.json')}
    site, services, shares, artwork = (data[n] for n in ('instance.json', 'services.json', 'shares.json', 'artwork.json'))
    if not all(isinstance(value, dict) for value in data.values()):
        raise ValueError('配置文件的顶层必须是对象')
    storage = site.get('storage', {})
    if not isinstance(storage, dict) or site.get('schemaVersion') != 1 or not all(isinstance(storage.get(k), str) and storage[k].strip() for k in ('services', 'shares')) or storage['services'] == storage['shares']:
        raise ValueError('实例版本或存储键无效')
    for key in ('serviceCategories', 'shareCategories'):
        if not isinstance(site.get(key), dict):
            raise ValueError('缺少分类主题配置')
    if not isinstance(shares.get('categories'), list) or not all(isinstance(c, str) and c.strip() for c in shares['categories']):
        raise ValueError('分享分类必须是文本数组')
    for name, config in (('services', services), ('shares', shares)):
        if not isinstance(config.get(name), list):
            raise ValueError(f'{name} 必须是数组')
        ids, urls = set(), set()
        for item in config[name]:
            if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k].strip() for k in ('name', 'url', 'category')):
                raise ValueError(f'{name} 条目缺少名称、地址或分类')
            scheme = urlparse(item['url']).scheme.lower()
            if not scheme or scheme in ('javascript', 'data', 'file', 'vbscript') or (not item.get('nonWeb') or name == 'shares') and scheme not in ('http', 'https'):
                raise ValueError(f'{name} 条目地址无效')
            if item.get('id') is not None and (not isinstance(item['id'], str) or item['id'] in ids):
                raise ValueError('条目 ID 无效或重复')
            if item['url'] in urls:
                raise ValueError('条目 URL 重复')
            ids.add(item.get('id')); urls.add(item['url'])
            if 'artwork' in item and (not isinstance(item['artwork'], str) or item['artwork'] not in artwork):
                raise ValueError('配图引用不存在')
    tags = {'path','rect','circle','ellipse','line','polyline','polygon','g'}
    attrs = {'d','x','y','x1','x2','y1','y2','width','height','rx','ry','r','cx','cy','points','class','fill','stroke','stroke-width','stroke-dasharray','stroke-linecap','stroke-linejoin','opacity','transform'}
    for drawing in artwork.values():
        if not isinstance(drawing, str) or '<!' in drawing or '<?' in drawing:
            raise ValueError('配图必须是静态 SVG 片段')
        svg = ET.fromstring('<svg>' + drawing + '</svg>')
        for el in list(svg.iter())[1:]:
            if el.tag not in tags or any(k not in attrs or 'url' in v.lower() for k,v in el.attrib.items()):
                raise ValueError('配图包含不允许的元素或属性')
    return result


def probe_target(root, service_id):
    # Only the instance owner can pin a destination. Editing a bookmark alone
    # must never grant the server permission to connect to a different URL.
    site = json.loads(read_runtime_file(root, 'instance.json'))
    allowed = site.get('serverProbes') if isinstance(site, dict) else None
    if not isinstance(allowed, dict) or site.get('probeServices') is not True:
        return None
    url = allowed.get(service_id)
    if not isinstance(url, str) or '\\' in url or any(ord(c) <= 32 or ord(c) == 127 for c in url):
        return None
    config = json.loads(read_runtime_file(root, 'services.json'))
    matches = [s for s in config['services'] if isinstance(s, dict) and s.get('id') == service_id]
    if len(matches) != 1 or matches[0].get('nonWeb') or matches[0].get('url') != url:
        return None
    target = urlsplit(url)
    if (target.scheme not in ('http', 'https') or not target.hostname
            or target.username is not None or target.port == 0):
        return None
    return target


def probe_status(target):
    # Direct GET, no redirects, proxy settings, cookies or forwarded headers.
    # Some web apps don't support HEAD. Read only the HTTP response headers.
    path = target.path or '/'
    if target.query:
        path += '?' + target.query
    try:
        if target.scheme == 'https':
            conn = http.client.HTTPSConnection(target.hostname, target.port, timeout=PROBE_TIMEOUT,
                                               context=ssl.create_default_context())
        else:
            conn = http.client.HTTPConnection(target.hostname, target.port, timeout=PROBE_TIMEOUT)
        try:
            conn.request('GET', path, headers={'Connection': 'close'})
            with conn.getresponse() as response:
                return response.status
        finally:
            conn.close()
    except (OSError, http.client.HTTPException, ValueError):
        return None


def make_server(root, port, editable=False):
    root = Path(root).resolve()
    write_lock = threading.Lock()
    cli_lock = threading.Lock()
    cli_tabs = {}
    probe_slots = threading.BoundedSemaphore(4)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_request(self, code='-', size='-'):
            if self.path.partition('?')[0] != '/cli-events':
                super().log_request(code, size)

        def do_PUT(self):
            name = urlsplit(self.path).path.lstrip('/')
            host = self.headers.get('Host', '')
            expected_host = f'127.0.0.1:{self.server.server_port}'
            if (not editable or name not in ('services.json', 'shares.json') or host != expected_host
                or self.headers.get('Origin') != 'http://' + expected_host
                or self.headers.get('Content-Type') != 'application/json'
                or self.headers.get('X-Portal-Write') != '1'):
                self.send_error(403); return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 1048576: raise ValueError('invalid size')
                body = self.rfile.read(size)
                with write_lock:
                    old = read_runtime_file(root, name)
                    revision = hashlib.sha256(old).hexdigest()
                    if self.headers.get('If-Match') != revision:
                        self.send_error(409); return
                    runtime_snapshot(root, {name:body})
                    target = root / name
                    mode = stat.S_IMODE(target.stat().st_mode)
                    fd, temporary = tempfile.mkstemp(prefix='.portal-save-', dir=root)
                    try:
                        with os.fdopen(fd, 'wb') as f:
                            f.write(body); f.flush(); os.fsync(f.fileno())
                        os.chmod(temporary, mode); os.replace(temporary, target)
                    finally:
                        if os.path.exists(temporary): os.unlink(temporary)
                self.send_response(204); self.send_header('Content-Length','0'); self.end_headers()
            except (OSError, ValueError, TypeError, json.JSONDecodeError, ET.ParseError):
                self.send_error(400)

        def cli_host(self):
            return self.headers.get('Host') == f'127.0.0.1:{self.server.server_port}'

        def service_probe(self):
            host = self.headers.get('Host')
            port = self.server.server_port
            if (host not in (f'127.0.0.1:{port}', f'localhost:{port}')
                    or self.headers.get('Origin') != 'http://' + host
                    or self.headers.get('Sec-Fetch-Site', 'same-origin') != 'same-origin'
                    or self.headers.get('X-Portal-Probe') != '1'
                    or self.headers.get('Content-Type') != 'application/json'):
                self.send_error(403)
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 1024:
                    raise ValueError('invalid size')
                payload = json.loads(self.rfile.read(size))
                if (not isinstance(payload, dict) or set(payload) != {'id'}
                        or not isinstance(payload['id'], str) or not payload['id'].strip()):
                    raise ValueError('invalid service ID')
                target = probe_target(root, payload['id'])
            except (OSError, ValueError, KeyError, TypeError):
                self.send_error(400)
                return
            if target is None:
                self.send_error(403)
                return
            if not probe_slots.acquire(timeout=1):
                self.send_error(503)
                return
            try:
                body = json.dumps({'status': probe_status(target)}).encode()
            finally:
                probe_slots.release()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path == '/service-probe':
                return self.service_probe()
            if self.path != '/cli-notify':
                self.send_error(404)
                return
            if (not self.cli_host() or self.headers.get('Origin') is not None
                    or self.headers.get('X-Portal-CLI') != '1'
                    or self.headers.get('Content-Type') != 'application/json'):
                self.send_error(403)
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 256:
                    raise ValueError('invalid size')
                request = json.loads(self.rfile.read(size))
                port, ticket, browser = request['port'], request['ticket'], request['browser']
                if (type(port) is not int or not 1024 <= port <= 65535 or not CLI_ID.fullmatch(ticket)
                        or (browser is not None and browser not in CLI_BROWSERS)):
                    raise ValueError('invalid notification')
            except (OSError, KeyError, TypeError, ValueError):
                self.send_error(400)
                return
            message = json.dumps({'port': port, 'ticket': ticket})
            delivered = False
            with cli_lock:
                eligible = {inbox:profile for inbox,(profile,family) in cli_tabs.items()
                            if browser is None or browser == family}
                # Tabs of one profile share its identifier. Never guess between profiles.
                if len(set(eligible.values())) == 1:
                    for inbox in eligible:
                        try:
                            inbox.put_nowait(message)
                            delivered = True
                        except Full:
                            pass
            self.send_response(202 if delivered else 204)
            self.send_header('Content-Length', '0')
            self.end_headers()

        def stream_cli(self, query):
            if (not self.cli_host() or self.headers.get('Sec-Fetch-Site') != 'same-origin'
                    or self.headers.get('Accept') != 'text/event-stream'):
                self.send_error(403)
                return
            params = parse_qs(query)
            profile = params.get('profile', [''])[0]
            browser = params.get('browser', [''])[0]
            if not CLI_ID.fullmatch(profile) or browser not in CLI_BROWSERS:
                self.send_error(400)
                return
            inbox = Queue(maxsize=4)
            try:
                with cli_lock:
                    cli_tabs[inbox] = (profile, browser)
                self.connection.settimeout(3)
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                self.wfile.write(b': connected\n\n')
                while True:
                    try:
                        message = inbox.get(timeout=5)
                        self.wfile.write(f'data: {message}\n\n'.encode())
                    except Empty:
                        self.wfile.write(b': heartbeat\n\n')
            except OSError:
                pass
            finally:
                with cli_lock:
                    cli_tabs.pop(inbox, None)

        def do_GET(self):
            path = urlsplit(self.path)
            if path.path == '/cli-events':
                self.stream_cli(path.query)
            else:
                self.respond(False)

        def do_HEAD(self):
            self.respond(True)

        def respond(self, head):
            try:
                path = unquote(urlsplit(self.path).path, errors='strict')
                name = 'index.html' if path == '/' else path[1:] if path.startswith('/') else ''
                if name not in RUNTIME_FILES and not is_image_path(name):
                    self.send_error(404); return
                body = read_runtime_file(root, name)
            except (OSError, ValueError, UnicodeError):
                self.send_error(404); return
            mime = 'text/html' if name.endswith('.html') else 'text/javascript' if name.endswith('.js') else 'text/css' if name.endswith('.css') else 'application/json'
            self.send_response(200)
            self.send_header('Content-Type', IMAGE_TYPES.get(Path(name).suffix.lower(), mime + '; charset=utf-8'))
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            if editable and name in ('services.json', 'shares.json'):
                self.send_header('ETag', hashlib.sha256(body).hexdigest())
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            if not head:
                self.wfile.write(body)
    return http.server.ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description='只提供导航运行文件，不提供 Git、文档、脚本、目录列表或其他文件')
    parser.add_argument('--port', type=int, default=7576)
    parser.add_argument('--bind', choices=['127.0.0.1'], default='127.0.0.1')
    parser.add_argument('--directory', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--editable', action='store_true', help='允许页面在本机写入服务与分享配置')
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('端口范围为 1024–65535')
    try:
        runtime_snapshot(args.directory.resolve())
        with make_server(args.directory, args.port, args.editable) as server:
            print(f'导航已启动：http://127.0.0.1:{args.port}', flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, ET.ParseError) as error:
        parser.exit(1, f'启动失败：{error}\n')


if __name__ == '__main__':
    main()
