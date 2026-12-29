from app.agent import LineageAssistant
from app.llm import parse_question
from app.tools import authorize


def test_lineage_answer_cites_the_catalogue_entry(ingested):
    answer = LineageAssistant(ingested).answer("agent-developer", "Where does policy premium come from?")
    assert answer.citations == ["CAT-POLICY-PREMIUM"]
    assert answer.path[0] == "SRC-POLICY" and answer.path[-1].startswith("ctx:")
    assert not answer.handoff


def test_restricted_field_lineage_is_hidden_from_agent_developer(ingested):
    answer = LineageAssistant(ingested).answer("agent-developer", "Show customer email source")
    assert answer.path == [] and "restricted" in answer.answer and answer.citations == ["CAT-CUST-EMAIL"]


def test_question_with_no_catalogue_field_is_handed_off(ingested):
    answer = LineageAssistant(ingested).answer("data-steward", "What is the weather in Leeds?")
    assert answer.handoff and answer.citations == []


def test_field_not_yet_ingested_is_answered_without_path(store):
    answer = LineageAssistant(store).answer("data-steward", "claim amount source")
    assert "no records" in answer.answer and answer.path == []


def test_lineage_assistant_denies_roles_without_lineage_permission(ingested):
    import pytest

    with pytest.raises(PermissionError):
        LineageAssistant(ingested).answer("nobody", "policy premium")


def test_parser_maps_words_to_catalogue_fields():
    assert parse_question("claim amount for my claim") == "claim_amount"
    assert parse_question("customer segment") == "customer_segment"
    assert parse_question("nothing relevant") is None


def test_authorize_is_used_by_the_assistant():
    authorize("data-steward", "lineage")
