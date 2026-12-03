"""Exercise the remote CLI against a local HTTP server; never a real HA/miner."""
import importlib.util
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import unittest

spec = importlib.util.spec_from_file_location('ha_mining', Path(__file__).resolve().parents[1] / 'tools/ha_mining.py')
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


class TestRemoteControl(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.code = 200
        test = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                test.calls.append((self.path, payload, self.headers['Authorization']))
                self.send_response(test.code)
                if test.code == 302:
                    self.send_header('Location', test.url + '/redirect-target')
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(b'[]')

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_stop_start_hold_schedule_then_auto_restores_it(self):
        for action, button in [('stop', 'button.suspend'), ('start', 'button.resume')]:
            cli.control(action, self.url, 'input_boolean.tariff', button, token='test-token')
            self.assertEqual(self.calls[-2][:2], ('/api/services/input_boolean/turn_off', {'entity_id': 'input_boolean.tariff'}))
            self.assertEqual(self.calls[-1][:2], ('/api/services/button/press', {'entity_id': button}))
            self.assertEqual(self.calls[-1][2], 'Bearer test-token')
        cli.control('auto', self.url, 'input_boolean.tariff', token='test-token')
        self.assertEqual(self.calls[-1][:2], ('/api/services/input_boolean/turn_on', {'entity_id': 'input_boolean.tariff'}))
        self.assertEqual(len(self.calls), 5)

    def test_http_failure_does_not_retry_or_send_button(self):
        self.code = 500
        with self.assertRaises(RuntimeError) as error:
            cli.control('stop', self.url, 'input_boolean.tariff', 'button.suspend', token='test-token')
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn('test-token', str(error.exception))

    def test_redirect_is_not_followed(self):
        self.code = 302
        with self.assertRaises(RuntimeError):
            cli.control('auto', self.url, 'input_boolean.tariff', token='test-token')
        self.assertEqual(len(self.calls), 1)

    def test_native_schedule_switch_manual_and_auto(self):
        cli.control('stop', self.url, button='button.suspend', token='test-token',
                    schedule_switch='switch.automatic_schedule')
        self.assertEqual(self.calls[0][:2], ('/api/services/switch/turn_off', {'entity_id':'switch.automatic_schedule'}))
        self.assertEqual(self.calls[1][0], '/api/services/button/press')
        cli.control('auto', self.url, token='test-token', schedule_switch='switch.automatic_schedule')
        self.assertEqual(self.calls[-1][:2], ('/api/services/switch/turn_on', {'entity_id':'switch.automatic_schedule'}))

    def test_invalid_or_missing_credentials_are_rejected_before_io(self):
        for url, helper, button, token in [(self.url, 'input_boolean.tariff', None, 'test-token'),
                                         (self.url, 'switch.breaker', 'button.suspend', 'test-token'),
                                         (self.url, 'input_boolean.tariff', 'button.suspend', None),
                                         ('http://user:pass@localhost', 'input_boolean.tariff', 'button.suspend', 'test-token')]:
            with self.assertRaises(ValueError):
                cli.control('stop', url, helper, button, token=token)
        self.assertEqual(self.calls, [])
