#!/usr/bin/env python3
"""Check monitoring/cybersecurity configuration without runtime credentials or startup."""
import argparse
import configparser
from copy import deepcopy
import hashlib
from ipaddress import ip_address
import json
from pathlib import Path
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILES = [ROOT / 'infrastructure/docker' / ('docker-compose' + suffix + '.yml')
                 for suffix in ['', '.monitoring', '.cybersec', '.vault']]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def model():
    # These files contain credentials on a real workstation. Reset only env_file
    # for validation; never create, read or print a real runtime .env file in CI.
    with tempfile.TemporaryDirectory(prefix='nightflex-config-') as directory:
        override = Path(directory) / 'validation-only.yml'
        override.write_text('services:\n  auth-service:\n    env_file: !reset []\n'
                            '  grafana:\n    env_file: !reset []\n')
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


CADVISOR_FLAGS = {
    '--docker=unix:///nonexistent', '--docker_only=true',
    '--raw_cgroup_prefix_whitelist=/system.slice/docker-', '--enable_metrics=cpu,memory',
    '--store_container_labels=false', '--housekeeping_interval=5s',
    '--allow_dynamic_housekeeping=false',
    '--global_housekeeping_interval=10s', '--logtostderr=true',
}


def check_container_metadata(data):
    services = data['services']
    cadvisor, metadata = services['cadvisor'], services['container-metadata']
    for name, service in [('cAdvisor', cadvisor), ('metadata collector', metadata)]:
        require(not service.get('privileged') and 'ALL' in service.get('cap_drop', []),
                name + ' must run without privileges or added capabilities.')
        require(not service.get('cap_add') and not service.get('devices'),
                name + ' must not receive devices or capabilities.')
        require(service.get('read_only') and 'no-new-privileges:true' in service.get('security_opt', []),
                name + ' requires a read-only root filesystem and no new privileges.')
        require(float(service.get('cpus', 0)) > 0 and int(service.get('mem_limit', 0)) > 0
                and int(service.get('pids_limit', 0)) > 0, name + ' requires resource limits.')
    require(cadvisor.get('user') == '65534:65534' and cadvisor.get('cgroup') == 'host',
            'cAdvisor requires an unprivileged user and the host cgroup namespace.')
    require(set(cadvisor.get('networks', {})) == {'monitoring-network'},
            'cAdvisor must join only its private monitoring network.')
    command = cadvisor.get('command') or []
    require(len(command) == len(CADVISOR_FLAGS) and set(command) == CADVISOR_FLAGS,
            'cAdvisor must collect only raw Docker CPU/memory cgroups without a daemon endpoint.')
    mounts = cadvisor.get('volumes') or []
    require(len(mounts) == 1 and mounts[0].get('type') == 'bind'
            and mounts[0].get('source') == '/sys' and mounts[0].get('target') == '/sys'
            and mounts[0].get('read_only'),
            'cAdvisor must mount only read-only sysfs; root/runtime/Docker paths expose socket aliases.')
    require(metadata.get('network_mode') == 'none' and not metadata.get('networks')
            and not metadata.get('ports') and not metadata.get('expose'),
            'The metadata collector must have no network or listener exposure.')
    require(metadata.get('user') == '0:0', 'The trusted collector needs the root-owned daemon socket.')
    require(not metadata.get('command') and not metadata.get('entrypoint'),
            'Do not override the fixed metadata collector program.')
    build = metadata.get('build') or {}
    require(build.get('context') == str(ROOT / 'infrastructure/monitoring/container-metadata'),
            'Use only the reviewed local metadata collector source.')
    mounts = metadata.get('volumes') or []
    socket_mounts = [volume for volume in mounts
                     if volume.get('source') == '/var/run/docker.sock'
                     and volume.get('target') == '/run/docker.sock' and volume.get('type') == 'bind'
                     and volume.get('read_only')]
    output_mounts = [volume for volume in mounts
                     if volume.get('source') == 'container-metadata-textfiles'
                     and volume.get('target') == '/textfile' and volume.get('type') == 'volume'
                     and not volume.get('read_only')]
    require(len(mounts) == 2 and len(socket_mounts) == len(output_mounts) == 1,
            'The collector may mount only its daemon socket and output volume.')
    node = services['node-exporter']
    require('--collector.textfile.directory=/textfile' in (node.get('command') or []),
            'Node exporter must publish the allowlisted metadata textfile.')
    require(any(volume.get('source') == 'container-metadata-textfiles'
                and volume.get('target') == '/textfile' and volume.get('read_only')
                for volume in node.get('volumes', [])),
            'Node exporter must read the metadata volume without write access.')


def check_metadata_regressions(data):
    check_container_metadata(data)
    changes = [
        ('cadvisor', 'user', '0:0'), ('cadvisor', 'read_only', False),
        ('cadvisor', 'privileged', True), ('cadvisor', 'cap_drop', []),
        ('cadvisor', 'cap_add', ['SYS_ADMIN']), ('cadvisor', 'security_opt', []),
        ('cadvisor', 'cgroup', 'private'), ('cadvisor', 'mem_limit', 0),
        ('cadvisor', 'networks', {'monitoring-network': {}, 'nightflex-network': {}}),
        ('container-metadata', 'network_mode', 'bridge'),
        ('container-metadata', 'read_only', False),
        ('container-metadata', 'entrypoint', ['sh']),
        ('container-metadata', 'cap_add', ['SYS_ADMIN']),
    ]
    candidates = []
    for service, field, value in changes:
        candidate = deepcopy(data)
        candidate['services'][service][field] = value
        candidates.append(candidate)
    for service, mount in [
        ('cadvisor', {'type': 'bind', 'source': '/', 'target': '/rootfs', 'read_only': True}),
        ('cadvisor', {'type': 'bind', 'source': '/run', 'target': '/runtime', 'read_only': True}),
        ('container-metadata', {'type': 'bind', 'source': '/', 'target': '/host', 'read_only': True}),
    ]:
        candidate = deepcopy(data)
        candidate['services'][service]['volumes'].append(mount)
        candidates.append(candidate)
    for source, replacement in [
        ('--docker=unix:///nonexistent', '--docker=unix:///var/run/docker.sock'),
        ('--raw_cgroup_prefix_whitelist=/system.slice/docker-', '--raw_cgroup_prefix_whitelist=/'),
        ('--allow_dynamic_housekeeping=false', '--allow_dynamic_housekeeping=true'),
    ]:
        candidate = deepcopy(data)
        command = candidate['services']['cadvisor']['command']
        command[command.index(source)] = replacement
        candidates.append(candidate)
    for candidate in candidates:
        try:
            check_container_metadata(candidate)
        except RuntimeError:
            continue
        raise RuntimeError('Metadata isolation guard accepted an unsafe controlled configuration.')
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
    check_container_metadata(data)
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
        output = Path(directory) / 'tls'
        for _ in range(2):
            result = subprocess.run(['sh', str(script), str(output)], capture_output=True, timeout=40)
            require(result.returncode == 0, 'Local certificate creation/reuse failed.')
            hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in output.iterdir()}
            if _ == 0:
                original = hashes
            else:
                require(hashes == original, 'Reusing a valid certificate pair must not replace it.')
        verified = subprocess.run(['openssl', 'verify', '-CAfile', str(output / 'ca.crt'),
                                   '-verify_hostname', 'localhost', str(output / 'edge.crt')],
                                  capture_output=True, timeout=10)
        require(verified.returncode == 0, 'Leaf certificate must chain to its local CA for localhost.')
        require(output.stat().st_mode & 0o777 == 0o700, 'TLS directory must be private.')
        require((output / 'ca.key').stat().st_mode & 0o777 == 0o600, 'CA key must be private.')
        invalid = Path(directory) / 'incomplete'
        invalid.mkdir()
        marker = invalid / 'edge.key'
        marker.write_text('test-only-existing-file')
        result = subprocess.run(['sh', str(script), str(invalid)], capture_output=True, timeout=10)
        require(result.returncode != 0 and marker.read_text() == 'test-only-existing-file',
                'Incomplete existing TLS state must be rejected without replacement.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skip-tls-generation', action='store_true')
    args = parser.parse_args()
    data = model()
    check_model(data)
    proxy_checks = check_proxy_regressions(data)
    metadata_checks = check_metadata_regressions(data)
    check_monitoring()
    if not args.skip_tls_generation:
        check_tls()
    print(f'Monitoring/cybersecurity configuration checks passed ({proxy_checks} proxy trust checks, '
          f'{metadata_checks} metadata isolation checks); '
          'no runtime credentials or containers changed.')


if __name__ == '__main__':
    main()
