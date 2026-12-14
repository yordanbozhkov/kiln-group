"""Accounts (quanta_api/accounts.py): OpenID Connect sign-in against a fake provider in this process, server-side
sessions, CSRF, the adult confirmation, and one user never seeing another's work."""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import sqlite3
import time
import urllib.parse

import pytest
from fastapi.testclient import TestClient

from conftest import TOKEN, make_settings
from quanta_api import accounts
from quanta_api.accounts import OidcClient, OidcConfig, SignInError
from quanta_api.app import create_app

ISSUER = "https://id.example.test"
CONFIG = OidcConfig(issuer=ISSUER, client_id="kiln-test", client_secret="s3cret-for-tests",
                    redirect_uri="https://testserver/auth/callback", after_login_url="https://testserver/")


def b64(value: dict | bytes) -> str:
    raw = value if isinstance(value, bytes) else json.dumps(value).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class FakeProvider:
    """Plays the provider: discovery, an authorization step (done by the test), and a token endpoint that checks the
    client secret, the redirect address and the PKCE verifier as a real provider does."""

    def __init__(self):
        self.codes: dict[str, dict] = {}
        self.claims_override: dict = {}
        self.header = {"alg": "RS256", "kid": "test"}

    def authorize(self, location: str, subject: str) -> dict:
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(location).query))
        assert location.startswith(ISSUER + "/authorize?")
        assert query["response_type"] == "code" and query["scope"] == "openid" and query["code_challenge_method"] == "S256"
        assert query["client_id"] == CONFIG.client_id and query["redirect_uri"] == CONFIG.redirect_uri
        code = secrets.token_urlsafe(16)
        self.codes[code] = {"subject": subject, "nonce": query["nonce"], "challenge": query["code_challenge"]}
        return {"code": code, "state": query["state"]}

    def fetch(self, url: str, data: dict | None = None, auth: tuple[str, str] | None = None) -> dict:
        if url == ISSUER + "/.well-known/openid-configuration":
            return {"issuer": ISSUER, "authorization_endpoint": ISSUER + "/authorize", "token_endpoint": ISSUER + "/token",
                    "code_challenge_methods_supported": ["S256"]}
        assert url == ISSUER + "/token" and data is not None
        if auth != (CONFIG.client_id, CONFIG.client_secret):
            raise SignInError("sign_in.provider", "HTTP 401")
        grant = self.codes.pop(data["code"], None)       # a code works once
        challenge = b64(hashlib.sha256(data["code_verifier"].encode()).digest())
        if grant is None or data["redirect_uri"] != CONFIG.redirect_uri or challenge != grant["challenge"]:
            raise SignInError("sign_in.provider", "HTTP 400, invalid_grant")
        now = int(time.time())
        claims = {"iss": ISSUER, "sub": grant["subject"], "aud": CONFIG.client_id, "exp": now + 300, "iat": now,
                  "nonce": grant["nonce"]}
        claims.update(self.claims_override)
        return {"access_token": "unused", "token_type": "Bearer",
                "id_token": "%s.%s.%s" % (b64(self.header), b64(claims), b64(b"signature-not-checked"))}


@pytest.fixture()
def provider():
    return FakeProvider()


@pytest.fixture()
def settings(tmp_path):
    return make_settings(tmp_path, auth="oidc", oidc=CONFIG)


def client_for(settings, provider) -> TestClient:
    return TestClient(create_app(settings, oidc=OidcClient(CONFIG, fetch=provider.fetch)), base_url="https://testserver")


def sign_in(client: TestClient, provider: FakeProvider, subject: str = "person-1"):
    start = client.get("/auth/login", follow_redirects=False)
    assert start.status_code == 302, start.text
    back = provider.authorize(start.headers["location"], subject)
    return client.get("/auth/callback", params=back, follow_redirects=False)


def csrf(client: TestClient) -> dict:
    return {accounts.CSRF_HEADER: client.get("/auth/me").json()["csrf_token"]}


def adult(client: TestClient, provider: FakeProvider, subject: str = "person-1") -> dict:
    assert sign_in(client, provider, subject).status_code == 303
    headers = csrf(client)
    assert client.post("/auth/confirm-adult", json={"confirm_18_or_older": True}, headers=headers).status_code == 200
    return headers


def test_sign_in_makes_an_account_that_can_do_nothing_until_the_adult_confirmation(settings, provider):
    with client_for(settings, provider) as client:
        done = sign_in(client, provider)
        assert done.status_code == 303 and done.headers["location"] == CONFIG.after_login_url
        set_cookie = done.headers.get_list("set-cookie")
        session = next(c for c in set_cookie if c.startswith(accounts.SESSION_COOKIE + "="))
        for flag in ("HttpOnly", "Secure", "Path=/", "SameSite=lax"):
            assert flag.lower() in session.lower(), (flag, session)
        assert "domain=" not in session.lower()

        me = client.get("/auth/me").json()
        assert me["status"] == "pending_age" and me["adult_confirmed"] is False
        refused = client.get("/projects")
        assert refused.status_code == 403 and refused.json()["code"] == "account.adult_unconfirmed"

        headers = csrf(client)
        assert client.post("/auth/confirm-adult", json={"confirm_18_or_older": False}, headers=headers).status_code == 400
        assert client.post("/auth/confirm-adult", json={}, headers=headers).status_code == 400
        assert client.post("/auth/confirm-adult", json={"confirm_18_or_older": True, "birth_date": "2000-01-01"},
                           headers=headers).json()["code"] == "request.unknown_field"
        confirmed = client.post("/auth/confirm-adult", json={"confirm_18_or_older": True}, headers=headers)
        assert confirmed.status_code == 200 and confirmed.json()["adult_confirmed"] is True
        assert client.get("/projects").status_code == 200
        made = client.post("/projects", json={"template_id": "forest-survival"}, headers={**headers, "Idempotency-Key": "acct-key-0001"})
        assert made.status_code == 201, made.text


def test_a_change_needs_the_sessions_csrf_token(settings, provider):
    with client_for(settings, provider) as client:
        headers = adult(client, provider)
        body = {"template_id": "forest-survival"}
        missing = client.post("/projects", json=body, headers={"Idempotency-Key": "acct-key-0002"})
        assert missing.status_code == 403 and missing.json()["code"] == "forbidden.csrf"
        wrong = client.post("/projects", json=body, headers={accounts.CSRF_HEADER: "x" * 43, "Idempotency-Key": "acct-key-0003"})
        assert wrong.status_code == 403
        assert client.post("/projects", json=body, headers={**headers, "Idempotency-Key": "acct-key-0004"}).status_code == 201


def test_without_a_session_nothing_but_sign_in_and_health_answers(settings, provider):
    with client_for(settings, provider) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/projects").status_code == 401
        assert client.get("/auth/me").status_code == 401
        # The local build's bearer token means nothing once accounts are on.
        assert client.get("/projects", headers={"Authorization": "Bearer " + TOKEN}).status_code == 401
        client.cookies.set(accounts.SESSION_COOKIE, "made-up-session-value-0123456789", domain="testserver")
        assert client.get("/projects").status_code == 401


def test_two_people_never_see_each_others_work(settings, provider):
    with client_for(settings, provider) as first, client_for(settings, provider) as second:
        h1 = adult(first, provider, "person-1")
        h2 = adult(second, provider, "person-2")
        assert first.get("/auth/me").json()["user_id"] != second.get("/auth/me").json()["user_id"]
        project = first.post("/projects", json={"template_id": "forest-survival"}, headers={**h1, "Idempotency-Key": "acct-key-0005"}).json()
        assert second.get("/projects/%s" % project["id"]).status_code == 404
        assert second.get("/projects").json()["projects"] == []
        assert second.post("/projects/%s/director" % project["id"], json={"text": "make it dusk"}, headers=h2).status_code == 404
        # Signing in again as the same person reaches the same account and work.
        again = TestClient(first.app, base_url="https://testserver")
        adult(again, provider, "person-1")
        assert [p["id"] for p in again.get("/projects").json()["projects"]] == [project["id"]]


def test_sign_out_ends_the_session_for_good(settings, provider):
    with client_for(settings, provider) as client:
        headers = adult(client, provider)
        stolen = client.cookies.get(accounts.SESSION_COOKIE)
        assert client.post("/auth/logout", headers=headers).json() == {"signed_out": True}
        client.cookies.set(accounts.SESSION_COOKIE, stolen, domain="testserver")
        assert client.get("/projects").status_code == 401


def test_session_ids_and_sign_in_states_are_stored_only_as_hashes(settings, provider):
    with client_for(settings, provider) as client:
        adult(client, provider)
        raw = client.cookies.get(accounts.SESSION_COOKIE)
    db = sqlite3.connect(str(settings.db_path))
    try:
        rows = [r[0] for r in db.execute("SELECT id_hash FROM sessions")]
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        user_columns = {r[1] for r in db.execute("PRAGMA table_info(users)")}
    finally:
        db.close()
    assert rows == [hashlib.sha256(raw.encode()).hexdigest()]
    assert user_columns == {"id", "status", "created_at", "adult_confirmed_at"}      # no e-mail, name, password or birth date
    assert {"users", "identities", "sessions", "sign_ins"} <= tables


def test_a_callback_that_did_not_start_in_this_browser_or_is_replayed_is_refused(settings, provider):
    with client_for(settings, provider) as client, client_for(settings, provider) as attacker:
        start = attacker.get("/auth/login", follow_redirects=False)
        back = provider.authorize(start.headers["location"], "attacker")
        # Login CSRF: the attacker's code and state, delivered to someone else's browser.
        refused = client.get("/auth/callback", params=back, follow_redirects=False)
        assert refused.status_code == 400 and refused.json()["code"] == "sign_in.state"
        assert attacker.get("/auth/callback", params=back, follow_redirects=False).status_code == 303
        replay = attacker.get("/auth/callback", params=back, follow_redirects=False)
        assert replay.status_code == 400
        denied = client.get("/auth/callback", params={"error": "access_denied"}, follow_redirects=False)
        assert denied.status_code == 400 and denied.json()["code"] == "sign_in.denied"


@pytest.mark.parametrize("override, header, failed", [
    ({"iss": "https://elsewhere.example.test"}, None, "issuer"),
    ({"aud": "someone-else"}, None, "audience"),
    ({"aud": ["kiln-test", "other"]}, None, "authorized party"),
    ({"exp": 1000}, None, "expiry"),
    ({"iat": int(time.time()) + 3600}, None, "issue time"),
    ({"nonce": "not-the-nonce"}, None, "nonce"),
    ({"sub": ""}, None, "subject"),
    ({}, {"alg": "none"}, "unsigned"),
])
def test_an_id_token_that_fails_a_check_does_not_sign_anyone_in(settings, provider, override, header, failed):
    provider.claims_override = override
    if header:
        provider.header = header
    with client_for(settings, provider) as client:
        done = sign_in(client, provider)
        assert done.status_code == 400 and done.json()["code"] == "sign_in.token"
        assert failed in done.json()["message"]
        assert client.get("/auth/me").status_code == 401


def test_the_provider_must_be_https_and_name_itself():
    with pytest.raises(RuntimeError, match="https"):
        OidcConfig(issuer="http://id.example.test", client_id="a", client_secret="b",
                   redirect_uri="https://k.example.test/auth/callback", after_login_url="https://k.example.test/")
    OidcConfig(issuer="http://127.0.0.1:9000", client_id="a", client_secret="b",           # a local test provider
               redirect_uri="http://127.0.0.1:8765/auth/callback", after_login_url="http://127.0.0.1:3000/")
    with pytest.raises(RuntimeError, match="client_secret"):
        OidcConfig(issuer=ISSUER, client_id="a", client_secret="", redirect_uri=CONFIG.redirect_uri, after_login_url="https://t/")
    lying = FakeProvider()
    real_fetch = lying.fetch
    lying.fetch = lambda url, **kw: {**real_fetch(url, **kw), "issuer": "https://other.example.test"}
    with pytest.raises(SignInError, match="different issuer"):
        OidcClient(CONFIG, fetch=lying.fetch).discovery()


def test_accounts_stay_off_in_the_local_build(tmp_path):
    with TestClient(create_app(make_settings(tmp_path))) as client:
        assert client.get("/auth/login", follow_redirects=False).status_code == 401
        missing = client.get("/auth/me", headers={"Authorization": "Bearer " + TOKEN})
        assert missing.status_code == 404
    with pytest.raises(RuntimeError, match="QUANTA_OIDC"):
        make_settings(tmp_path, auth="oidc")
