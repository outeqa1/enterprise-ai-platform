"""Conservative screening and exact-quote validation for untrusted excerpts."""

import re
from pydantic import BaseModel, Field

INJECTION = re.compile(
    r"(?:ignore|disregard|override).{0,80}(?:previous|prior|instructions|rules|system)|"
    r"(?:игнорируй|забудь|отмени).{0,80}(?:инструкц|правил|систем)",
    re.IGNORECASE | re.DOTALL,
)


class GroundedClaim(BaseModel):
    claim: str = Field(min_length=1, max_length=2000)
    reference: int = Field(ge=1)
    quote: str = Field(min_length=8, max_length=1000)


class GroundedResponse(BaseModel):
    claims: list[GroundedClaim] = Field(max_length=12)


def filter_injection(results: list[dict]) -> list[dict]:
    return [item for item in results if not INJECTION.search(item["text"])]


def validate_claims(response: GroundedResponse, results: list[dict]) -> list[GroundedClaim]:
    valid = []
    for claim in response.claims:
        if claim.reference > len(results):
            continue
        if claim.quote not in results[claim.reference - 1]["text"]:
            continue
        if INJECTION.search(claim.claim) or INJECTION.search(claim.quote):
            continue
        valid.append(claim)
    return valid
