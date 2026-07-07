"""
validator.py
------------
Post-processing for the ReferralPayload dict.

Responsibilities:
- Ensure all required top-level keys exist (fill missing with null / []).
- Normalise date strings to ISO 8601.
- Coerce numeric fields to proper numbers.
- Guarantee arrays are lists, not null.
- Enforce priority enum values.

Uses regex ONLY for date format normalisation, not for field extraction.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from src.schema import ReferralPayload

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Schema skeleton — defines required keys and their default empty values
# ---------------------------------------------------------------------------

_CONTACT_DEFAULTS: dict[str, Any] = {
    "name": None, "email": None, "phone": None,
    "relationship": None, "addressLine": None, "postcode": None, "notes": None,
}

_DOCUMENT_DEFAULTS: dict[str, Any] = {
    "fileName": None, "storageKey": None, "contentType": None,
    "sizeBytes": None, "expiryDate": None, "documentGroupId": None,
}

_STUDENT_DEFAULTS: dict[str, Any] = {
    "councilId": None, "capitaId": None, "firstName": None, "middleName": None,
    "lastName": None, "preferredName": None, "dateOfBirth": None, "gender": None,
    "yearGroup": None, "riskNotes": None, "parent": dict(_CONTACT_DEFAULTS),
}

_TOP_LEVEL_DEFAULTS: dict[str, Any] = {
    "councilId": None,
    "councilReference": None,
    "councilContactId": None,
    "newStudent": dict(_STUDENT_DEFAULTS),
    "sdlId": None,
    "fundingTierId": None,
    "keySubjectId": None,
    "priority": None,
    "totalAllocatedHours": None,
    "hourlyCharges": None,
    "keyRequirements": None,
    "growthProfile": None,
    "referralNotes": None,
    "receivedAt": None,
    "deadlineReturnAt": None,
    "additionalFamilyContacts": [],
    "initialDocuments": [],
    "submitImmediately": None,
}

_VALID_PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}

# Date regexes (used only for normalisation, not extraction)
_DATE_DMY  = re.compile(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})$")
_DATE_YMD  = re.compile(r"^(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})$")


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def validate_result(result: ReferralPayload) -> ReferralPayload:
    """Validate and normalise the payload in-place, then return it."""
    d = result.raw

    # 1. Fill any missing top-level keys
    for key, default in _TOP_LEVEL_DEFAULTS.items():
        if key not in d:
            import copy
            d[key] = copy.deepcopy(default)

    # 2. Ensure newStudent exists and has all required keys
    student = d.get("newStudent") or {}
    for key, default in _STUDENT_DEFAULTS.items():
        if key not in student:
            import copy
            student[key] = copy.deepcopy(default)
    # Ensure parent exists
    parent = student.get("parent") or {}
    for key, default in _CONTACT_DEFAULTS.items():
        if key not in parent:
            parent[key] = default
    student["parent"] = parent
    d["newStudent"] = student

    # 3. Normalise date fields → full ISO 8601 datetime strings
    for date_field in ("receivedAt", "deadlineReturnAt"):
        if isinstance(d.get(date_field), str):
            d[date_field] = _normalise_datetime(d[date_field])

    if isinstance(student.get("dateOfBirth"), str):
        student["dateOfBirth"] = _normalise_date(student["dateOfBirth"])

    # 4. Coerce numeric fields
    for num_field in ("totalAllocatedHours", "hourlyCharges"):
        d[num_field] = _coerce_number(d.get(num_field))

    # 5. Enforce priority enum
    priority = d.get("priority")
    if isinstance(priority, str):
        priority_upper = priority.upper().strip()
        d["priority"] = priority_upper if priority_upper in _VALID_PRIORITIES else None

    # 6. Ensure arrays are lists
    for arr_field in ("additionalFamilyContacts", "initialDocuments"):
        if not isinstance(d.get(arr_field), list):
            d[arr_field] = []

    # 7. Fill missing keys in each contact / document entry
    for contact in d["additionalFamilyContacts"]:
        if isinstance(contact, dict):
            for k, v in _CONTACT_DEFAULTS.items():
                contact.setdefault(k, v)

    for doc in d["initialDocuments"]:
        if isinstance(doc, dict):
            for k, v in _DOCUMENT_DEFAULTS.items():
                doc.setdefault(k, v)
            # sizeBytes must be a number or null
            doc["sizeBytes"] = _coerce_number(doc.get("sizeBytes"))

    result.raw = d
    logger.debug("Validation complete.")
    return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalise_date(value: str) -> str:
    """Reformat a date string to YYYY-MM-DD where recognisable."""
    value = value.strip()
    m = _DATE_DMY.match(value)
    if m:
        day, month, year = m.group(1), m.group(2), m.group(3)
        if len(year) == 2:
            year = ("20" if int(year) < 50 else "19") + year
        return f"{year}-{month.zfill(2)}-{day.zfill(2)}"
    m = _DATE_YMD.match(value)
    if m:
        year, month, day = m.group(1), m.group(2), m.group(3)
        return f"{year}-{month.zfill(2)}-{day.zfill(2)}"
    return value  # already ISO or unrecognised — leave as-is


def _normalise_datetime(value: str) -> str:
    """
    Ensure a date/datetime string is a full ISO 8601 datetime with UTC suffix.

    - Already has a time component → just ensure Z suffix (preserves ms precision)
    - Date-only string              → normalise format then append midnight UTC

    Examples:
      "2026-03-14"                → "2026-03-14T00:00:00Z"
      "14/03/2026"                → "2026-03-14T00:00:00Z"
      "2026-03-14T10:30:00"       → "2026-03-14T10:30:00Z"
      "2026-03-14T10:30:00Z"      → "2026-03-14T10:30:00Z"   (unchanged)
      "2026-06-30T08:03:30.755Z"  → "2026-06-30T08:03:30.755Z" (ms preserved)
    """
    value = value.strip()
    # Already a full ISO datetime — just ensure Z suffix, preserving any ms
    if "T" in value:
        return value if value.endswith("Z") else value + "Z"
    # Date-only string — normalise format first, then append midnight UTC
    date_part = _normalise_date(value)
    return f"{date_part}T00:00:00Z"


def _coerce_number(value: Any) -> Any:
    """Convert a string number to int/float, leave actual numbers alone, null stays null."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        clean = value.strip().replace(",", "")
        try:
            return int(clean)
        except ValueError:
            pass
        try:
            return float(clean)
        except ValueError:
            pass
    return None
