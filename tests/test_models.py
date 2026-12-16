from dataclasses import FrozenInstanceError

import pytest

from pc_diagnostic.models import DiagnosticIssue, IssueKind, StorageVolume


def test_unknown_usage_is_distinct_from_zero():
    unknown = StorageVolume("volume_1", "NTFS")
    empty = StorageVolume("volume_2", "NTFS", 1024, 0, 1024, 0.0)
    assert unknown.used_bytes is unknown.usage_percent is None
    assert empty.used_bytes == empty.usage_percent == 0
    with pytest.raises(FrozenInstanceError):
        empty.used_bytes = 256


def test_issue_messages_are_distinct_and_do_not_interpolate_fields():
    messages = {DiagnosticIssue("private", kind).message for kind in IssueKind}
    assert len(messages) == 3
    assert all("private" not in message for message in messages)
