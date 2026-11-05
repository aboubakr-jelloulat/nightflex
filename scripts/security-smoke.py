#!/usr/bin/env python3
"""Read-only checks for Nightflex's local HTTPS edge; uses the Python stdlib.

Run: python3 scripts/security-smoke.py --output /tmp/nightflex-smoke.json
These checks do not authenticate, create accounts, or start downloads.
They are a regression smoke test, not a complete security assessment.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
from pathlib import Path
import ssl
import sys
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]


def cases():
    checks = []

    def add(name, path, expected, method="GET", headers=None, body=None):
        checks.append((name, path, tuple(expected), method, headers or {}, body))

    # The frontend redirects the root URL to the public dashboard.
    add("homepage", "/", [200, 302])
    add("WAF health", "/healthz", [200])
    for path in ("/internal/validate", "/metrics", "/docs", "/redoc", "/openapi.json",
                 "/api/v1/torrent/health", "/api/v1/torrent/jobs/audit-missing"):
        add("private endpoint", path, [403, 404])
    for path in ("/api/v1/profile", "/api/v1/users/me", "/api/v1/movies/search?query=audit",
                 "/api/v1/comments/me", "/api/v1/watch-history/me", "/api/v1/saved-movies/me",
                 "/api/v1/stream/jobs/audit-missing", "/api/v1/stream/watch/audit-missing"):
        add("missing authentication", path, [401, 403])
        add("forged identity", path, [400, 401, 403], headers={
            "X-User-Id": "00000000-0000-0000-0000-000000000001",
            "X-Username": "audit", "X-Forwarded-For": "127.0.0.1"})
        add("invalid bearer", path, [401, 403], headers={"Authorization": "Bearer invalid.token.value"})
    add("unauthenticated stream creation", "/api/v1/stream/start", [401, 403], "POST",
        {"Content-Type": "application/json"}, "{}")
    add("untrusted Host", "/", [421], headers={"Host": "untrusted.invalid"})
    add("TRACE disabled", "/", [403, 405], "TRACE")
    add("foreign-origin refresh", "/api/v1/auth/refresh", [403], "POST",
        {"Origin": "https://untrusted.invalid", "X-Nightflex-Auth": "1"})
    for path in ("/.env", "/.git/config", "/api/v1/auth/openapi.json", "/api/v1/profile/openapi.json",
                 "/api/v1/movies/openapi.json"):
        add("configuration/documentation exposure", path, [403, 404])
    for path in ("/grafana/api/datasources", "/grafana/api/admin/settings"):
        add("Grafana authentication", path, [401, 403])
    for path in ("/api/v1/movies/%73earch?query=a", "/api/v1//movies/search?query=a",
                 "//api/v1/movies/search?query=a", "/api/v1/movies/search/?query=a",
                 "/api/v1/movies/./search?query=a", "/api/v1/movies/%2e/search?query=a"):
        add("normalized path authentication", path, [400, 401, 403])
    add("encoded slash rejected", "/api/v1/movies/search%2f?query=a", [400, 403])
    add("SQL injection sample", "/api/v1/movies/popular?page=1%20UNION%20SELECT%20password%20FROM%20users",
        [403])
    add("XSS sample", "/?audit=%3Cscript%3Ealert(1)%3C%2Fscript%3E", [403])
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="https://localhost:8443")
    parser.add_argument("--ca", type=Path, default=ROOT / "infrastructure/cybersec/tls/ca.crt")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    target = urlsplit(args.url)
    if (target.scheme != "https" or not target.hostname or target.username or target.password
            or target.path not in ("", "/") or target.query or target.fragment):
        parser.error("--url must be an HTTPS origin without credentials, path, query, or fragment")
    try:
        port = target.port or 443
        context = ssl.create_default_context(cafile=str(args.ca))
    except (OSError, ValueError, ssl.SSLError) as exc:
        parser.error(str(exc))

    def probe(check):
        name, path, expected, method, headers, body = check
        result = {"check": name, "method": method, "path": path, "expected": expected}
        connection = http.client.HTTPSConnection(target.hostname, port, context=context, timeout=12)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            response.read(4096)
            result.update(status=response.status, passed=response.status in expected)
            # Save browser policy headers; never save cookies, tokens, or response bodies.
            result["headers"] = {
                key: value for key, value in response.getheaders()
                if key.lower() in ("cache-control", "content-type", "content-security-policy",
                                   "strict-transport-security", "x-content-type-options", "x-frame-options")}
        except (OSError, http.client.HTTPException) as exc:
            result.update(error=str(exc), passed=False)
        finally:
            connection.close()
        return result

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(probe, cases()))
    failed = [result for result in results if not result["passed"]]
    report = {"origin": args.url, "checks": len(results), "passed": len(results) - len(failed),
              "failed": len(failed), "results": results}
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    for result in failed:
        print(json.dumps(result), file=sys.stderr)
    print(f"{report['passed']}/{report['checks']} edge checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
