"""Accounts: sign-in with OpenID Connect, server-side sessions, and the adult confirmation (docs/kiln/HOSTING_FOUNDATIONS.md,
step 1 "Identity").

Off by default. The local build keeps its per-run bearer token (one owner on one computer); `Settings.auth = "oidc"`
switches the API to accounts. Kiln stores no passwords and asks the provider only for the `openid` scope: a person is
known by the provider's issuer and subject, and nothing else about them is kept.

The flow is the authorization code flow with PKCE (S256), a `state` bound to the browser by a short-lived cookie, and a
`nonce` checked in the ID token. The ID token is received directly from the provider's token endpoint over TLS, which
OpenID Connect Core 1.0 section 3.1.3.7 (6) accepts in place of checking its signature; its issuer, audience, expiry,
issue time and nonce are still checked. Only an `https` provider is accepted, except on this computer's loopback
address (for a local test provider).

Owner decision (2026-12-14): accounts are for adults (18 and over) to start with. A new account can do nothing until
its holder confirms they are 18 or older; only the time of that confirmation is stored, not a birth date.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

SESSION_COOKIE = "__Host-kiln_session"
LOGIN_COOKIE = "__Host-kiln_login"
CSRF_HEADER = "x-kiln-csrf"
SESSION_SECONDS = 7 * 24 * 3600       # a session ends a week after sign-in, whatever happens in between
LOGIN_SECONDS = 600                   # a sign-in must come back from the provider within ten minutes
CLOCK_SKEW_SECONDS = 120
HTTP_TIMEOUT_SECONDS = 10
MAX_PROVIDER_RESPONSE_BYTES = 256 * 1024
USER_STATUSES = ("pending_age", "active")


class SignInError(Exception):
    """A sign-in that must not succeed. `code` is stable; `message` is for people."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


@dataclass(frozen=True)
class OidcConfig:
    issuer: str                 # exactly as the provider states it in its discovery document
    client_id: str
    client_secret: str          # from the environment only; never logged, never stored in the database
    redirect_uri: str           # this API's /auth/callback, as registered with the provider
    after_login_url: str        # where the browser goes once signed in (the web app)

    def __post_init__(self) -> None:
        for name in ("issuer", "client_id", "client_secret", "redirect_uri", "after_login_url"):
            if not getattr(self, name):
                raise RuntimeError("OpenID Connect sign-in needs %s" % name)
        for name in ("issuer", "redirect_uri", "after_login_url"):
            if not secure_url(getattr(self, name)):
                raise RuntimeError("%s must be an https address (http only on this computer's loopback address): %s"
                                   % (name, getattr(self, name)))


def secure_url(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "https" and parts.hostname:
        return True
    return parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1")


def token_hash(raw: str) -> str:
    """Session ids and login states are stored only as hashes: a copy of the database cannot be used to sign in."""
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def new_secret() -> str:
    return secrets.token_urlsafe(32)


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _b64json(part: str) -> dict:
    padded = part + "=" * (-len(part) % 4)
    value = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    if not isinstance(value, dict):
        raise ValueError("not an object")
    return value


def _http(url: str, data: dict | None = None, auth: tuple[str, str] | None = None) -> dict:
    """GET (or POST a form to) a provider address and return its JSON object. Redirects are not followed."""
    body = urllib.parse.urlencode(data).encode("ascii") if data is not None else None
    request = urllib.request.Request(url, data=body, method="POST" if body is not None else "GET")
    request.add_header("Accept", "application/json")
    if body is not None:
        request.add_header("Content-Type", "application/x-www-form-urlencoded")
    if auth is not None:
        # client_secret_basic: both parts are form-encoded first (RFC 6749 section 2.3.1).
        pair = "%s:%s" % (urllib.parse.quote(auth[0], safe=""), urllib.parse.quote(auth[1], safe=""))
        request.add_header("Authorization", "Basic " + base64.b64encode(pair.encode("utf-8")).decode("ascii"))

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            raw = response.read(MAX_PROVIDER_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raw = exc.read(MAX_PROVIDER_RESPONSE_BYTES + 1)
        try:
            detail = json.loads(raw).get("error", "")
        except ValueError:
            detail = ""
        raise SignInError("sign_in.provider", "The sign-in provider refused the request (HTTP %d%s)."
                          % (exc.code, ", " + str(detail)[:60] if detail else "")) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SignInError("sign_in.unreachable", "The sign-in provider could not be reached (%s)." % type(exc).__name__) from None
    if len(raw) > MAX_PROVIDER_RESPONSE_BYTES:
        raise SignInError("sign_in.provider", "The sign-in provider sent an answer that is too large.")
    try:
        value = json.loads(raw)
    except ValueError:
        raise SignInError("sign_in.provider", "The sign-in provider did not answer with JSON.") from None
    if not isinstance(value, dict):
        raise SignInError("sign_in.provider", "The sign-in provider did not answer with a JSON object.")
    return value


class OidcClient:
    """The relying-party side of OpenID Connect. `fetch` is replaced in tests by a fake provider."""

    def __init__(self, config: OidcConfig, fetch: Callable[..., dict] = _http, clock: Callable[[], float] = time.time):
        self.config, self.fetch, self.clock = config, fetch, clock
        self._discovery: dict | None = None

    def discovery(self) -> dict:
        if self._discovery is None:
            doc = self.fetch(self.config.issuer.rstrip("/") + "/.well-known/openid-configuration")
            if doc.get("issuer") != self.config.issuer:
                raise SignInError("sign_in.provider", "The provider's discovery document names a different issuer.")
            for key in ("authorization_endpoint", "token_endpoint"):
                if not isinstance(doc.get(key), str) or not secure_url(doc[key]):
                    raise SignInError("sign_in.provider", "The provider's %s is missing or not https." % key)
            methods = doc.get("code_challenge_methods_supported")
            if isinstance(methods, list) and "S256" not in methods:
                raise SignInError("sign_in.provider", "The provider does not support PKCE with S256.")
            self._discovery = doc
        return self._discovery

    def authorization_url(self, state: str, nonce: str, verifier: str) -> str:
        endpoint = self.discovery()["authorization_endpoint"]
        query = urllib.parse.urlencode({
            "response_type": "code", "client_id": self.config.client_id, "redirect_uri": self.config.redirect_uri,
            "scope": "openid", "state": state, "nonce": nonce,
            "code_challenge": pkce_challenge(verifier), "code_challenge_method": "S256"})
        return endpoint + ("&" if "?" in endpoint else "?") + query

    def exchange(self, code: str, verifier: str, nonce: str) -> dict:
        """Trades the code for tokens and returns the checked ID token claims."""
        tokens = self.fetch(self.discovery()["token_endpoint"],
                            data={"grant_type": "authorization_code", "code": code, "redirect_uri": self.config.redirect_uri,
                                  "code_verifier": verifier},
                            auth=(self.config.client_id, self.config.client_secret))
        id_token = tokens.get("id_token")
        if not isinstance(id_token, str):
            raise SignInError("sign_in.token", "The provider's answer has no ID token.")
        return self.check_id_token(id_token, nonce)

    def check_id_token(self, id_token: str, nonce: str) -> dict:
        parts = id_token.split(".")
        if len(parts) != 3:
            raise SignInError("sign_in.token", "The ID token is not a JWT.")
        try:
            header, claims = _b64json(parts[0]), _b64json(parts[1])
        except (ValueError, UnicodeDecodeError):
            raise SignInError("sign_in.token", "The ID token cannot be read.") from None
        if str(header.get("alg", "")).lower() in ("", "none"):
            raise SignInError("sign_in.token", "The ID token is unsigned.")
        now = self.clock()
        audience = claims.get("aud")
        audiences = audience if isinstance(audience, list) else [audience]
        problems = []
        if claims.get("iss") != self.config.issuer:
            problems.append("issuer")
        if self.config.client_id not in audiences:
            problems.append("audience")
        if len(audiences) > 1 and claims.get("azp") != self.config.client_id:
            problems.append("authorized party")
        if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] < now - CLOCK_SKEW_SECONDS:
            problems.append("expiry")
        if not isinstance(claims.get("iat"), (int, float)) or claims["iat"] > now + CLOCK_SKEW_SECONDS:
            problems.append("issue time")
        if not isinstance(claims.get("nonce"), str) or not secrets.compare_digest(claims["nonce"], nonce):
            problems.append("nonce")
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject or len(subject) > 255:
            problems.append("subject")
        if problems:
            raise SignInError("sign_in.token", "The ID token failed these checks: %s." % ", ".join(problems))
        return claims
