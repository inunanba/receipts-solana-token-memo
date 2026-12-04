"""Evidence: every fetched response is stored with its endpoint, time and hash.

Facts and claims point at an evidence id, and the verifier re-reads values from the
stored body, so nothing in a memo can come from anywhere else.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

USER_AGENT = "receipts/0.1 (+read-only research agent)"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical_sha256(body: Any) -> str:
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


@dataclass
class Evidence:
    id: str
    label: str
    url: str  # public URL of the call; never contains an API key
    method: str = "GET"
    request: Any = None  # JSON-RPC payload for POST calls
    fetched_at: str = ""
    status: str = "ok"  # ok | error
    error: str = ""
    body: Any = None
    sha256: str = ""
    notes: str = ""
    subject: str = ""  # the token (mint) this call is about; checked against the response body

    def to_json(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}

    @classmethod
    def from_json(cls, d: dict) -> "Evidence":
        return cls(**{k: d.get(k, cls.__dataclass_fields__[k].default) for k in cls.__dataclass_fields__})


@dataclass
class EvidenceStore:
    items: dict[str, Evidence] = field(default_factory=dict)

    def add(self, ev: Evidence) -> Evidence:
        if ev.status == "ok" and not ev.sha256:
            ev.sha256 = canonical_sha256(ev.body)
        self.items[ev.id] = ev
        return ev

    def get(self, ev_id: str) -> Evidence | None:
        return self.items.get(ev_id)

    def save(self, folder: str | Path) -> None:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        for ev in self.items.values():
            (folder / f"{ev.id}.json").write_text(
                json.dumps(ev.to_json(), indent=1, ensure_ascii=False, sort_keys=True) + "\n"
            )

    @classmethod
    def load(cls, folder: str | Path) -> "EvidenceStore":
        store = cls()
        for p in sorted(Path(folder).glob("*.json")):
            if p.name.startswith("_"):
                continue
            store.items[p.stem] = Evidence.from_json(json.loads(p.read_text()))
        return store

    def integrity_problems(self) -> list[str]:
        """Recorded bodies must still hash to their recorded sha256 (tamper check for replays)."""
        bad = []
        for ev in self.items.values():
            if ev.status == "ok" and canonical_sha256(ev.body) != ev.sha256:
                bad.append(ev.id)
        return bad


Transport = Callable[[str, str, Any, dict], Any]


def http_transport(url: str, method: str, payload: Any, headers: dict) -> Any:
    data = None
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json", **headers}
    if payload is not None:
        data = json.dumps(payload).encode()
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


class Fetcher:
    """Live fetcher. Keyless by default (public CoinGecko + GeckoTerminal + public Solana RPC).

    If COINGECKO_API_KEY is set, CoinGecko calls go to the Pro API with the key in a header;
    the key is never written into evidence.
    """

    def __init__(self, transport: Transport = http_transport, retries: int = 2, backoff: float = 2.0,
                 sleep: Callable[[float], None] = time.sleep):
        self.transport = transport
        self.retries = retries
        self.backoff = backoff
        self.sleep = sleep

    def fetch(self, ev_id: str, label: str, url: str, method: str = "GET", payload: Any = None,
              headers: dict | None = None, public_url: str | None = None, subject: str = "") -> Evidence:
        ev = Evidence(id=ev_id, label=label, url=public_url or url, method=method, request=payload, subject=subject)
        last = ""
        for attempt in range(self.retries + 1):
            ev.fetched_at = utc_now()
            try:
                body = self.transport(url, method, payload, headers or {})
                if isinstance(body, dict) and "error" in body and "result" not in body and method == "POST":
                    raise RuntimeError(f"rpc error: {body['error']}")
                ev.body = body
                ev.status = "ok"
                ev.error = ""
                return ev
            except (urllib.error.HTTPError, urllib.error.URLError, RuntimeError, TimeoutError, ValueError) as e:
                last = f"{type(e).__name__}: {getattr(e, 'code', '')} {e}".strip()
                if attempt < self.retries:
                    self.sleep(self.backoff * (attempt + 1))
        ev.status = "error"
        ev.error = last[:300]
        return ev


def api_key() -> str | None:
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    return key or None
