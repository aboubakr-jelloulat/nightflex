#!/usr/bin/env python3
"""Check monitoring/cybersecurity configuration without runtime credentials or startup."""
import argparse
import configparser
from copy import deepcopy
import hashlib
from ipaddress import ip_address
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILES = [ROOT / 'infrastructure/docker' / ('docker-compose' + suffix + '.yml')
                 for suffix in ['', '.monitoring', '.cybersec', '.vault']]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def model():
    # Keep local environment files out of CI, including the WAF settings.
    # Reset only env_file; never create, read or print a runtime .env file here.
    with tempfile.TemporaryDirectory(prefix='nightflex-config-') as directory:
        override = Path(directory) / 'validation-only.yml'
        override.write_text('services:\n  auth-service:\n    env_file: !reset []\n'
                            '  grafana:\n    env_file: !reset []\n'
                            '  waf:\n    env_file: !reset []\n')
        command = ['docker', 'compose', '--env-file', '/dev/null']
        for path in COMPOSE_FILES:
            command += ['-f', str(path)]
        command += ['-f', str(override), 'config', '--format', 'json']
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=30)
        require(result.returncode == 0, 'Compose model validation failed; inspect make config locally.')
        return json.loads(result.stdout)


PROXIED_SERVICES = ('discovery-service', 'social-service', 'torrent-service')


def check_proxy_trust(data):
    services = data['services']
    app_network = services['traefik'].get('networks', {}).get('nightflex-network') or {}
    try:
        proxy_ip = ip_address(app_network.get('ipv4_address', ''))
    except ValueError:
        raise RuntimeError('Traefik requires a fixed application-network IPv4 address.') from None
    require(proxy_ip.version == 4 and not (proxy_ip.is_unspecified or proxy_ip.is_loopback or proxy_ip.is_multicast),
            'Traefik application-network address must be an explicit unicast IPv4 address.')
    for name in PROXIED_SERVICES:
        service = services[name]
        require('nightflex-network' in service.get('networks', {}),
                'Proxied service must share the Traefik application network: ' + name)
        environment = service.get('environment') or {}
        require(isinstance(environment, dict), 'Expected a normalized environment mapping for ' + name)
        value = environment.get('FORWARDED_ALLOW_IPS')
        require(isinstance(value, str) and value.strip() == str(proxy_ip),
                'FORWARDED_ALLOW_IPS must trust only the configured Traefik application IP: ' + name)


def check_proxy_regressions(data):
    # Exercise trust boundaries with public fixtures; no environment files or
    # application source changes are needed to test these deployment settings.
    services = data['services']
    fixture = {'services': {'traefik': {'networks': deepcopy(services['traefik']['networks'])}}}
    for name in PROXIED_SERVICES:
        fixture['services'][name] = {
            'networks': {'nightflex-network': {}},
            'environment': {'FORWARDED_ALLOW_IPS': services[name]['environment']['FORWARDED_ALLOW_IPS']},
        }
    check_proxy_trust(fixture)
    count = 1

    def rejected(candidate):
        nonlocal count
        try:
            check_proxy_trust(candidate)
        except RuntimeError:
            count += 1
            return
        raise RuntimeError('Proxy trust guard accepted an unsafe controlled configuration.')

    for name in PROXIED_SERVICES:
        for value in (None, '', '*', '0.0.0.0/0', '172.30.51.0/24', '127.0.0.1',
                      '172.30.51.2,172.30.50.2'):
            candidate = deepcopy(fixture)
            if value is None:
                candidate['services'][name]['environment'].pop('FORWARDED_ALLOW_IPS')
            else:
                candidate['services'][name]['environment']['FORWARDED_ALLOW_IPS'] = value
            rejected(candidate)
        candidate = deepcopy(fixture)
        candidate['services'][name]['networks'] = {}
        rejected(candidate)

    for value in ('', '*', '0.0.0.0', '127.0.0.1', '224.0.0.1', '172.30.51.0/24'):
        candidate = deepcopy(fixture)
        candidate['services']['traefik']['networks']['nightflex-network']['ipv4_address'] = value
        rejected(candidate)

    # The expected address comes from Traefik, rather than a hardcoded IP in
    # the checker. Moving it requires every backend trust entry to move too.
    candidate = deepcopy(fixture)
    current = candidate['services']['traefik']['networks']['nightflex-network']['ipv4_address']
    moved = '172.30.51.3' if current != '172.30.51.3' else '172.30.51.4'
    candidate['services']['traefik']['networks']['nightflex-network']['ipv4_address'] = moved
    rejected(candidate)
    for name in PROXIED_SERVICES:
        candidate['services'][name]['environment']['FORWARDED_ALLOW_IPS'] = moved
    check_proxy_trust(candidate)
    return count + 1


CADVISOR_DIGEST = 'sha256:b8e7d1093144fd088f425ff003d75a4aa405de075db78dae3bc563730b1bd07a'
CADVISOR_FLAGS = {
    '--docker=unix:///run/docker.sock', '--docker_only=true', '--enable_metrics=cpu,memory',
    '--store_container_labels=false', '--housekeeping_interval=5s',
    '--allow_dynamic_housekeeping=false', '--global_housekeeping_interval=10s', '--logtostderr=true',
}


def check_cadvisor(data):
    services = data['services']
    service = services['cadvisor']
    require(service.get('image', '').endswith('@' + CADVISOR_DIGEST),
            'Use the runtime-tested cAdvisor image digest.')
    require('container-metadata' not in services
            and 'container-metadata-textfiles' not in data.get('volumes', {}),
            'Native cAdvisor replaces the custom metadata service and textfile volume.')
    node = services['node-exporter']
    require(not any(flag.startswith('--collector.textfile.directory') for flag in node.get('command', []))
            and not any(volume.get('source') == 'container-metadata-textfiles'
                        for consumer in services.values() for volume in consumer.get('volumes', [])),
            'Remove the obsolete metadata textfile collector and mounts.')
    require(service.get('user') == '0:0' and service.get('cgroup') == 'host',
            'Native cAdvisor needs root for the daemon socket and the host cgroup namespace.')
    require(not service.get('privileged') and 'ALL' in service.get('cap_drop', [])
            and not service.get('cap_add') and not service.get('devices'),
            'cAdvisor must drop all capabilities and receive no devices or extra privileges.')
    require(service.get('read_only') and 'no-new-privileges:true' in service.get('security_opt', []),
            'cAdvisor requires a read-only root filesystem and no new privileges.')
    require(float(service.get('cpus', 0)) > 0 and int(service.get('mem_limit', 0)) > 0
            and int(service.get('pids_limit', 0)) > 0, 'cAdvisor requires CPU, memory and process limits.')
    require(set(service.get('networks', {})) == {'monitoring-network'}
            and not service.get('network_mode') and not service.get('ports'),
            'cAdvisor must remain on its private monitoring network without published ports.')
    command = service.get('command') or []
    require(len(command) == len(CADVISOR_FLAGS) and set(command) == CADVISOR_FLAGS,
            'Use the native Docker endpoint and only the reviewed CPU/memory collection flags.')
    mounts = service.get('volumes') or []
    require(len(mounts) == 3 and all(volume.get('type') == 'bind' and volume.get('read_only')
                                    for volume in mounts)
            and {(volume.get('source'), volume.get('target')) for volume in mounts}
            == {('/sys', '/sys'), ('/var/run/docker.sock', '/run/docker.sock'), ('/', '/rootfs')},
            'cAdvisor requires exactly read-only sysfs, the Docker socket and host root at /rootfs.')


def check_cadvisor_regressions(data):
    check_cadvisor(data)
    candidates = []
    for field, value in [
        ('image', 'ghcr.io/google/cadvisor:latest'),
        ('user', '65534:65534'), ('read_only', False), ('privileged', True),
        ('cap_drop', []), ('cap_add', ['SYS_ADMIN']), ('devices', ['/dev/kmsg']),
        ('security_opt', []), ('cgroup', 'private'), ('cpus', 0), ('mem_limit', 0), ('pids_limit', 0),
        ('networks', {'monitoring-network': {}, 'nightflex-network': {}}),
        ('network_mode', 'host'), ('ports', [{'target': 8080, 'published': '18080'}]),
    ]:
        candidate = deepcopy(data)
        candidate['services']['cadvisor'][field] = value
        candidates.append(candidate)
    for original, replacement in [
        ('--docker=unix:///run/docker.sock', '--docker=unix:///nonexistent'),
        ('--docker_only=true', '--docker_only=false'),
        ('--enable_metrics=cpu,memory', '--enable_metrics=cpu,memory,disk'),
        ('--store_container_labels=false', '--store_container_labels=true'),
        ('--allow_dynamic_housekeeping=false', '--allow_dynamic_housekeeping=true'),
    ]:
        candidate = deepcopy(data)
        command = candidate['services']['cadvisor']['command']
        command[command.index(original)] = replacement
        candidates.append(candidate)
    # Each allowed bind must remain read-only; omission and extra host paths fail too.
    for index in range(len(data['services']['cadvisor']['volumes'])):
        candidate = deepcopy(data)
        candidate['services']['cadvisor']['volumes'][index]['read_only'] = False
        candidates.append(candidate)
    for extra in (False, True):
        candidate = deepcopy(data)
        mounts = candidate['services']['cadvisor']['volumes']
        if extra:
            mounts.append({'type': 'bind', 'source': '/run', 'target': '/runtime', 'read_only': True})
        else:
            mounts.pop()
        candidates.append(candidate)
    for obsolete in ('service', 'volume', 'textfile'):
        candidate = deepcopy(data)
        if obsolete == 'service':
            candidate['services']['container-metadata'] = {}
        elif obsolete == 'volume':
            candidate.setdefault('volumes', {})['container-metadata-textfiles'] = {}
        else:
            candidate['services']['node-exporter']['command'].append('--collector.textfile.directory=/textfile')
        candidates.append(candidate)
    for candidate in candidates:
        try:
            check_cadvisor(candidate)
        except RuntimeError:
            continue
        raise RuntimeError('Native cAdvisor guard accepted an unsafe controlled configuration.')
    return 1 + len(candidates)


def check_model(data):
    services, networks = data['services'], data['networks']
    check_proxy_trust(data)
    published = [(name, port) for name, service in services.items()
                 for port in service.get('ports', [])]
    require(len(published) == 2, 'Only the two WAF web ports should be published.')
    require(all(name == 'waf' and port.get('host_ip') == '127.0.0.1'
                for name, port in published), 'Web bindings must be WAF-only and loopback-only.')
    require({str(port['published']) for _, port in published} == {'8080', '8443'},
            'Unexpected public web ports.')
    auth = services['auth-service']
    require(str(auth.get('user', '')).split(':')[0] not in {'', 'root', '0'},
            'Auth must run with the configured unprivileged numeric user.')
    require(auth.get('read_only') and 'ALL' in auth.get('cap_drop', []),
            'Auth requires a read-only root filesystem and dropped capabilities.')
    require('no-new-privileges:true' in auth.get('security_opt', []),
            'Auth must prevent acquiring new privileges.')
    torrent = services['torrent-service']
    require(float(torrent.get('cpus', 0)) > 0 and int(torrent.get('mem_limit', 0)) > 0
            and int(torrent.get('pids_limit', 0)) > 0,
            'Torrent requires Docker CPU, memory and process containment.')
    require('no-new-privileges:true' in torrent.get('security_opt', []),
            'Torrent must prevent acquiring new privileges.')
    for database, application in [('auth-db', 'auth-service'), ('postgres', 'torrent-service'),
                                  ('social-db', 'social-service'), ('discovery-cache', 'discovery-service')]:
        joined = set(services[database]['networks'])
        require(len(joined) == 1 and joined <= set(services[application]['networks']),
                'Database/cache must share only its dedicated network with its application: ' + database)
        network = next(iter(joined))
        require(networks[network].get('internal'), 'Data network must be internal: ' + network)
        require(not (joined & set(services['traefik']['networks'])),
                'Gateway must not join data networks.')
    for network in ['monitoring-network', 'metrics-network', 'monitoring-access', 'vault-network']:
        require(networks[network].get('internal'), 'Private module network required: ' + network)
    check_cadvisor(data)
    require(set(services['vault']['networks']) == {'vault-network'}, 'Vault must use its isolated network.')
    require(all('docker.sock' not in volume.get('source', '')
                for volume in services['traefik'].get('volumes', [])),
            'Traefik must use the file provider without the Docker socket.')
    for name, port in [('discovery-service', 8000), ('torrent-service', 8001)]:
        probe = ' '.join(str(part) for part in services[name]['healthcheck']['test'])
        require(f':{port}/livez' in probe, 'Use the existing upstream liveness endpoint for ' + name)


def check_monitoring():
    grafana = configparser.ConfigParser()
    grafana.read(ROOT / 'infrastructure/monitoring/grafana/grafana.ini')
    require(grafana['server']['root_url'] == 'https://localhost:8443/grafana/', 'Grafana external URL mismatch.')
    require(grafana['server'].getboolean('serve_from_sub_path'), 'Grafana subpath serving is required.')
    require(grafana['security'].getboolean('cookie_secure'), 'Grafana cookies must use HTTPS.')
    require(not grafana['users'].getboolean('allow_sign_up'), 'Grafana public signup must be disabled.')
    require(not grafana['auth.anonymous'].getboolean('enabled'), 'Grafana anonymous access must be disabled.')
    for service in ['discovery-service', 'torrent-service']:
        source = (ROOT / f'backend/services/{service}/src/monitoring.py').read_text()
        require('^/metrics$' in source and '^/livez$' in source, 'Health/metrics exclusions missing: ' + service)
        main = (ROOT / f'backend/services/{service}/src/main.py').read_text()
        require('install_monitoring(app)' in main, 'Upstream metrics hook missing: ' + service)


def check_tls():
    script = ROOT / 'infrastructure/cybersec/create-local-certs.sh'
    with tempfile.TemporaryDirectory(prefix='nightflex-tls-check-') as directory:
        base = Path(directory)

        def snapshot(folder):
            return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mode & 0o777)
                    for p in folder.iterdir() if p.is_file()}

        def launch(output, env=None):
            return subprocess.run(['sh', str(script), str(output)], capture_output=True,
                                  env=env, timeout=180)

        # Prove a failed container cannot fall back to host OpenSSL, sudo,
        # package installation, or host/browser trust-store changes.
        tools = base / 'fake-tools'
        tools.mkdir()
        calls, forbidden = base / 'docker-calls.jsonl', base / 'forbidden-call'
        fake = tools / 'docker'
        fake.write_text(f'#!{sys.executable}\n'
                        'import json, os, sys\n'
                        'with open(os.environ["TLS_CHECK_CALLS"], "a") as log:\n'
                        '    log.write(json.dumps(sys.argv[1:]) + "\\n")\n'
                        'sys.exit(42)\n')
        fake.chmod(0o700)
        blocked = (f'#!{sys.executable}\n'
                   'import os, sys\n'
                   'with open(os.environ["TLS_CHECK_FORBIDDEN"], "a") as log:\n'
                   '    log.write(sys.argv[0] + "\\n")\n'
                   'sys.exit(43)\n')
        for name in ('openssl', 'sudo', 'apt', 'apt-get', 'apk', 'dnf', 'yum',
                     'certutil', 'update-ca-certificates', 'update-ca-trust', 'trust', 'security'):
            target = tools / name
            target.write_text(blocked)
            target.chmod(0o700)
        environment = dict(os.environ, PATH=str(tools) + os.pathsep + os.environ.get('PATH', ''),
                           TLS_CHECK_CALLS=str(calls), TLS_CHECK_FORBIDDEN=str(forbidden))

        def option(arguments, flag):
            for index, argument in enumerate(arguments):
                if argument == flag:
                    return arguments[index + 1] if index + 1 < len(arguments) else None
                if argument.startswith(flag + '='):
                    return argument.split('=', 1)[1]
            return None

        # Both creation and reuse must propagate container failure without
        # changing certificate files. Paths include spaces deliberately.
        for existing in (False, True):
            output = base / ('existing state' if existing else 'failed creation')
            if existing:
                output.mkdir()
                (output / 'edge.key').write_text('test-only-preserved-marker')
            before = snapshot(output) if existing else {}
            result = launch(output, environment)
            require(result.returncode != 0, 'Certificate container failure must propagate to the caller.')
            require(not forbidden.exists(), 'Certificate setup must not run host crypto, sudo, or trust installers.')
            require(snapshot(output) == before,
                    'Failed certificate work must preserve existing files and leave new directories empty.')
            arguments = json.loads(calls.read_text().splitlines()[-1])
            require(arguments and arguments[0] == 'run' and '--rm' in arguments and '-i' in arguments,
                    'Certificates must use a disposable Docker run with the generator passed through stdin.')
            require(option(arguments, '--network') == 'none'
                    and option(arguments, '--cap-drop') == 'ALL'
                    and option(arguments, '--security-opt') == 'no-new-privileges:true'
                    and option(arguments, '--user') == f'{os.getuid()}:{os.getgid()}'
                    and '--privileged' not in arguments and option(arguments, '--cap-add') is None,
                    'Certificate containers must be isolated and use the invoking host UID/GID.')
            mounts = [argument for argument in arguments if argument.startswith('type=bind,')]
            require(len(mounts) == 1 and 'readonly' not in mounts[0],
                    'Certificate containers must mount only the certificate directory, read-write.')
            mount = dict(part.split('=', 1) for part in mounts[0].split(',') if '=' in part)
            require(mount.get('src', mount.get('source')) == str(output)
                    and mount.get('dst', mount.get('target')) == '/certificates',
                    'The certificate mount must expose only the requested output directory.')
        image = next((argument for argument in arguments if '@sha256:' in argument), '')
        digest = image.rpartition('@sha256:')[2]
        require(len(digest) == 64 and all(c in '0123456789abcdef' for c in digest),
                'Certificate generation requires a digest-pinned image.')

        output = base / 'valid state with spaces'
        result = launch(output)
        require(result.returncode == 0, 'Containerized certificate creation failed.')
        original = snapshot(output)
        require(set(original) == {'ca.crt', 'ca.key', 'edge.crt', 'edge.key'},
                'TLS generation must publish only the expected certificate and key files.')
        result = launch(output)
        require(result.returncode == 0 and snapshot(output) == original,
                'Reusing valid certificates must preserve their bytes and permissions.')
        require(output.stat().st_mode & 0o777 == 0o700, 'TLS directory must be private.')
        for name, mode in [('ca.key', 0o600), ('ca.crt', 0o644), ('edge.crt', 0o644), ('edge.key', 0o644)]:
            path = output / name
            require(path.stat().st_mode & 0o777 == mode, 'Unexpected TLS file permissions: ' + name)
            require(path.stat().st_uid == os.getuid() and path.stat().st_gid == os.getgid(),
                    'Generated TLS files must belong to the invoking host user: ' + name)

        # Verification uses the same pinned image, so the checker also needs
        # neither a host OpenSSL installation nor system certificate changes.
        for identity in (['-verify_hostname', 'localhost'], ['-verify_ip', '127.0.0.1']):
            command = ['docker', 'run', '--rm', '--network', 'none', '--cap-drop', 'ALL',
                       '--security-opt', 'no-new-privileges:true', '--user', f'{os.getuid()}:{os.getgid()}',
                       '--mount', f'type=bind,src={output},dst=/certificates,readonly',
                       '--entrypoint', 'openssl', image, 'verify', '-CAfile', '/certificates/ca.crt',
                       '-purpose', 'sslserver'] + identity + ['/certificates/edge.crt']
            verified = subprocess.run(command, capture_output=True, timeout=60)
            require(verified.returncode == 0, 'Leaf certificate must chain to its local CA for localhost and loopback.')

        invalid = base / 'incomplete'
        invalid.mkdir()
        marker = invalid / 'edge.key'
        marker.write_text('test-only-existing-file')
        before = snapshot(invalid)
        result = launch(invalid)
        require(result.returncode != 0 and snapshot(invalid) == before,
                'Incomplete existing TLS state must be rejected without replacement.')
        corrupted = base / 'invalid complete state'
        shutil.copytree(output, corrupted)
        (corrupted / 'edge.crt').write_text('test-only-invalid-certificate')
        before = snapshot(corrupted)
        result = launch(corrupted)
        require(result.returncode != 0 and snapshot(corrupted) == before,
                'Invalid complete TLS state must be rejected without replacement.')
        for key, replacement in [('ca.key', 'edge.key'), ('edge.key', 'ca.key')]:
            mismatched = base / ('mismatched-' + key)
            shutil.copytree(output, mismatched)
            shutil.copyfile(output / replacement, mismatched / key)
            before = snapshot(mismatched)
            result = launch(mismatched)
            require(result.returncode != 0 and snapshot(mismatched) == before,
                    'Mismatched certificate keys must be rejected without replacement: ' + key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skip-tls-generation', action='store_true')
    args = parser.parse_args()
    data = model()
    check_model(data)
    proxy_checks = check_proxy_regressions(data)
    cadvisor_checks = check_cadvisor_regressions(data)
    check_monitoring()
    if not args.skip_tls_generation:
        check_tls()
    print(f'Monitoring/cybersecurity configuration checks passed ({proxy_checks} proxy trust checks, '
          f'{cadvisor_checks} native cAdvisor checks); '
          'no runtime credentials or containers changed.')


if __name__ == '__main__':
    main()
