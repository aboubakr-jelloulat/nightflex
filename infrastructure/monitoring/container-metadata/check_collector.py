"""Offline collector regressions; all API responses and sockets are synthetic."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
import socketserver
import tempfile
import threading
import unittest
from unittest.mock import patch

import collector


FIRST = 'a' * 64
SECOND = 'b' * 64
FIXTURE = [
    {'Id': FIRST, 'Names': ['/fixture-app'],
     'Labels': {'com.docker.compose.project': 'fixture',
                'com.docker.compose.service': 'app', 'private': 'DO_NOT_EXPORT'},
     'Command': 'DO_NOT_EXPORT', 'Env': ['DO_NOT_EXPORT'],
     'Mounts': [{'Source': 'DO_NOT_EXPORT'}]},
    {'Id': SECOND, 'Names': ['/fixture-db'], 'Labels': {}},
]


@contextmanager
def fake_daemon(body, status=200, declared_size=None):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            requests.append((self.command, self.path))
            try:
                self.send_response(status)
                self.send_header('Content-Length', str(len(body) if declared_size is None else declared_size))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    with tempfile.TemporaryDirectory(prefix='nightflex-metadata-fixture-') as directory:
        path = str(Path(directory) / 'docker.sock')
        with socketserver.UnixStreamServer(path, Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                yield path, requests
            finally:
                server.shutdown()
                thread.join(timeout=2)


class CollectorChecks(unittest.TestCase):
    def test_fixed_api_and_projection(self):
        with fake_daemon(json.dumps(FIXTURE).encode()) as (socket_path, requests):
            records = collector.project(collector.fetch_containers(socket_path))
        self.assertEqual(requests, [('GET', '/containers/json')])
        self.assertEqual(records[FIRST], ('fixture-app', 'fixture', 'app'))
        self.assertEqual(records[SECOND], ('fixture-db', '', ''))
        text = collector.render(records, True, 42)
        self.assertNotIn('DO_NOT_EXPORT', text)
        self.assertNotIn('Command', text)
        self.assertNotIn('Env', text)
        self.assertNotIn('Mounts', text)
        self.assertIn('docker_container_metadata_collection_success 1\n', text)

    def test_metadata_cannot_inject_textfile_labels(self):
        records = collector.project([
            {'Id': FIRST, 'Names': ['/safe'],
             'Labels': {'com.docker.compose.project': 'bad"\nmetric 1',
                        'com.docker.compose.service': ['invalid']}},
            {'Id': SECOND, 'Names': ['/bad"\nmetric 1']},
            {'Id': 'invalid', 'Names': ['/safe']},
            {'Id': 'c' * 64, 'Names': []},
            None,
        ])
        self.assertEqual(records, {FIRST: ('safe', '', '')})

    def test_non_success_status_is_rejected(self):
        with fake_daemon(b'DO_NOT_EXPORT', status=403) as (socket_path, _):
            with self.assertRaises(ValueError):
                collector.fetch_containers(socket_path)

    def test_declared_and_actual_response_limits(self):
        with patch.object(collector, 'MAX_BYTES', 64):
            for declared_size in (65, None):
                with self.subTest(declared_size=declared_size):
                    # None still declares the actual size, so also exercise a
                    # lying short header through the mocked HTTP response below.
                    with fake_daemon(b'x' * 65, declared_size=declared_size) as (socket_path, _):
                        with self.assertRaises(ValueError):
                            collector.fetch_containers(socket_path)
            with patch.object(collector.DockerConnection, 'getresponse') as response:
                response.return_value.status = 200
                response.return_value.getheader.return_value = None
                response.return_value.read.return_value = b'x' * 65
                with fake_daemon(b'[]') as (socket_path, _):
                    with self.assertRaises(ValueError):
                        collector.fetch_containers(socket_path)
                response.return_value.read.assert_called_once_with(65)

    def test_invalid_json_shapes_and_container_limit(self):
        for body in (b'{', b'{}', b'null', json.dumps(FIXTURE).encode()):
            with self.subTest(body=body[:8]), patch.object(collector, 'MAX_CONTAINERS', 1):
                with fake_daemon(body) as (socket_path, _):
                    with self.assertRaises(ValueError):
                        collector.fetch_containers(socket_path)

    def test_atomic_publication_and_safe_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'metadata.prom'
            path.write_text('original')
            collector.publish('replacement\n', path)
            self.assertEqual(path.read_text(), 'replacement\n')
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)
            with patch.object(collector.os, 'replace', side_effect=OSError('fixture')):
                with self.assertRaises(OSError):
                    collector.publish('incomplete', path)
            self.assertEqual(path.read_text(), 'replacement\n')
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_failure_removes_names_and_preserves_last_success(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'metadata.prom'
            collector.publish(collector.render(collector.project(FIXTURE), True, 42), path)
            with patch.object(collector, 'fetch_containers', side_effect=ValueError('DO_NOT_EXPORT')):
                with self.assertLogs(level='WARNING') as logs:
                    self.assertEqual(collector.collect(42, output=path), 42)
            text = path.read_text()
            self.assertNotIn('fixture-app', text)
            self.assertIn('docker_container_metadata_collection_success 0\n', text)
            self.assertIn('docker_container_metadata_last_success_timestamp_seconds 42.000\n', text)
            self.assertNotIn('DO_NOT_EXPORT', '\n'.join(logs.output))


if __name__ == '__main__':
    unittest.main()
