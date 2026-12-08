"""Conservative screening and exact-quote validation for untrusted excerpts."""

import re
from difflib import SequenceMatcher
from pydantic import BaseModel, Field

INJECTION = re.compile(
    r"(?:ignore|disregard|override).{0,80}(?:previous|prior|instructions|rules|system)|"
    r"(?:игнорируй|забудь|отмени).{0,80}(?:инструкц|правил|систем)",
    re.IGNORECASE | re.DOTALL,
)


class Evidence(BaseModel):
    reference: int = Field(ge=1)
    quote: str = Field(min_length=8, max_length=1000)


class GroundedClaim(Evidence):
    claim: str = Field(min_length=1, max_length=2000)
    corroboration: list[Evidence] = Field(default_factory=list, max_length=19)


class GroundedResponse(BaseModel):
    claims: list[GroundedClaim] = Field(max_length=12)


def filter_injection(results: list[dict]) -> list[dict]:
    return [item for item in results if not INJECTION.search(item["text"])]


def numeric_values(value: str) -> set[str]:
    """Extract normalized digit sequences without merging separate numbers."""
    return {re.sub(r"[\s,\u00a0\u202f]", "", item) for item in
            re.findall(r"(?<!\w)\d+(?:[ ,\u00a0\u202f]\d{3})*(?:[.,]\d+)?", value)}


def validate_claims(response: GroundedResponse, results: list[dict], question: str = "") -> list[GroundedClaim]:
    valid = []
    for statement in response.claims:
        for evidence in [statement, *statement.corroboration]:
            claim = GroundedClaim(claim=statement.claim, reference=evidence.reference, quote=evidence.quote)
            if supported(claim, results, question):
                valid.append(claim)
    return valid


def supported(claim: GroundedClaim, results: list[dict], question: str) -> bool:
    if claim.reference > len(results):
        return False
    if claim.quote not in results[claim.reference - 1]["text"]:
        return False
    normalized_claim = " ".join(claim.claim.casefold().rstrip("?.!").split())
    normalized_question = " ".join(question.casefold().rstrip("?.!").split())
    if normalized_question and normalized_claim == normalized_question:
        return False
    if not numeric_values(claim.claim).issubset(numeric_values(claim.quote)):
        return False
    if INJECTION.search(claim.claim) or INJECTION.search(claim.quote):
        return False
    return True


def comparison_text(value: str) -> str:
    """Use consistent thousands separators and currency wording for similarity only."""
    value = re.sub(r"(?<=\d)[ ,\u00a0\u202f](?=\d{3}(?!\d))", "", value.casefold())
    for canonical, pattern in (
        ("usd", r"\bus dollars?\b|\bdollars?\b|\bдоллар\w*(?: сша)?\b|\$"),
        ("eur", r"\beuros?\b|\bевро\b|€"),
        ("gbp", r"\bpounds? sterling\b|£"),
    ):
        value = re.sub(pattern, f" {canonical} ", value)
        value = re.sub(rf"\b({canonical})\s+(\d+(?:\.\d+)?)\b", r"\2 \1", value)
    return " ".join(value.split())


def group_claims(claims: list[GroundedClaim], similarities: list[list[float]], threshold: float = 0.95) -> list[list[GroundedClaim]]:
    """Merge only very similar claims with identical numeric and polarity markers."""
    groups: list[list[int]] = []
    negation = re.compile(r"\b(?:not|no|never|without|не|нет|без|никогда)\b", re.IGNORECASE)
    markers = re.compile(r"\b(?:usd|eur|gbp|dollars?|euros?|days?|hours?|months?|years?|before|after|above|below|unless|if|доллар\w*|евро|дн\w*|час\w*|месяц\w*|год\w*|до|после|свыше|если)\b|[$€£]", re.IGNORECASE)
    def marker_set(value: str) -> set[str]:
        equivalents = {'usd': 'usd', 'dollar': 'usd', 'dollars': 'usd', '$': 'usd',
                       'eur': 'eur', 'euro': 'eur', 'euros': 'eur', '€': 'eur'}
        return {equivalents.get(part.casefold(), part.casefold()) for part in markers.findall(comparison_text(value))}
    for i, claim in enumerate(claims):
        for group in groups:
            # Complete-link comparison prevents unrelated claims merging transitively.
            if all((claim.claim == claims[j].claim or similarities[i][j] >= threshold)
                   and numeric_values(claim.claim) == numeric_values(claims[j].claim)
                   and bool(negation.search(claim.claim)) == bool(negation.search(claims[j].claim))
                   and marker_set(claim.claim) == marker_set(claims[j].claim)
                   for j in group):
                group.append(i)
                break
        else:
            groups.append([i])
    return [[claims[index] for index in group] for group in groups]


def possible_numeric_conflicts(claims: list[GroundedClaim]) -> list[tuple[int, int]]:
    """Flag nearly identical source quotes whose numeric values differ."""
    conflicts = []
    for i, first in enumerate(claims):
        for second in claims[i + 1:]:
            left, right = numeric_values(first.quote), numeric_values(second.quote)
            if not left or not right or left == right or first.reference == second.reference:
                continue
            def normalize(value: str) -> str:
                return re.sub(r"\d+(?:[ ,\u00a0\u202f]\d{3})*(?:[.,]\d+)?", "#", value.casefold())
            if SequenceMatcher(None, normalize(first.quote), normalize(second.quote)).ratio() >= 0.9:
                conflicts.append((first.reference, second.reference))
    return conflicts


def filter_irrelevant_claims(claims: list[GroundedClaim], similarities: list[float], threshold: float = 0.35) -> list[GroundedClaim]:
    """Drop answer claims semantically unrelated to the user's question."""
    return [claim for claim, score in zip(claims, similarities) if score >= threshold]
