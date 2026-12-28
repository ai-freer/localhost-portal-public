#!/usr/bin/env python3
"""Manage a local Portal and save edits through the selected browser profile."""

import argparse
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler, Request
import webbrowser

from portal_favicon import cache_png, find_favicon
from portal_server import is_image_path, read_runtime_file


ROOT = Path(__file__).resolve().parent
LOCAL_HTTP = build_opener(ProxyHandler({}))


def read_portal(origin, name):
    with LOCAL_HTTP.open(f'{origin}/{name}', timeout=5) as response:
        return response.read(), response.headers


def preflight_add(root, space, changes):
    """Reject incomplete preparations before site requests or browser writes.

    The browser performs the authoritative rendering checks on the current files.
    """
    art = changes.get('artwork')
    if space == 'shares' or art is not None:
        drawings = json.loads(read_runtime_file(root, 'artwork.json'))
        drawing = drawings.get(art) if isinstance(drawings, dict) else None
        if not art or not art.strip() or not isinstance(drawing, str) or not drawing.strip():
            raise ValueError('缺少专属 SVG 封面，请准备 artwork.json 并使用 --artwork 指定有效键')
        for kind in ('services', 'shares'):
            entries = json.loads(read_runtime_file(root, kind + '.json'))[kind]
            if any(item.get('artwork') == art for item in entries):
                raise ValueError('封面 artwork 键已被其他卡片使用，请准备独立线稿')
    try:
        mapping = json.loads(read_runtime_file(root, 'card-media.json'))
    except FileNotFoundError:
        mapping = {}
    entries = mapping.get(space, {}) if isinstance(mapping, dict) else None
    entry = entries.get(changes['url'].strip(), {}) if isinstance(entries, dict) else None
    if not isinstance(entry, dict):
        raise ValueError('封面配置错误，请检查 card-media.json')
    brand = entry.get('brand') if space == 'services' else None
    service = entry.get('service')
    if isinstance(brand, dict) and brand.get('iconOnly') is not True:
        files = [brand.get('file')]
        if 'darkFile' in brand:
            files.append(brand['darkFile'])
    elif space == 'services' and (changes.get('nonWeb') or
                                 isinstance(service, dict) and service.get('role') == 'endpoint'):
        return
    elif 'file' in entry:
        files = [entry['file']]
    elif art:
        return
    else:
        raise ValueError('缺少封面。请先按完整 URL 在 card-media.json 配图，或用 --artwork 指定专属线稿。favicon 和 emoji 不算封面')
    for name in files:
        if not isinstance(name, str) or not is_image_path(name) or name.lower().startswith('assets/favicons/'):
            raise ValueError('封面必须是 assets 下的本地图片，不能使用 favicon')
        try:
            read_runtime_file(root, name)
        except (OSError, ValueError) as error:
            raise ValueError('封面文件缺失、为空或路径无效，请检查 card-media.json') from error


def open_portal(url, browser):
    if browser == 'chrome' and sys.platform == 'darwin':
        subprocess.run(['open', '-g', '-a', 'Google Chrome', url], check=True)
    elif not (webbrowser.get(browser) if browser else webbrowser).open(url, new=2):
        raise RuntimeError('无法打开浏览器')


def notify_portal(origin, port, ticket, browser):
    if browser not in (None, 'chrome', 'edge', 'firefox', 'safari'):
        return False
    body = json.dumps({'port': port, 'ticket': ticket, 'browser': browser}).encode()
    request = Request(f'{origin}/cli-notify', data=body, headers={
        'X-Portal-CLI': '1', 'Content-Type': 'application/json',
    })
    try:
        with LOCAL_HTTP.open(request, timeout=1) as response:
            return response.status == 202
    except OSError:
        return False


def browser_request(origin, command, browser, timeout, asset_root=None):
    ticket = secrets.token_urlsafe(24)
    claimed = False
    result = None
    cached = None

    class Bridge(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(2)
            super().setup()

        def log_message(self, *_args):
            pass

        def do_POST(self):
            nonlocal claimed, result, cached
            host = f'127.0.0.1:{self.server.server_port}'
            _, action, supplied = self.path.split('/', 2) if self.path.count('/') == 2 else ('', '', '')
            if (self.headers.get('Host') != host or self.headers.get('Origin') != origin
                    or not supplied.isascii() or not hmac.compare_digest(supplied, ticket)):
                self.send_error(403)
                return

            if action == 'claim' and not claimed and self.headers.get('Content-Length', '0') == '0':
                claimed = True
                # Never hand a write to an already-open tab running pre-cover code.
                if command['action'] in ('add', 'update', 'covers') and self.headers.get('Accept') != 'application/vnd.portal.cover+json':
                    result = {'ok': False, 'error': '旧版标签页不支持封面检查，请刷新 Portal 后重试，未写入'}
                    self.send_error(409)
                    return
                self.reply(command)
                return
            if action == 'favicon' and claimed and result is None and asset_root and command.get('favicon'):
                try:
                    size = int(self.headers.get('Content-Length', '0'))
                    if not 0 < size <= 65536:
                        raise ValueError('invalid icon size')
                    cached = cache_png(asset_root, command['id'], self.rfile.read(size))
                    file = cached.relative_to(asset_root).as_posix()
                except (OSError, ValueError):
                    file = None
                self.reply({'file': file})
                return
            if action == 'finish' and claimed and result is None:
                try:
                    size = int(self.headers.get('Content-Length', '0'))
                    if not 0 < size <= 1048576:
                        raise ValueError('invalid size')
                    payload = json.loads(self.rfile.read(size))
                    if not isinstance(payload, dict) or type(payload.get('ok')) is not bool:
                        raise ValueError('invalid result')
                except (OSError, ValueError):
                    self.send_error(400)
                    return
                result = payload
                self.reply({})
                return

            self.send_error(409)

        def reply(self, value):
            body = json.dumps(value, ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(('127.0.0.1', 0), Bridge) as server:
        server.timeout = min(timeout, 0.2)
        deadline = time.monotonic() + timeout
        if notify_portal(origin, server.server_port, ticket, browser):
            # Network events can reach background tabs, but a suspended tab may not answer.
            reuse_deadline = time.monotonic() + min(1.5, timeout / 3)
            while not claimed and time.monotonic() < reuse_deadline:
                server.handle_request()
        if not claimed:
            open_portal(f'{origin}/#portal-cli={server.server_port}.{ticket}', browser)
        while result is None and time.monotonic() < deadline:
            server.handle_request()
    if result is None:
        if claimed:
            raise RuntimeError('浏览器未回传结果。请先用 list 和 status 核对是否已保存，再重试。')
        raise RuntimeError('浏览器未接收请求。请确认打开了 Portal，以及选择了正确的浏览器。')
    if not result['ok']:
        if cached:
            try:
                cached.unlink(missing_ok=True)
            except OSError:
                pass
        raise RuntimeError(result.get('error') or '浏览器处理失败')
    return result['data']


def setup_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=ROOT, help='实例目录，默认为 CLI 所在目录')
    parser.add_argument('--port', type=int, default=7576, help='Portal 监听端口，默认 7576')
    parser.add_argument('--browser', help='浏览器，默认系统浏览器。macOS 可指定 chrome')
    parser.add_argument('--timeout', type=float, default=30, help='浏览器回传等待秒数，默认 30')
    spaces = parser.add_subparsers(dest='space', required=True)
    for space in ('services', 'shares'):
        commands = spaces.add_parser(space).add_subparsers(dest='action', required=True)
        listing = commands.add_parser('list', help='列出项目文件中的条目')
        listing.add_argument('--query', help='按名称、URL、分类、别名或说明筛选')
        commands.add_parser('show', help='按 ID 或完整 URL 查项目文件').add_argument('target')
        commands.add_parser('covers', help='只读检查当前浏览器收藏的封面，列出缺图或无效素材')
        commands.add_parser('status', help='对照项目文件和当前浏览器，报告差异')
        commands.add_parser('delete', help='按 ID 或完整 URL 删除').add_argument('target')
        if space == 'shares':
            commands.add_parser('delete-category', help='删除空分享分类').add_argument('target', metavar='分类名')
        for action in ('add', 'update'):
            form = commands.add_parser(action, help='新增条目' if action == 'add' else '修改指定字段')
            if action == 'update':
                form.add_argument('target')
            form.add_argument('--name', required=action == 'add')
            form.add_argument('--url', required=action == 'add')
            form.add_argument('--category', required=action == 'add')
            aliases = form.add_mutually_exclusive_group()
            aliases.add_argument('--alias', dest='aliases', action='append', help='可重复，替换整组别名')
            aliases.add_argument('--clear-aliases', dest='aliases', action='store_const', const=[])
            artwork = form.add_mutually_exclusive_group(required=space == 'shares' and action == 'add')
            artwork.add_argument('--artwork', help='artwork.json 中的专属线稿键，新增分享必填，网页服务可用作三级封面')
            if action == 'update':
                artwork.add_argument('--clear-artwork', dest='artwork', action='store_const', const='')
            if space == 'services':
                form.add_argument('--note')
                form.add_argument('--emoji')
                if action == 'add':
                    form.add_argument('--no-favicon', action='store_true', help='跳过站点图标抓取')
                form.add_argument('--tunnel', action=argparse.BooleanOptionalAction, default=None)
                protocol = form.add_mutually_exclusive_group()
                protocol.add_argument('--non-web', dest='nonWeb', action='store_true', default=None)
                protocol.add_argument('--web', dest='nonWeb', action='store_false')
            else:
                form.add_argument('--original-name', dest='originalName')
                form.add_argument('--date')
    return parser


def main():
    parser = setup_parser()
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535 or not 0 < args.timeout <= 600:
        parser.error('端口须为 1024–65535，等待时间须大于 0 且最多 600 秒')
    root = args.directory.resolve()
    filename = f'{args.space}.json'
    try:
        if args.action in ('list', 'show'):
            entries = json.loads((root / filename).read_text(encoding='utf-8'))[args.space]
            if args.action == 'show':
                result = [item for item in entries if args.target in (item.get('id'), item['url'])]
                if len(result) != 1:
                    raise RuntimeError('找不到唯一条目，请使用 list 核对 ID 或完整 URL')
                result = result[0]
            else:
                query = (args.query or '').casefold()
                fields = ('id', 'name', 'url', 'category', 'note', 'originalName', 'date')
                result = [item for item in entries if any(query in str(value).casefold()
                          for value in [*(item.get(k, '') for k in fields), *item.get('aliases', [])])]
        else:
            field_names = ('name', 'url', 'category', 'aliases', 'note', 'emoji', 'tunnel',
                           'nonWeb', 'originalName', 'date', 'artwork')
            changes = {key: getattr(args, key) for key in field_names if getattr(args, key, None) is not None}
            if args.action == 'add':
                preflight_add(root, args.space, changes)
            if args.action == 'update' and not changes:
                raise RuntimeError('请至少指定一个要修改的字段')
            origin = f'http://127.0.0.1:{args.port}'
            instance, _ = read_portal(origin, 'instance.json')
            if instance != (root / 'instance.json').read_bytes():
                raise RuntimeError('指定端口的 Portal 与实例目录不一致')
            # Compare the current framework so an old tab or an older deployment cannot silently ignore the request.
            bootstrap, _ = read_portal(origin, 'bootstrap.js')
            if bootstrap != (ROOT / 'bootstrap.js').read_bytes():
                raise RuntimeError('指定端口的 Portal 未同步到此 CLI 的版本')
            config, headers = read_portal(origin, filename)
            if config != (root / filename).read_bytes():
                raise RuntimeError('指定端口的配置文件与实例目录不一致，或刚被修改，请核对后重试')
            if args.action not in ('status', 'covers'):
                if not json.loads(instance).get('filePersistence') or not headers.get('ETag'):
                    raise RuntimeError('增删改需要启用 filePersistence 并以 --editable 启动 Portal')
            command = {
                'space': args.space, 'action': args.action, 'target': getattr(args, 'target', None),
                'changes': changes, 'id': secrets.token_hex(16),
            }
            if args.space == 'services' and args.action == 'add' and not (args.nonWeb or args.no_favicon):
                command['favicon'] = find_favicon(args.url.strip())
            result = browser_request(origin, command, args.browser, args.timeout, asset_root=root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.action == 'covers' and result['missing']:
            parser.exit(1)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.CalledProcessError, webbrowser.Error) as error:
        parser.exit(1, f'Portal CLI：{error}\n')


if __name__ == '__main__':
    main()
