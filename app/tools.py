"""Tools for the agent data layer. Shared by the REST API, the MCP server and the lineage assistant.

Zones: raw (as received) -> curated (typed, normalised) -> context (fields agents may read, each with a
source ID and a lineage record). Restricted columns are hidden from roles without PII clearance.
Writes happen only through explicit calls (approve_source, run_pipeline), never from model text.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.store import Store

RESTRICTED_FIELDS = {"customer_dob", "customer_email"}
PII_ROLES = {"data-steward", "data-engineer"}
ROLE_ACTIONS = {
    "data-steward": {"approve_source", "run_pipeline", "read_context", "lineage", "catalogue", "read_sources"},
    "data-engineer": {"run_pipeline", "read_context", "lineage", "catalogue", "read_sources"},
    "agent-developer": {"read_context", "lineage", "catalogue", "read_sources"},
}

# Which row columns become which context fields, per source.
CONTEXT_FIELDS = {
    "SRC-POLICY": {"policy_premium": "premium", "policy_status": "status", "region": "region"},
    "SRC-CLAIMS": {"claim_amount": "amount", "claim_status": "status"},
    "SRC-CUSTOMER": {"customer_segment": "segment", "customer_tenure_years": "tenure_years",
                     "customer_dob": "dob", "customer_email": "email"},
}
SUBJECT_COLUMN = {"SRC-POLICY": "customer_id", "SRC-CLAIMS": "customer_id", "SRC-CUSTOMER": "customer_id"}


def authorize(role: str | None, action: str) -> None:
    """Deny by default: unknown roles and actions not granted to the role raise PermissionError."""
    if not role or action not in ROLE_ACTIONS.get(role, set()):
        raise PermissionError(f"role {role!r} may not {action}")


def list_sources(store: Store) -> list[dict[str, Any]]:
    return sorted(store.list("source"), key=lambda s: s["id"])


def approve_source(store: Store, role: str, source_id: str) -> dict[str, Any] | None:
    """Explicit steward action. The pipeline ingests only approved sources."""
    authorize(role, "approve_source")
    source = store.get("source", source_id)
    if source is None:
        return None
    source["approved"] = True
    source["steward"] = role
    return store.put("source", source)


def run_pipeline(store: Store, role: str, now: datetime) -> dict[str, Any]:
    """Ingest every approved source into raw, curated and context zones. Idempotent: ids are deterministic."""
    authorize(role, "run_pipeline")
    stamp = now.isoformat()
    ingested, skipped = 0, []
    for source in list_sources(store):
        if not source["approved"]:
            skipped.append(source["id"])  # unapproved sources are never ingested
            continue
        bundle = store.get("raw_bundle", source["id"]) or {"rows": []}
        for i, row in enumerate(bundle["rows"]):
            sid = source["id"]
            raw_id, cur_id, ctx_id = f"raw:{sid}:{i}", f"cur:{sid}:{i}", f"ctx:{sid}:{i}"
            store.put("raw", {"id": raw_id, "source_id": sid, "row": row, "ingested_at": stamp})
            curated = {k: (v.strip().lower() if isinstance(v, str) and k not in ("email", "dob") else v) for k, v in row.items()}
            store.put("curated", {"id": cur_id, "source_id": sid, "row": curated, "ingested_at": stamp})
            fields = {name: row[col] for name, col in CONTEXT_FIELDS[sid].items() if col in row}
            store.put("context", {
                "id": ctx_id, "source_id": sid, "subject_id": row[SUBJECT_COLUMN[sid]], "fields": fields,
                "ingested_at": stamp,
            })
            cat_ids = [c["id"] for c in store.list("catalogue") if c["source_id"] == sid and c["field"] in fields]
            store.put("lineage", {"id": f"lin:{ctx_id}", "context_id": ctx_id, "source_id": sid,
                                  "path": [sid, raw_id, cur_id, ctx_id], "catalogue_ids": cat_ids})
            ingested += 1
    return {"ingested": ingested, "skipped": skipped, "ran_at": stamp}


def _mask(fields: dict[str, Any], role: str) -> dict[str, Any]:
    if role in PII_ROLES:
        return dict(fields)
    return {k: ("[restricted]" if k in RESTRICTED_FIELDS else v) for k, v in fields.items()}


def read_context(store: Store, role: str, subject_id: str | None = None) -> list[dict[str, Any]]:
    authorize(role, "read_context")
    records = store.list("context")
    if subject_id:
        records = [r for r in records if r["subject_id"] == subject_id]
    return [{**r, "fields": _mask(r["fields"], role)} for r in records]


def trace_lineage(store: Store, role: str, context_id: str) -> dict[str, Any] | None:
    authorize(role, "lineage")
    lineage = store.get("lineage", f"lin:{context_id}")
    if lineage is None:
        return None
    return lineage


def search_catalogue(store: Store, role: str, query: str = "") -> list[dict[str, Any]]:
    authorize(role, "catalogue")
    words = [w for w in query.lower().split() if w]
    entries = store.list("catalogue")
    return sorted([e for e in entries if not words or any(w in (e["field"] + " " + e["description"]).lower() for w in words)],
                  key=lambda e: e["id"])


def freshness(store: Store, role: str, now: datetime, max_hours: float) -> list[dict[str, Any]]:
    """Per approved source: the newest context ingestion and whether it is within max_hours."""
    authorize(role, "read_sources")
    out = []
    for source in list_sources(store):
        if not source["approved"]:
            continue
        stamps = [datetime.fromisoformat(r["ingested_at"]) for r in store.list("context") if r["source_id"] == source["id"]]
        latest = max(stamps) if stamps else None
        fresh = latest is not None and now - latest <= timedelta(hours=max_hours)
        out.append({"source_id": source["id"], "last_ingested_at": latest.isoformat() if latest else None, "fresh": fresh})
    return out
