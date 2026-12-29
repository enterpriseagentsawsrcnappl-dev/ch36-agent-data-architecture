# Agentic flow

This state diagram shows the rule-based loop in `LineageAssistant.answer`. It parses the question to one catalogue field, checks the caller's clearance, reads the lineage record and answers with a citation. The loop has no model and no LangGraph, and it never returns field values.

```mermaid
stateDiagram-v2
    [*] --> Authorized: authorize lineage
    Authorized --> Parsed: parse_question to catalogue field
    Parsed --> Handoff: no field matches
    Parsed --> Hidden: restricted field, role without PII clearance
    Parsed --> Traced: lineage records found
    Parsed --> NotIngested: catalogued, no records yet
    Handoff --> [*]
    Hidden --> [*]
    Traced --> [*]
    NotIngested --> [*]
```
