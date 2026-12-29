from datetime import timedelta

import pytest

from app.tools import (RESTRICTED_FIELDS, authorize, approve_source, freshness, read_context, run_pipeline,
                       search_catalogue, trace_lineage)
from tests.unit.conftest import NOW


def test_every_context_record_traces_to_a_source_id(ingested):
    sources = {s["id"] for s in ingested.list("source")}
    contexts = ingested.list("context")
    assert contexts and all(c["source_id"] in sources for c in contexts)
    for c in contexts:
        lineage = trace_lineage(ingested, "data-steward", c["id"])
        assert lineage["path"][0] == c["source_id"]


def test_restricted_column_is_hidden_from_unauthorised_role(ingested):
    for record in read_context(ingested, "agent-developer"):
        for field in RESTRICTED_FIELDS & record["fields"].keys():
            assert record["fields"][field] == "[restricted]"


def test_restricted_column_is_visible_to_steward(ingested):
    dob = [r["fields"]["customer_dob"] for r in read_context(ingested, "data-steward") if "customer_dob" in r["fields"]]
    assert dob and dob[0] != "[restricted]"


def test_unapproved_source_is_never_ingested(store):
    result = run_pipeline(store, "data-engineer", NOW)
    assert "SRC-UNAPPROVED" in result["skipped"]
    assert all(c["source_id"] != "SRC-UNAPPROVED" for c in store.list("context"))


def test_pipeline_is_idempotent(ingested):
    before = len(ingested.list("context"))
    run_pipeline(ingested, "data-engineer", NOW)
    assert len(ingested.list("context")) == before


def test_pipeline_freshness_is_within_one_hour_for_test_sources(ingested):
    rows = freshness(ingested, "data-steward", NOW + timedelta(minutes=30), 1.0)
    assert rows and all(r["fresh"] for r in rows)


def test_stale_source_is_reported_as_not_fresh(ingested):
    rows = freshness(ingested, "data-steward", NOW + timedelta(hours=2), 1.0)
    assert all(not r["fresh"] for r in rows)


def test_never_ingested_source_is_not_fresh(store):
    approve_source(store, "data-steward", "SRC-POLICY")
    assert freshness(store, "data-steward", NOW, 1.0)[0]["fresh"] is False


def test_deny_by_default_for_unknown_role_and_ungranted_action():
    with pytest.raises(PermissionError):
        authorize(None, "read_context")
    with pytest.raises(PermissionError):
        authorize("agent-developer", "approve_source")
    with pytest.raises(PermissionError):
        authorize("agent-developer", "run_pipeline")


def test_only_steward_can_approve(store):
    with pytest.raises(PermissionError):
        approve_source(store, "data-engineer", "SRC-UNAPPROVED")
    assert approve_source(store, "data-steward", "SRC-UNAPPROVED")["approved"] is True


def test_catalogue_search_matches_field_names(store):
    assert [e["id"] for e in search_catalogue(store, "agent-developer", "premium")] == ["CAT-POLICY-PREMIUM"]


def test_trace_lineage_unknown_record_returns_none(ingested):
    assert trace_lineage(ingested, "data-steward", "ctx:none:9") is None
