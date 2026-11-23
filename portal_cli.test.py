"""Regression checks for the one-shot loopback handoff used by the CLI."""

import base64
from concurrent.futures import ThreadPoolExecutor
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request

import portal_cli
import portal_favicon


class BridgeTest(unittest.TestCase):
    def setUp(self):
        notification = patch.object(portal_cli, 'notify_portal', return_value=False)
        notification.start()
        self.addCleanup(notification.stop)

    origin = 'http://127.0.0.1:7576'

    def test_only_expected_origin_can_claim_once_and_return_result(self):
        command = {'space': 'shares', 'action': 'status'}
        expected = {'inSync': True}

        def visit(url):
            page = urlsplit(url)
            self.assertEqual(f'{page.scheme}://{page.netloc}', self.origin)
            port, ticket = page.fragment.removeprefix('portal-cli=').split('.')

            def post(action, token=ticket, origin=self.origin, body=b''):
                endpoint = f'http://127.0.0.1:{port}/{action}/{token}'
                return portal_cli.LOCAL_HTTP.open(Request(endpoint, data=body, headers={
                    'Origin': origin, 'Content-Type': 'text/plain',
                }), timeout=2)

            for kwargs in [{'origin': 'https://example.com'}, {'token': 'invalid'}]:
                with self.assertRaises(HTTPError) as error:
                    post('claim', **kwargs)
                self.assertEqual(error.exception.code, 403)
            with post('claim') as response:
                self.assertEqual(response.headers['Access-Control-Allow-Origin'], self.origin)
                self.assertEqual(json.load(response), command)
            with self.assertRaises(HTTPError) as error:
                post('claim')
            self.assertEqual(error.exception.code, 409)
            with post('finish', body=json.dumps({'ok': True, 'data': expected}).encode()):
                pass

        with ThreadPoolExecutor(max_workers=1) as worker:
            with patch.object(portal_cli, 'open_portal', side_effect=lambda url, _: worker.submit(visit, url)):
                self.assertEqual(portal_cli.browser_request(self.origin, command, None, 5), expected)

    def test_timeout_before_claim_reports_that_nothing_was_received(self):
        with patch.object(portal_cli, 'open_portal'):
            with self.assertRaisesRegex(RuntimeError, '浏览器未接收请求'):
                portal_cli.browser_request(self.origin, {'action': 'status'}, None, 0.05)


class FaviconTest(unittest.TestCase):
    png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')

    def test_site_declared_icon_and_missing_icon(self):
        png = self.png
        requests = []

        class Site(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                requests.append(self.path)
                if self.path == '/has-icon':
                    body = b'<link rel="shortcut icon" href="/icon.png">'
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html')
                elif self.path == '/icon.png':
                    body = png
                    self.send_response(200)
                    self.send_header('Content-Type', 'image/png')
                elif self.path == '/no-icon':
                    body = b'<link rel="icon" href="https://example.com/private.png">'
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html')
                else:
                    self.send_error(404)
                    return
                self.end_headers()
                self.wfile.write(body)

        with ThreadingHTTPServer(('127.0.0.1', 0), Site) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            origin = f'http://127.0.0.1:{server.server_port}'
            try:
                expected = 'data:image/png;base64,' + base64.b64encode(png).decode()
                self.assertEqual(portal_favicon.find_favicon(origin+'/has-icon'), expected)
                self.assertIsNone(portal_favicon.find_favicon(origin+'/no-icon'))
                self.assertEqual(requests, ['/has-icon', '/icon.png', '/no-icon', '/favicon.ico'])
            finally:
                server.shutdown()
                thread.join()

    def test_cache_is_local_png_and_rejects_unrecognized_data(self):
        with TemporaryDirectory() as directory:
            path = portal_favicon.cache_png(Path(directory), 'a' * 32, base64.b64encode(self.png))
            self.assertEqual(path.relative_to(directory).as_posix(), 'assets/favicons/' + 'a' * 32 + '.png')
            self.assertEqual(path.read_bytes(), self.png)
            with self.assertRaises(ValueError):
                portal_favicon.cache_png(Path(directory), 'b' * 32, base64.b64encode(b'<svg/>'))



if __name__ == '__main__':
    unittest.main()
