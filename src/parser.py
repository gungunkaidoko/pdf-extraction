"""
parser.py
---------
Converts a ReferralPayload into flat display-ready cards for the Streamlit UI.
Handles nested dicts/lists by flattening them with a dot-path label.
"""

from __future__ import annotations

from typing import Any

from src.schema import ReferralPayload
from src.utils import pretty_key


def result_to_cards(result: ReferralPayload) -> list[dict[str, Any]]:
    """
    Flatten the nested ReferralPayload dict into a list of card dicts.

    Each card:
      key        – dot-path key  (e.g. "newStudent.parent.email")
      label      – human label   (e.g. "New Student › Parent › Email")
      value      – display string
      is_null    – True when the value is None / empty
    """
    cards: list[dict[str, Any]] = []
    _flatten(result.raw, prefix="", cards=cards)
    return cards


def _flatten(obj: Any, prefix: str, cards: list[dict[str, Any]]) -> None:
    """Recursively walk the payload and emit a card per leaf value."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            new_prefix = f"{prefix}.{k}" if prefix else k
            _flatten(v, new_prefix, cards)
    elif isinstance(obj, list):
        if not obj:
            cards.append(_make_card(prefix, []))
        else:
            for i, item in enumerate(obj):
                _flatten(item, f"{prefix}[{i}]", cards)
    else:
        cards.append(_make_card(prefix, obj))


def _make_card(key: str, value: Any) -> dict[str, Any]:
    # Convert dot-path to readable label:  "newStudent.parent.email" → "New Student › Parent › Email"
    parts = key.replace("[", ".").replace("]", "").split(".")
    label = " › ".join(pretty_key(p) for p in parts if p)
    return {
        "key": key,
        "label": label,
        "value": _format_value(value),
        "is_null": value is None or value == [] or value == "",
    }


def _format_value(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, list):
        return "[ empty ]" if not value else str(value)
    return str(value)
