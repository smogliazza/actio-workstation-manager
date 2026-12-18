"""Errors and findings shared by every layer."""

from __future__ import annotations

from .domain import Finding, has_errors

__all__ = ["EXIT_BLOCKED", "EXIT_EXECUTION", "EXIT_INPUT", "Finding", "WorkstationError", "has_errors"]

EXIT_EXECUTION = 1
EXIT_INPUT = 2
EXIT_BLOCKED = 3


class WorkstationError(Exception):
    def __init__(self, code: str, message: str, exit_code: int = EXIT_INPUT) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.exit_code = exit_code
