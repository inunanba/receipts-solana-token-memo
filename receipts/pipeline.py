"""Collect (or replay) evidence -> draft claims -> verify -> memo."""
from __future__ import annotations

import copy
from dataclasses import dataclass

from .evidence import Evidence, EvidenceStore, utc_now
from .facts import Resolver
from .policy import DEFAULT_POLICY
from .verify import Claim, Result, Verifier
from . import drafter


@dataclass
class Memo:
    mint: str
    store: EvidenceStore
    resolver: Resolver
    results: list[Result]

    @property
    def kept(self) -> list[Result]:
        return [r for r in self.results if r.verified]

    @property
    def removed(self) -> list[Result]:
        return [r for r in self.results if r.status == "REMOVED"]

    @property
    def held(self) -> list[Result]:
        return [r for r in self.results if r.status == "UNVERIFIED"]

    def counts(self) -> dict:
        kept = self.kept
        flags = [r for r in kept if r.claim.kind == "flag"]
        return {
            "claims": len(self.results),
            "verified": len(kept),
            "removed": len(self.removed),
            "held": len(self.held),
            "not_checkable": sum(1 for r in self.removed if all(c == "SOURCE_UNAVAILABLE" for c, _ in r.reasons)),
            "numbers_bound": sum(len(r.bindings) for r in kept),
            "flags_high": sum(1 for r in flags if r.claim.severity == "HIGH"),
            "flags_medium": sum(1 for r in flags if r.claim.severity == "MEDIUM"),
        }


def attach_policy(store: EvidenceStore, policy: dict) -> None:
    if "policy" not in store.items:
        store.add(Evidence(id="policy", label="Red-flag rules used by Receipts", url="receipts/policy.py",
                           fetched_at=utc_now(), body=copy.deepcopy(policy)))


def analyze(mint: str, store: EvidenceStore, policy: dict | None = None,
            extra_claims: list[Claim] | None = None) -> Memo:
    if policy is not None:
        pol = copy.deepcopy(policy)
    elif store.get("policy") is not None:
        pol = copy.deepcopy(store.get("policy").body)
    else:
        pol = copy.deepcopy(DEFAULT_POLICY)
    attach_policy(store, pol)
    resolver = Resolver(store, store.get("policy").body, mint)
    verifier = Verifier(resolver, max_spread_minutes=float(resolver.policy.get("max_spread_minutes", 60)))
    # Trust the route, not a Claim field (an external caller controls its Claim).
    # The trusted drafter is called here against this same resolver and snapshot.
    generated = verifier.check_all(drafter.draft(resolver))
    outside = [verifier.check_free_text(claim) for claim in (extra_claims or ())]
    return Memo(mint, store, resolver, generated + outside)
