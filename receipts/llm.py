"""Free-form rewrites are not admitted to the verified memo."""

from .verify import Claim, Verifier


def enabled() -> bool:
    return False


def polish(claim: Claim, verifier: Verifier, ask=None) -> Claim:
    """Compatibility shim. Keep the original, without contacting a model."""
    return claim
