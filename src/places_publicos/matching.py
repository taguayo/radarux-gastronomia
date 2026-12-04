import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFKD", value)
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    lowered = without_accents.lower()
    return re.sub(r"[^a-z0-9]+", " ", lowered).strip()


def street_number(value: str | None) -> str:
    if not value:
        return ""
    match = re.search(r"\b\d{1,6}\b", value)
    return match.group(0) if match else ""


def similarity(left: str | None, right: str | None) -> float:
    return SequenceMatcher(None, normalize_text(left), normalize_text(right)).ratio()


def hospital_candidate_score(hospital: dict[str, str], place: dict[str, Any]) -> int:
    display_name = (place.get("displayName") or {}).get("text", "")
    formatted_address = place.get("formattedAddress", "")
    business_status = place.get("businessStatus", "")
    types = place.get("types") or []

    name_score = round(similarity(hospital["nombre_minsal"], display_name) * 35)
    address_score = round(similarity(hospital["direccion"], formatted_address) * 25)
    commune_score = 15 if normalize_text(hospital["comuna"]) in normalize_text(formatted_address) else 0
    number_score = 15 if street_number(hospital["direccion"]) == street_number(formatted_address) else 0
    type_score = 5 if "hospital" in types else 0
    status_score = 5 if business_status != "CLOSED_PERMANENTLY" else 0

    return min(100, name_score + address_score + commune_score + number_score + type_score + status_score)


def review_count_boost(user_rating_count: int, competing_counts: list[int]) -> int:
    if user_rating_count <= 0:
        return 0

    other_counts = [count for count in competing_counts if count != user_rating_count]
    strongest_other = max(other_counts, default=0)

    if strongest_other == 0 and user_rating_count >= 20:
        return 15
    if strongest_other > 0 and user_rating_count > strongest_other * 2:
        return 20
    return 0


def suggested_match_status(score: int) -> str:
    if score >= 85:
        return "verified_candidate"
    if score >= 60:
        return "needs_review"
    return "low_confidence"
