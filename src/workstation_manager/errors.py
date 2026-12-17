"""Errors and findings shared by every layer."""

from __future__ import annotations

from dataclasses import dataclass

EXIT_EXECUTION = 1
EXIT_INPUT = 2
EXIT_BLOCKED = 3


class WorkstationError(Exception):
    def __init__(self, code: str, message: str, exit_code: int = EXIT_INPUT) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.exit_code = exit_code


@dataclass(frozen=True)
class Finding:
    code: str
    message: str
    severity: str = "error"  # "error" | "warning"


def has_errors(findings: list[Finding]) -> bool:
    return any(f.severity == "error" for f in findings)
