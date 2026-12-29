"""Lineage assistant: answers 'where does this field come from?' from the catalogue and lineage records.

A plain rule-based loop (no model in the core path, no LangGraph): parse the question to a catalogue
field -> check the caller may see it -> read lineage -> answer with the catalogue entry cited.
It never returns field values, only paths, so it cannot widen access.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.llm import parse_question
from app.store import Store
from app.tools import PII_ROLES, RESTRICTED_FIELDS, authorize


@dataclass
class LineageAnswer:
    answer: str
    citations: list[str]
    path: list[str] = field(default_factory=list)
    handoff: bool = False
    trace: list[str] = field(default_factory=list)


class LineageAssistant:
    def __init__(self, store: Store) -> None:
        self._store = store

    def answer(self, role: str, question: str) -> LineageAnswer:
        authorize(role, "lineage")
        trace: list[str] = []
        name = parse_question(question)
        trace.append(f"field:{name or 'none'}")
        if name is None:
            return LineageAnswer("No catalogue field matches this question. A data steward will follow up.",
                                 [], handoff=True, trace=trace + ["handoff"])
        entry = next(e for e in self._store.list("catalogue") if e["field"] == name)
        if name in RESTRICTED_FIELDS and role not in PII_ROLES:
            trace.append("restricted:hidden")
            return LineageAnswer(f"{name} is a restricted field, so its lineage is not shown to this role. "
                                 f"Catalogue entry: {entry['id']}.", [entry["id"]], trace=trace)
        records = [r for r in self._store.list("lineage") if entry["id"] in r["catalogue_ids"]]
        trace.append(f"lineage_records:{len(records)}")
        if not records:
            return LineageAnswer(f"{name} is catalogued in {entry['id']} but no records have been ingested yet.",
                                 [entry["id"]], trace=trace)
        first = records[0]
        return LineageAnswer(
            f"{name} comes from {first['source_id']}: {' -> '.join(first['path'])}. Catalogue entry: {entry['id']}.",
            [entry["id"]], path=first["path"], trace=trace,
        )
