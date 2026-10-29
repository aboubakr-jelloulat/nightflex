"""Publish allowlisted Docker names without a Docker API network listener.

This trusted, networkless helper needs the daemon socket. Its only daemon
request is a fixed GET /containers/json; no inspect, proxy, or mutation API is
implemented. Do not make its endpoint or request path configurable.
"""
import argparse
import http.client
import json
import logging
import os
from pathlib import Path
import re
import socket
import tempfile
import time


SOCKET = '/run/docker.sock'
OUTPUT = Path('/textfile/container-metadata.prom')
INTERVAL = 15
TIMEOUT = 3
MAX_BYTES = 4 * 1024 * 1024
MAX_CONTAINERS = 2048
ID = re.compile(r'[0-9a-f]{64}')
NAME = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}')
LABELS = ('com.docker.compose.project', 'com.docker.compose.service')


class DockerConnection(http.client.HTTPConnection):
    def __init__(self, socket_path=SOCKET):
        super().__init__('localhost', timeout=TIMEOUT)
        self.socket_path = socket_path

    def connect(self):
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.settimeout(self.timeout)
        try:
            connection.connect(self.socket_path)
        except BaseException:
            connection.close()
            raise
        self.sock = connection


def fetch_containers(socket_path=SOCKET):
    connection = DockerConnection(socket_path)
    try:
        connection.request('GET', '/containers/json', headers={'Connection': 'close'})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError('Docker metadata request failed')
        size = response.getheader('Content-Length')
        if size is not None and (int(size) < 0 or int(size) > MAX_BYTES):
            raise ValueError('Docker metadata response too large')
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError('Docker metadata response too large')
        containers = json.loads(body)
        if not isinstance(containers, list) or len(containers) > MAX_CONTAINERS:
            raise ValueError('Invalid Docker metadata list')
        return containers
    finally:
        connection.close()


def project(containers):
    """Discard commands, other labels and every field outside this schema."""
    result = {}
    for container in containers:
        if not isinstance(container, dict):
            continue
        container_id, names = container.get('Id'), container.get('Names')
        if not isinstance(container_id, str) or not ID.fullmatch(container_id):
            continue
        if not isinstance(names, list) or not names or not isinstance(names[0], str):
            continue
        name = names[0].lstrip('/')
        if not NAME.fullmatch(name):
            continue
        labels = container.get('Labels')
        labels = labels if isinstance(labels, dict) else {}
        values = [labels.get(key, '') for key in LABELS]
        values = [value if isinstance(value, str) and NAME.fullmatch(value) else ''
                  for value in values]
        result[container_id] = (name, *values)
    return result


def render(containers, success, last_success):
    lines = [
        '# HELP docker_container_info Allowlisted running Docker container metadata.',
        '# TYPE docker_container_info gauge',
    ]
    for container_id, (name, project_name, service) in sorted(containers.items()):
        lines.append('docker_container_info{container_id="' + container_id
                     + '",name="' + name + '",compose_project="' + project_name
                     + '",compose_service="' + service + '"} 1')
    lines += [
        '# HELP docker_container_metadata_collection_success Last Docker metadata request succeeded.',
        '# TYPE docker_container_metadata_collection_success gauge',
        f'docker_container_metadata_collection_success {int(success)}',
        '# HELP docker_container_metadata_last_success_timestamp_seconds Last successful metadata collection time.',
        '# TYPE docker_container_metadata_last_success_timestamp_seconds gauge',
        f'docker_container_metadata_last_success_timestamp_seconds {last_success:.3f}',
    ]
    return '\n'.join(lines) + '\n'


def publish(contents, output=OUTPUT):
    output = Path(output)
    descriptor, temporary = tempfile.mkstemp(prefix='.metadata-', dir=output.parent)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            os.fchmod(stream.fileno(), 0o644)
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def collect(last_success, socket_path=SOCKET, output=OUTPUT):
    try:
        containers = project(fetch_containers(socket_path))
    except (OSError, ValueError, http.client.HTTPException):
        # Never log raw Docker responses, labels, commands or exception strings.
        logging.warning('Docker metadata unavailable; suppressing container names')
        containers, success = {}, False
    else:
        last_success, success = time.time(), True
    publish(render(containers, success, last_success), output)
    return last_success


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true', help='Publish one snapshot and exit')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    last_success = 0
    while True:
        started = time.monotonic()
        last_success = collect(last_success)
        if args.once:
            return
        time.sleep(max(0, INTERVAL - (time.monotonic() - started)))


if __name__ == '__main__':
    main()
