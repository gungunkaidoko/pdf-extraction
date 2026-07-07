"""
schema.py
---------
Dataclass that mirrors the exact API payload schema.
No metadata, no confidence scores — just the target contract.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ReferralPayload:
    """
    Holds the extracted referral data in the exact shape the frontend expects.
    `raw` is the plain dict returned directly by the LLM — no transformation applied.
    """
    raw: dict[str, Any]

    def to_export_dict(self) -> dict[str, Any]:
        """Return the dict as-is for JSON download / display."""
        return self.raw
