import sys
sys.dont_write_bytecode = True
from contextlib import closing
import http.client
import http.server
import base64
import io
import plistlib
import json
import hashlib
from pathlib import Path
import shutil
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch
import portal_server as app
import autostart


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='portal test ')
        self.root = Path(self.temp.name)
        for name in app.RUNTIME_FILES:
            shutil.copy2(Path(__file__).parent / name, self.root / name)
        (self.root / '.git').mkdir()
        (self.root / '.git' / 'HEAD').write_text('private metadata')
        (self.root / 'README.md').write_text('not a web asset')
        (self.root / '.env').write_text('not a web asset')
        self.server = app.make_server(self.root, 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        self.temp.cleanup()

    def request(self, path, method='GET'):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port)
        conn.request(method, path)
        res = conn.getresponse(); data = res.read(); status = res.status
        conn.close(); return status, data

    def test_all_runtime_files_and_query(self):
        for name in app.RUNTIME_FILES:
            self.assertEqual(self.request('/'+name), (200, (self.root/name).read_bytes()))
        self.assertEqual(self.request('/?space=shares')[0], 200)
        self.assertEqual(self.request('/index.html','HEAD'), (200,b''))

    def configure_probe(self, url, **settings):
        path = self.root / 'instance.json'
        site = json.loads(path.read_text())
        site.update(probeServices=True, serverProbes={'demo': url})
        site.update(settings)
        path.write_text(json.dumps(site))
        service = {'id': 'demo', 'name': 'Demo', 'category': 'Tools', 'url': url}
        (self.root / 'services.json').write_text(json.dumps({'services': [service]}))
        return service

    def post_probe(self, body=b'{"id":"demo"}', host='127.0.0.1', **overrides):
        port = self.server.server_port
        headers = {'Host': f'{host}:{port}', 'Origin': f'http://{host}:{port}',
                   'Content-Type': 'application/json', 'X-Portal-Probe': '1'}
        headers.update(overrides)
        with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=3)) as conn:
            conn.request('POST', '/service-probe', body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            if response.status != 200:
                return response.status, None
            self.assertEqual(response.getheader('Cache-Control'), 'no-store')
            for name in ('Set-Cookie', 'Location', 'X-Upstream'):
                self.assertIsNone(response.getheader(name))
            return response.status, json.loads(data)

    def test_probe_returns_first_status_only_without_forwarding_credentials(self):
        requests = []

        class Site(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                requests.append((self.path, self.headers.get('Cookie'), self.headers.get('Authorization')))
                self.send_response(self.server.code)
                self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
                self.send_header('X-Upstream', 'not for the portal')
                self.send_header('Set-Cookie', 'demo=one')
                if self.server.code == 302:
                    self.send_header('Location', '/not-allowed')
                self.end_headers()
                self.wfile.write(b'not for the portal')

        with http.server.HTTPServer(('127.0.0.1', 0), Site) as upstream:
            thread = threading.Thread(target=upstream.serve_forever, daemon=True)
            thread.start()
            try:
                self.configure_probe(f'http://127.0.0.1:{upstream.server_port}/view?q=a%20b#home')
                for host, code in [('127.0.0.1', 200), ('localhost', 401), ('127.0.0.1', 302)]:
                    upstream.code = code
                    result = self.post_probe(host=host, Cookie='demo=two', Authorization='Demo')
                    self.assertEqual(result, (200, {'status': code}))
                self.assertEqual(requests, [('/view?q=a%20b', None, None)] * 3)
            finally:
                upstream.shutdown()
                thread.join()

    def test_probe_rejects_foreign_origins_and_caller_selected_urls(self):
        self.configure_probe('https://example.com/view')
        with patch.object(app, 'probe_status') as connect:
            for headers in [{'host': 'example.com'}, {'Origin': 'https://example.com'}, {'Origin': ''},
                            {'Sec-Fetch-Site': 'cross-site'}, {'X-Portal-Probe': ''}, {'Content-Type': 'text/plain'}]:
                with self.subTest(headers=headers):
                    self.assertEqual(self.post_probe(**headers)[0], 403)
            for body in [b'{}', b'[]', b'{', b'{"id":" "}', b'{"id":1}', b'{"url":"https://example.com"}',
                         b'{"id":"demo","url":"https://example.com/view"}', b'x' * 1025]:
                with self.subTest(body=body[:40]):
                    self.assertEqual(self.post_probe(body)[0], 400)
            self.assertEqual(self.request('/service-probe?id=demo')[0], 404)
            connect.assert_not_called()

    def test_probe_requires_enabled_exact_pin_and_unique_web_service(self):
        url = 'https://example.com/view#home'
        with patch.object(app, 'probe_status') as connect:
            for settings in [{'probeServices': False}, {'serverProbes': {}}, {'serverProbes': {'other': url}},
                             {'serverProbes': {'demo': url.split('#')[0]}}]:
                self.configure_probe(url, **settings)
                self.assertEqual(self.post_probe()[0], 403)
            for invalid in ['https://user@example.com/', 'ftp://example.com/', 'http://example.com:0/']:
                self.configure_probe(invalid)
                self.assertEqual(self.post_probe()[0], 403)
            item = self.configure_probe(url)
            (self.root / 'shares.json').write_text(json.dumps({'shares': [item], 'categories': ['Tools']}))
            for items in [[], [dict(item, id='other')], [dict(item, nonWeb=True)], [item, item],
                          [dict(item, url=url + '-edited')]]:
                (self.root / 'services.json').write_text(json.dumps({'services': items}))
                self.assertEqual(self.post_probe()[0], 403)
            connect.assert_not_called()

    def test_probe_fails_closed_on_timeout_or_tls_verification_failure(self):
        self.configure_probe('https://example.com/view')
        for failure in (TimeoutError(), ssl.SSLCertVerificationError()):
            with patch.object(http.client, 'HTTPSConnection') as client:
                client.return_value.request.side_effect = failure
                self.assertEqual(self.post_probe(), (200, {'status': None}))
                opts = client.call_args.kwargs
                self.assertGreaterEqual(opts['timeout'], 10)
                self.assertLess(opts['timeout'], 18)
                self.assertTrue(opts['context'].check_hostname)
                self.assertEqual(opts['context'].verify_mode, ssl.CERT_REQUIRED)
                client.return_value.close.assert_called_once()

    def test_editable_writes_require_origin_and_revision(self):
        server = app.make_server(self.root, 0, editable=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        port=server.server_port
        def put(name, data, origin, revision):
            conn=http.client.HTTPConnection('127.0.0.1',port)
            conn.request('PUT','/'+name,body=data,headers={'Host':f'127.0.0.1:{port}','Origin':origin,'Content-Type':'application/json','X-Portal-Write':'1','If-Match':revision})
            response=conn.getresponse();response.read();status=response.status;conn.close();return status
        try:
            origin=f'http://127.0.0.1:{port}'
            for name in ('services.json','shares.json'):
                original=(self.root/name).read_bytes(); revision=hashlib.sha256(original).hexdigest()
                obj=json.loads(original); obj['testExtension']='preserved'; body=json.dumps(obj).encode()
                self.assertEqual(put(name,body,'https://example.com',revision),403)
                self.assertEqual(put(name,body,origin,'stale'),409)
                self.assertEqual((self.root/name).read_bytes(),original)
                self.assertEqual(put(name,b'{bad',origin,revision),400)
                self.assertEqual(put(name,body,origin,revision),204)
                self.assertEqual(json.loads((self.root/name).read_bytes())['testExtension'],'preserved')
                self.assertEqual(put(name,body,origin,revision),409)
        finally:
            server.shutdown();server.server_close();thread.join()

    def test_cli_notifications_select_one_profile_and_require_loopback_context(self):
        port = self.server.server_port
        payload = json.dumps({'port': 18080, 'ticket': 'a' * 32, 'browser': 'chrome'})
        post_headers = {'X-Portal-CLI': '1', 'Content-Type': 'application/json'}

        def notify(headers=post_headers):
            with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=2)) as conn:
                conn.request('POST', '/cli-notify', payload, headers=headers)
                response = conn.getresponse()
                response.read()
                return response.status

        def connect(profile, browser='chrome', site='same-origin'):
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
            self.addCleanup(conn.close)
            conn.request('GET', f'/cli-events?profile={profile}&browser={browser}',
                         headers={'Sec-Fetch-Site': site, 'Accept': 'text/event-stream'})
            response = conn.getresponse()
            if response.status == 200:
                self.assertEqual(response.readline(), b': connected\n')
                self.assertEqual(response.readline(), b'\n')
            return response

        self.assertEqual(notify(), 204)
        self.assertEqual(notify({**post_headers, 'Origin': 'https://example.com'}), 403)
        self.assertEqual(connect('c' * 32, site='same-site').status, 403)
        chrome = connect('d' * 32)
        firefox = connect('e' * 32, 'firefox')
        self.assertEqual(firefox.status, 200)
        self.assertEqual(notify(), 202)
        message = json.loads(chrome.readline().removeprefix(b'data: '))
        self.assertEqual(message, {'port': 18080, 'ticket': 'a' * 32})
        self.assertEqual(connect('f' * 32).status, 200)
        self.assertEqual(notify(), 204)

    def test_denies_git_traversal_metadata_and_directory_listing(self):
        for path in ('/.git/HEAD','/.git/config','/.git/logs/HEAD','/%2egit/HEAD','/%2Egit/HEAD',
                     '/%252egit/HEAD','/../.git/HEAD','/%2e%2e/.git/HEAD','/x/../index.html',
                     '/README.md','/.env','/autostart.py','/portal_server.py','/portal_cli.py','/skills/','//.git/HEAD',
                     '/index.html/','/%00index.html'):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0],404)
                self.assertEqual(self.request(path,'HEAD')[0],404)

    def test_symlink_in_allowlist_rejected(self):
        (self.root/'config.js').unlink()
        (self.root/'config.js').symlink_to(self.root/'.git'/'HEAD')
        self.assertEqual(self.request('/config.js')[0],404)
        with self.assertRaises((ValueError,OSError)): app.runtime_snapshot(self.root)

    def test_missing_script_rejected_before_launchctl(self):
        (self.root/'bootstrap.js').unlink()
        with patch.object(autostart,'launchctl') as command:
            with self.assertRaises(OSError): autostart.install(self.root,18080,False)
            command.assert_not_called()

    def test_broken_json_and_missing_artwork_rejected(self):
        (self.root/'services.json').write_text('{broken')
        with self.assertRaises(ValueError): app.runtime_snapshot(self.root)
        shutil.copy2(Path(__file__).parent/'services.json', self.root/'services.json')
        (self.root/'artwork.json').write_text('{}')
        with self.assertRaises(ValueError): app.runtime_snapshot(self.root)

    def test_raster_assets_get_head_mime_and_query(self):
        image = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
        for suffix, mime in app.IMAGE_TYPES.items():
            name = 'assets/card-media/nested/report' + suffix.upper()
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(image)
            for method in ('GET', 'HEAD'):
                conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port)
                conn.request(method, '/' + name + '?retry=1')
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader('Content-Type'), mime)
                self.assertEqual(response.getheader('X-Content-Type-Options'), 'nosniff')
                self.assertEqual(int(response.getheader('Content-Length')), len(image))
                self.assertEqual(response.read(), image if method == 'GET' else b'')
                conn.close()

    def test_assets_cannot_expose_other_files_or_traverse(self):
        folder = self.root / 'assets/card-media'
        folder.mkdir(parents=True)
        for name in ('secret.txt', 'payload.svg', 'page.html', 'code.js', '.hidden.png'):
            (folder/name).write_text('must remain inaccessible')
        paths = ['assets/card-media/'+n for n in ('secret.txt','payload.svg','page.html','code.js','.hidden.png')]
        paths += ['assets/', 'assets/card-media/', 'assets/card-media/missing.png',
                  'assets/card-media/../../.git/HEAD', 'assets/%2e%2e/.git/HEAD',
                  'assets/%252e%252e/.git/HEAD', 'assets/card-media/../secret.png',
                  'assets/card-media/%2e%2e/secret.png', 'assets//secret.png',
                  'assets/card-media%5c..%5csecret.png', 'assets/card-media/a.png%00',
                  'assets/.git/HEAD.png']
        for path in paths:
            for method in ('GET','HEAD'):
                with self.subTest(path=path, method=method):
                    self.assertEqual(self.request('/'+path, method)[0],404)

    def test_asset_file_and_parent_symlinks_rejected(self):
        folder = self.root / 'assets/card-media'
        folder.mkdir(parents=True)
        (folder/'secret.png').symlink_to(self.root/'.git/HEAD')
        (self.root/'.git/hidden.png').write_text('private')
        (folder/'linked').symlink_to(self.root/'.git', target_is_directory=True)
        for path in ('/assets/card-media/secret.png', '/assets/card-media/linked/hidden.png'):
            self.assertEqual(self.request(path)[0],404)
        shutil.rmtree(self.root/'assets')
        (self.root/'assets').symlink_to(self.root/'.git', target_is_directory=True)
        self.assertEqual(self.request('/assets/hidden.png')[0],404)

    def test_optional_media_does_not_block_startup_or_http_verification(self):
        optional = self.root/'card-media.json'
        for content in (None, '', '{broken', 'null', '[]'):
            with self.subTest(content=content):
                if content is None:
                    optional.unlink()
                else:
                    optional.write_text(content)
                snapshot = app.runtime_snapshot(self.root)
                self.assertNotIn('card-media.json', snapshot)
                self.assertEqual(self.request('/')[0],200)
                opener = autostart.urllib.request.build_opener(autostart.urllib.request.ProxyHandler({}))
                autostart.verify_http(opener,self.root,self.server.server_port,snapshot)
                # Exercise the actual installation preflight without installing a task.
                with patch.object(autostart.sys, 'stdout') as output:
                    output.buffer = io.BytesIO()
                    autostart.install(self.root,18080,True)
                    self.assertIn('ProgramArguments',plistlib.loads(output.buffer.getvalue()))

    def test_optional_symlink_rejected_without_blocking_navigation(self):
        optional = self.root/'card-media.json'
        optional.unlink()
        optional.symlink_to(self.root/'.git/HEAD')
        app.runtime_snapshot(self.root)
        self.assertEqual(self.request('/card-media.json')[0],404)
        self.assertEqual(self.request('/')[0],200)

    def test_http_integrity_and_blocked_paths(self):
        opener=autostart.urllib.request.build_opener(autostart.urllib.request.ProxyHandler({}))
        expected=app.runtime_snapshot(self.root)
        autostart.verify_http(opener,self.root,self.server.server_port,expected)
        (self.root/'config.js').write_text('// changed after preflight')
        with self.assertRaises(RuntimeError): autostart.verify_http(opener,self.root,self.server.server_port,expected)


if __name__=='__main__': unittest.main()
