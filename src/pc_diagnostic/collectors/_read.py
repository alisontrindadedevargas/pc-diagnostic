"""Translate expected query failures without retaining exception details."""

from collections.abc import Callable
from typing import TypeVar

import psutil

from pc_diagnostic.models import DiagnosticIssue, IssueKind

T = TypeVar("T")


def read(
    issues: list[DiagnosticIssue], field: str, query: Callable[[], T | None]
) -> T | None:
    """Use only internal field names, never paths or device identifiers."""
    try:
        value = query()
    except (PermissionError, psutil.AccessDenied):
        kind = IssueKind.ACCESS_DENIED
    except (FileNotFoundError, NotImplementedError):
        kind = IssueKind.UNAVAILABLE
    except (OSError, psutil.Error):
        kind = IssueKind.OPERATIONAL_ERROR
    else:
        if value is not None:
            return value
        kind = IssueKind.UNAVAILABLE

    issues.append(DiagnosticIssue(field, kind))
    return None
