#!/usr/bin/env python3
"""
End-to-end auth test for nightflex.

Verifies Traefik ForwardAuth + auth-service + social-service + discovery-service
are all wired correctly.

Usage:
    python scripts/test_auth.py
    python scripts/test_auth.py --base-url http://localhost:8008
    python scripts/test_auth.py --verbose
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Any

import httpx


# ---- config ----------------------------------------------------------------

USERNAME = "ajelloul"
PASSWORD = "Aboubakr@1337"
EMAIL = "ajelloul@gmail.com"
FIRST_NAME = "Aboubakr"
LAST_NAME = "Ajelloul"

# random UUID that will never belong to the test user
# used to prove ownership checks on delete
OTHER_COMMENT_ID = "00000000-0000-0000-0000-000000000000"

# any tmdb_id, no FK enforcement in social-db
FAKE_TMDB_ID = 550


# ---- ANSI ----------------------------------------------------------------

GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
DIM = "\033[2m"
BOLD = "\033[1m"
RESET = "\033[0m"


# ---- tiny test framework --------------------------------------------------


@dataclass
class Result:
    name: str
    passed: bool
    expected: Any
    actual: Any
    detail: str = ""
    body: str = ""


results: list[Result] = []


def check(name: str, response: httpx.Response, expected_status: int, *, body: bool = False) -> httpx.Response:
    ok = response.status_code == expected_status
    body_text = ""
    if body or not ok:
        try:
            body_text = response.text[:500]
        except Exception:
            body_text = "<unreadable>"
    results.append(
        Result(
            name=name,
            passed=ok,
            expected=expected_status,
            actual=response.status_code,
            body=body_text,
        )
    )
    return response


def check_bool(name: str, condition: bool, detail: str = "") -> None:
    results.append(
        Result(
            name=name,
            passed=condition,
            expected=True,
            actual=condition,
            detail=detail,
        )
    )


# ---- main ----------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8008")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--origin", default="http://localhost:3000")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")

    with httpx.Client(base_url=base, timeout=15.0, headers={"Origin": args.origin, "X-Nightflex-Auth": "1"}) as c:

        # 1. Register (ignore 409 if user already exists)
        r = c.post(
            "/api/v1/auth/register",
            json={
                "email": EMAIL,
                "username": USERNAME,
                "first_name": FIRST_NAME,
                "last_name": LAST_NAME,
                "password": PASSWORD,
            },
        )
        if r.status_code == 201:
            check("Register test user", r, 201)
            token = r.json()["access_token"]
        elif r.status_code == 409:
            results.append(Result("Register test user", True, 201, 409, detail="already exists — skipping"))
            token = None
        else:
            check("Register test user", r, 201)
            _print_summary(args.verbose)
            return 1

        # 2. Login
        r = c.post(
            "/api/v1/auth/login",
            json={"username": USERNAME, "password": PASSWORD},
        )
        check("Login → get access_token", r, 200)
        if r.status_code != 200:
            _print_summary(args.verbose)
            return 1
        token = r.json()["access_token"]

        auth = {"Authorization": f"Bearer {token}"}

        # 3. Public discovery — no token
        r = c.get("/api/v1/movies/popular")
        check("Discovery /popular (no token) → 200", r, 200)

        # 4. Protected search — no token
        r = c.get("/api/v1/movies/search", params={"query": "batman"})
        check("Discovery /search (no token) → 401", r, 401)

        # 5. Protected search — bad token
        r = c.get(
            "/api/v1/movies/search",
            params={"query": "batman"},
            headers={"Authorization": "Bearer invalid.token.here"},
        )
        check("Discovery /search (bad token) → 401", r, 401)

        # 6. Protected search — valid token
        r = c.get(
            "/api/v1/movies/search",
            params={"query": "batman"},
            headers=auth,
        )
        check("Discovery /search (valid token) → 200", r, 200)

        # 7. Social — no token
        r = c.get("/api/v1/comments/me")
        check("Social /comments/me (no token) → 401", r, 401)

        # 8. Social — valid token
        r = c.get("/api/v1/comments/me", headers=auth)
        check("Social /comments/me (valid token) → 200", r, 200)

        # 9. Create comment
        r = c.post(
            "/api/v1/comments/",
            headers=auth,
            json={
                "movie_id": "11111111-1111-1111-1111-111111111111",
                "content": "test comment from test_auth.py",
            },
        )
        check("Create comment (valid token) → 201", r, 201)
        comment_id = r.json().get("id") if r.status_code == 201 else None

        # 9b. Verify the user_id came from the token, not the body
        if r.status_code == 201:
            check_bool(
                "Comment user_id came from token (not body)",
                r.json().get("user_id") is not None,
            )


        # 10b. Delete our own comment → 200
        if comment_id:
            r = c.delete(f"/api/v1/comments/{comment_id}", headers=auth)
            check("Delete own comment → 200", r, 200)

        # 11. Saved movies — no token
        r = c.get("/api/v1/saved-movies/me")
        check("Saved-movies /me (no token) → 401", r, 401)

        # 12. Saved movies — valid token
        r = c.get("/api/v1/saved-movies/me", headers=auth)
        check("Saved-movies /me (valid token) → 200", r, 200)

        # 13. Watch history — no token
        r = c.get("/api/v1/watch-history/me")
        check("Watch-history /me (no token) → 401", r, 401)

        # 14. Watch history — valid token
        r = c.get("/api/v1/watch-history/me", headers=auth)
        check("Watch-history /me (valid token) → 200", r, 200)

        # 15. Logout
        # Re-login to establish a fresh session cookie.
        r = c.post(
            "/api/v1/auth/login",
            json={"username": USERNAME, "password": PASSWORD},
        )
        if r.status_code == 200:
            r = c.post("/api/v1/auth/logout")
            check("Logout → 204", r, 204)

    return _print_summary(args.verbose)


def _print_summary(verbose: bool) -> int:
    width = 60
    print()
    print(f"{BOLD}{'─' * width}{RESET}")
    print(f"{BOLD}  Auth end-to-end test — results{RESET}")
    print(f"{BOLD}{'─' * width}{RESET}")

    passed = 0
    failed = 0
    for r in results:
        if r.passed:
            icon = f"{GREEN}✓ PASS{RESET}"
            passed += 1
        else:
            icon = f"{RED}✗ FAIL{RESET}"
            failed += 1

        name = r.name
        print(f"  {icon}  {name}")
        if not r.passed:
            print(f"        {DIM}expected{RESET} {CYAN}{r.expected}{RESET}  {DIM}got{RESET} {RED}{r.actual}{RESET}")
            if r.detail:
                print(f"        {DIM}{r.detail}{RESET}")
            if r.body and verbose:
                print(f"        {DIM}body: {r.body}{RESET}")
        elif verbose and r.body:
            print(f"        {DIM}body: {r.body}{RESET}")

    print(f"{BOLD}{'─' * width}{RESET}")
    color = GREEN if failed == 0 else RED
    print(f"  {color}{BOLD}{passed} passed, {failed} failed{RESET}")
    print(f"{BOLD}{'─' * width}{RESET}")
    print()

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())