"""Structured errors shared by backend and server."""
from __future__ import annotations


class MuseScoreError(Exception):
    """Error with a stable machine-readable ``code`` (see docs/CONTRACTS.md)."""

    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, **({"details": self.details} if self.details else {})}
