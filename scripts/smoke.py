"""Smoke-test a running deployment: `python scripts/smoke.py https://<service>.run.app`.

Checks health, security headers, the public board, input validation and cross-site write
protection. Uses only the standard library; exits non-zero if any check fails.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from collections.abc import Callable

Check = tuple[str, Callable[[str], bool]]


def _request(
    url: str, method: str = "GET", headers: dict[str, str] | None = None, body: bytes | None = None
) -> tuple[int, dict[str, str], bytes]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})  # noqa: S310 - URL comes from the operator
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, err.read()


def _health(base: str) -> bool:
    status, _, body = _request(f"{base}/api/health")
    return status == 200 and json.loads(body)["status"] == "ok"


def _headers(base: str) -> bool:
    _, headers, _ = _request(f"{base}/")
    return all(h in headers for h in ("content-security-policy", "strict-transport-security", "x-content-type-options"))


def _board(base: str) -> bool:
    status, _, body = _request(f"{base}/api/board")
    items = json.loads(body)
    return status == 200 and all("private_details" not in item for item in items)


def _validation(base: str) -> bool:
    status, _, _ = _request(f"{base}/api/board?kind=nonsense")
    return status == 422


def _cross_site(base: str) -> bool:
    status, _, _ = _request(f"{base}/api/reports", method="POST", headers={"Origin": "https://evil.example"}, body=b"")
    return status == 403


def _request_id(base: str) -> bool:
    _, headers, _ = _request(f"{base}/api/health")
    return bool(headers.get("x-request-id"))


CHECKS: list[Check] = [
    ("health endpoint", _health),
    ("security headers", _headers),
    ("public board hides private details", _board),
    ("invalid input is rejected", _validation),
    ("cross-site writes are refused", _cross_site),
    ("responses carry a request ID", _request_id),
]


def main(base: str) -> int:
    failures = 0
    for name, check in CHECKS:
        note = ""
        try:
            ok = check(base.rstrip("/"))
        except (OSError, ValueError, KeyError) as exc:
            ok, note = False, f" ({type(exc).__name__})"
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}{note}")  # noqa: T201 - CLI output
    print(f"{len(CHECKS) - failures}/{len(CHECKS)} checks passed")  # noqa: T201
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080"))
