#!/usr/bin/env python3
"""
Security / abuse tests for nightflex.

Usage:
    python scripts/test_security.py
    python scripts/test_security.py --base-url http://localhost:8008
    python scripts/test_security.py --verbose
"""


# python scripts/test_security.py --verbose       


from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import sys
import time
import uuid
from dataclasses import dataclass

import httpx


GREEN = "\033[92m"
RED = "\033[91m"
DIM = "\033[2m"
BOLD = "\033[1m"
RESET = "\033[0m"


# ---- test framework ------------------------------------------------------

@dataclass
class Result:
    section: str
    name: str
    passed: bool
    expected: object
    actual: object
    body: str = ""


results: list[Result] = []
current_section = ["misc"]


def section(name: str) -> None:
    current_section[0] = name


def check(name: str, response: httpx.Response, *expected_status: int, verbose: bool = False) -> httpx.Response:
    ok = response.status_code in expected_status
    body = response.text[:300] if (verbose or not ok) else ""
    results.append(Result(current_section[0], name, ok, list(expected_status), response.status_code, body))
    return response


def check_bool(name: str, condition: bool, note: str = "") -> None:
    results.append(Result(current_section[0], name, condition, True, condition, note))


# ---- helpers -------------------------------------------------------------

def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def forge_jwt_none(sub: str) -> str:
    header = b64url(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    payload = b64url(json.dumps({"sub": sub, "exp": int(time.time()) + 3600}).encode())
    return f"{header}.{payload}."


def forge_jwt_wrong_key(sub: str) -> str:
    header = b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = b64url(json.dumps({"sub": sub, "exp": int(time.time()) + 3600}).encode())
    signing_input = f"{header}.{payload}".encode()
    sig = hmac.new(b"wrong-secret", signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{b64url(sig)}"


def forge_jwt_expired(sub: str) -> str:
    header = b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = b64url(json.dumps({"sub": sub, "exp": int(time.time()) - 3600}).encode())
    signing_input = f"{header}.{payload}".encode()
    sig = hmac.new(b"dev-secret-change-me", signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{b64url(sig)}"


def random_user(tag: str) -> dict:
    u = uuid.uuid4().hex[:8]
    return {
        "email": f"{tag}_{u}@test.com",
        "username": f"{tag}_{u}",
        "first_name": "T",
        "last_name": "U",
        "password": "SecurePass@1337",
    }


def register(c: httpx.Client, user: dict) -> httpx.Response:
    return c.post("/api/v1/auth/register", json=user)


def login(c: httpx.Client, username: str, password: str) -> httpx.Response:
    return c.post("/api/v1/auth/login", json={"username": username, "password": password})


# ---- main ----------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8008")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--origin", default="http://localhost:3000")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    v = args.verbose

    with httpx.Client(base_url=base, timeout=15.0, headers={"Origin": args.origin, "X-Nightflex-Auth": "1"}) as c:

        # -- SETUP ----------------------------------------------------------
        user_a = random_user("attacker")
        r = register(c, user_a)
        if r.status_code != 201:
            print(f"{RED}setup failed: cannot register user_a ({r.status_code}){RESET}")
            return 1
        token_a = r.json()["access_token"]
        auth_a = {"Authorization": f"Bearer {token_a}"}

        user_b = random_user("victim")
        r = register(c, user_b)
        if r.status_code != 201:
            print(f"{RED}setup failed: cannot register user_b ({r.status_code}){RESET}")
            return 1
        token_b = r.json()["access_token"]
        auth_b = {"Authorization": f"Bearer {token_b}"}

        # victim creates one comment, one saved movie, one watch history
        movie_uuid = str(uuid.uuid4())
        r = c.post("/api/v1/comments/", headers=auth_b, json={"movie_id": movie_uuid, "content": "victim comment"})
        victim_comment_id = r.json().get("id") if r.status_code == 201 else None

        r = c.post("/api/v1/saved-movies/", headers=auth_b, json={"tmdb_id": 999001})
        victim_saved_id = r.json().get("id") if r.status_code == 201 else None

        r = c.post("/api/v1/watch-history/", headers=auth_b, json={"tmdb_id": 999002, "movie_duration_seconds": 3600})
        victim_history_id = r.json().get("id") if r.status_code == 201 else None

        # -- SECTION: Auth registration attacks -----------------------------
        section("Auth - registration")

        r = register(c, {
            "email": f"weak_{uuid.uuid4().hex[:6]}@test.com",
            "username": f"weak_{uuid.uuid4().hex[:6]}",
            "first_name": "W", "last_name": "P", "password": "weakpass",
        })
        check("Weak password rejected", r, 422, verbose=v)

        r = register(c, {
            "email": user_a["email"],
            "username": f"dup_{uuid.uuid4().hex[:6]}",
            "first_name": "D", "last_name": "E", "password": "SecurePass@1337",
        })
        check("Duplicate email rejected", r, 409, verbose=v)

        r = register(c, {
            "email": f"dup_{uuid.uuid4().hex[:6]}@test.com",
            "username": user_a["username"],
            "first_name": "D", "last_name": "U", "password": "SecurePass@1337",
        })
        check("Duplicate username rejected", r, 409, verbose=v)

        r = register(c, {
            "email": "bad@@email",
            "username": "gooduser",
            "first_name": "X", "last_name": "Y", "password": "SecurePass@1337",
        })
        check("Malformed email rejected", r, 422, verbose=v)

        r = c.post("/api/v1/auth/register", content=b"not json", headers={"Content-Type": "application/json"})
        check("Malformed JSON body rejected", r, 422, verbose=v)

        r = register(c, {
            "email": f"sqli_{uuid.uuid4().hex[:6]}@test.com",
            "username": "Robert'); DROP TABLE users;--",
            "first_name": "S", "last_name": "Q", "password": "SecurePass@1337",
        })
        check("SQLi in username rejected (schema)", r, 422, verbose=v)

        # -- SECTION: Auth login attacks ------------------------------------
        section("Auth - login")

        r = login(c, user_a["username"], "wrong-password")
        check("Wrong password -> 401", r, 401, verbose=v)

        r = login(c, "does_not_exist_9999", "whatever")
        check("Unknown user -> 401", r, 401, verbose=v)

        r = login(c, user_a["username"], "")
        check("Empty password -> 401/422", r, 401, 422, verbose=v)

        r = c.post("/api/v1/auth/login", content=b"{", headers={"Content-Type": "application/json"})
        check("Malformed JSON at login -> 422", r, 422, verbose=v)

        r = login(c, "admin' OR '1'='1", "x")
        check("SQLi in login username -> 401", r, 401, verbose=v)

        # 30 rapid bad logins — expect no 5xx
        rapid_ok = True
        for _ in range(30):
            rr = login(c, user_a["username"], "bad")
            if rr.status_code >= 500:
                rapid_ok = False
                break
        check_bool("30 rapid bad logins - no 5xx", rapid_ok)

        # -- SECTION: Token attacks -----------------------------------------
        section("Tokens")

        sub_a = None
        # decode sub from token to forge valid-looking tokens
        try:
            parts = token_a.split(".")
            pad = "=" * (-len(parts[1]) % 4)
            sub_a = json.loads(base64.urlsafe_b64decode(parts[1] + pad))["sub"]
        except Exception:
            pass

        r = c.get("/api/v1/comments/me")
        check("No Authorization header -> 401", r, 401, verbose=v)

        r = c.get("/api/v1/comments/me", headers={"Authorization": "Bearer"})
        check("Empty bearer -> 401", r, 401, verbose=v)

        r = c.get("/api/v1/comments/me", headers={"Authorization": "Bearer not.a.jwt"})
        check("Garbage token -> 401", r, 401, verbose=v)

        r = c.get("/api/v1/comments/me", headers={"Authorization": "Basic dXNlcjpwYXNz"})
        check("Wrong auth scheme -> 401", r, 401, verbose=v)

        if sub_a:
            r = c.get("/api/v1/comments/me", headers={"Authorization": f"Bearer {forge_jwt_none(sub_a)}"})
            check("alg=none JWT -> 401", r, 401, verbose=v)

            r = c.get("/api/v1/comments/me", headers={"Authorization": f"Bearer {forge_jwt_wrong_key(sub_a)}"})
            check("Wrong-key JWT -> 401", r, 401, verbose=v)

            r = c.get("/api/v1/comments/me", headers={"Authorization": f"Bearer {forge_jwt_expired(sub_a)}"})
            check("Expired JWT -> 401", r, 401, verbose=v)

        # refresh token used as access token
        rr = login(c, user_a["username"], user_a["password"])
        if rr.status_code == 200:
            refresh_a = c.cookies.get("nightflex_refresh_token")
            r = c.get("/api/v1/comments/me", headers={"Authorization": f"Bearer {refresh_a}"})
            check("Refresh token as access -> 401", r, 401, verbose=v)

        # -- SECTION: Header spoofing through Traefik -----------------------
        section("Header spoofing")

        r = c.get(
            "/api/v1/comments/me",
            headers={**auth_a, "X-User-Id": str(uuid.uuid4()), "X-Username": "evil"},
        )
        check("Spoofed X-User-Id ignored (still 200)", r, 200, verbose=v)

        # verify the returned data belongs to user_a, not the spoofed id
        if r.status_code == 200:
            spoofed_wins = False
            body = r.json()
            for item in body.get("items", []):
                # user_a has no comments in this test, so items must be empty
                # if the spoofed header took effect, we'd see user_b's comment
                if item.get("user_id") != str(uuid.UUID(sub_a)) if sub_a else False:
                    spoofed_wins = True
            check_bool("Spoofed header did not leak other user's data", not spoofed_wins)

        # -- SECTION: IDOR --------------------------------------------------
        section("IDOR - cross-user access")

        if victim_comment_id:
            r = c.delete(f"/api/v1/comments/{victim_comment_id}", headers=auth_a)
            check("Delete other user's comment -> 403", r, 403, verbose=v)

            r = c.patch(
                f"/api/v1/comments/{victim_comment_id}",
                headers=auth_a,
                json={"content": "hacked"},
            )
            check("Update other user's comment -> 403", r, 403, verbose=v)

        if victim_saved_id:
            r = c.delete(f"/api/v1/saved-movies/{victim_saved_id}", headers=auth_a)
            check("Delete other user's saved movie -> 403", r, 403, verbose=v)

        if victim_history_id:
            r = c.patch(
                f"/api/v1/watch-history/{victim_history_id}",
                headers=auth_a,
                json={"progress_seconds": 9999},
            )
            check("Update other user's watch history -> 403", r, 403, verbose=v)

            r = c.delete(f"/api/v1/watch-history/{victim_history_id}", headers=auth_a)
            check("Delete other user's watch history -> 403", r, 403, verbose=v)

        r = c.delete(f"/api/v1/comments/{uuid.uuid4()}", headers=auth_a)
        check("Delete random UUID comment -> 404", r, 404, verbose=v)

        # -- SECTION: Body spoofing -----------------------------------------
        section("Body spoofing")

        fake_uid = str(uuid.uuid4())
        r = c.post(
            "/api/v1/comments/",
            headers=auth_a,
            json={"user_id": fake_uid, "username": "evil", "movie_id": str(uuid.uuid4()), "content": "x"},
        )
        if r.status_code == 201:
            returned_uid = r.json().get("user_id")
            check_bool("Comment user_id comes from token, not body", returned_uid != fake_uid)
            c.delete(f"/api/v1/comments/{r.json()['id']}", headers=auth_a)

        r = c.post(
            "/api/v1/saved-movies/",
            headers=auth_a,
            json={"user_id": fake_uid, "tmdb_id": 888001},
        )
        if r.status_code == 201:
            returned_uid = r.json().get("user_id")
            check_bool("Saved-movie user_id comes from token, not body", returned_uid != fake_uid)
            c.delete(f"/api/v1/saved-movies/{r.json()['id']}", headers=auth_a)

        r = c.post(
            "/api/v1/watch-history/",
            headers=auth_a,
            json={"user_id": fake_uid, "tmdb_id": 888002, "movie_duration_seconds": 100},
        )
        if r.status_code == 201:
            returned_uid = r.json().get("user_id")
            check_bool("Watch-history user_id comes from token, not body", returned_uid != fake_uid)
            c.delete(f"/api/v1/watch-history/{r.json()['id']}", headers=auth_a)

        # -- SECTION: Discovery ---------------------------------------------
        section("Discovery")

        r = c.get("/api/v1/movies/popular")
        check("Public /popular no token -> 200", r, 200, verbose=v)

        r = c.get("/api/v1/movies/search", params={"query": "batman"})
        check("/search no token -> 401", r, 401, verbose=v)

        r = c.get(
            "/api/v1/movies/search",
            params={"query": "batman"},
            headers={"Authorization": "Bearer garbage"},
        )
        check("/search bad token -> 401", r, 401, verbose=v)

        r = c.get(
            "/api/v1/movies/search",
            params={"query": "batman"},
            headers=auth_a,
        )
        check("/search valid token -> 200", r, 200, verbose=v)

        r = c.get(
            "/api/v1/movies/search",
            params={"query": "' OR 1=1 --"},
            headers=auth_a,
        )
        check("/search SQLi in query -> 200/422 no 500", r, 200, 422, verbose=v)

        r = c.get(
            "/api/v1/movies/search",
            params={"query": "a" * 500},
            headers=auth_a,
        )
        check("/search 500-char query -> 422", r, 422, verbose=v)

        r = c.get(
            "/api/v1/movies/search",
            params={"query": "x", "page": 999999999},
            headers=auth_a,
        )
        check("/search huge page -> 200/422 no 500", r, 200, 422, verbose=v)

        rapid_ok = True
        for _ in range(10):
            rr = c.get("/api/v1/movies/search", params={"query": "x"})
            if rr.status_code != 401:
                rapid_ok = False
                break
        check_bool("10 rapid unauth /search all 401", rapid_ok)

        # -- SECTION: Payload abuse -----------------------------------------
        section("Payload abuse")

        r = c.post(
            "/api/v1/comments/",
            headers=auth_a,
            json={"movie_id": str(uuid.uuid4()), "content": "x" * 100_000},
        )
        check("100KB comment rejected", r, 422, verbose=v)

        r = c.post(
            "/api/v1/comments/",
            headers=auth_a,
            json={"movie_id": str(uuid.uuid4()), "content": "   "},
        )
        check("Whitespace-only comment rejected", r, 422, verbose=v)

        r = c.get("/api/v1/comments/me", headers=auth_a, params={"limit": 999999})
        check("limit=999999 rejected", r, 422, verbose=v)

        r = c.get("/api/v1/comments/me", headers=auth_a, params={"limit": -1})
        check("limit=-1 rejected", r, 422, verbose=v)

        r = c.get("/api/v1/comments/me", headers=auth_a, params={"offset": -1})
        check("offset=-1 rejected", r, 422, verbose=v)

        # -- SECTION: Method / route abuse ----------------------------------
        section("Methods / routes")

        r = c.put("/api/v1/comments/", headers=auth_a, json={})
        check("PUT /comments/ -> 405", r, 405, verbose=v)

        r = c.delete("/api/v1/comments/", headers=auth_a)
        check("DELETE /comments/ (collection) -> 405", r, 405, verbose=v)


        r = c.get("/api/v1/movies/../../etc/passwd")
        check("Path traversal -> 404", r, 404, verbose=v)

    return _summary(v)


def _summary(verbose: bool) -> int:
    sections: dict[str, list[Result]] = {}
    for r in results:
        sections.setdefault(r.section, []).append(r)

    total_pass = 0
    total_fail = 0

    print()
    for sec_name, items in sections.items():
        print(f"{BOLD}{sec_name}{RESET}")
        for r in items:
            if r.passed:
                print(f"  {GREEN}PASS{RESET}  {r.name}")
                total_pass += 1
            else:
                print(f"  {RED}FAIL{RESET}  {r.name}   {DIM}expected {r.expected}, got {r.actual}{RESET}")
                if r.body and (verbose or not r.passed):
                    print(f"        {DIM}{r.body}{RESET}")
                total_fail += 1
        print()

    color = GREEN if total_fail == 0 else RED
    print(f"{color}{BOLD}{total_pass} passed, {total_fail} failed{RESET}")
    print()
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())