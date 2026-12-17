"""Keep only the last completed projection for each modality, never widget text."""

from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime

from .models import Section, Snapshot, Topic


class Results:
    def __init__(self):
        self._sections: dict[Topic, Section] = {}

    def get(self, topic: Topic) -> Section | None:
        return self._sections.get(topic)

    def record(self, section: Section) -> None:
        self._sections[section.topic] = section

    def retain(self, topic: Topic, last_attempt: str = "") -> None:
        section = self.get(topic)
        if section:
            self.record(replace(section, previous=True, last_attempt=last_attempt))

    def select(self, selection: Iterable[Topic]) -> Snapshot:
        keys = frozenset(selection)
        if not keys or not keys <= self._sections.keys():
            raise ValueError("Select available results")
        return Snapshot(
            datetime.now(UTC),
            tuple(self._sections[key] for key in Topic if key in keys),
        )
