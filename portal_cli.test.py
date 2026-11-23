"""Regression checks for the one-shot loopback handoff used by the CLI."""

from concurrent.futures import ThreadPoolExecutor
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request

import portal_cli


class BridgeTest(unittest.TestCase):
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


if __name__ == '__main__':
    unittest.main()
