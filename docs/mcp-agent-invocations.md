# MCP agent invocations

This sequence diagram shows how an MCP client calls the five tools in `app/mcp_server.py`. Each tool takes a `role` argument and runs the same `authorize` check as the REST routes before it reads or writes. The `lineage.ask` tool runs the lineage assistant, and `pipeline.run` runs ingestion for approved sources only.

```mermaid
sequenceDiagram
    participant C as MCP client
    participant M as FastMCP (app/mcp_server.py)
    participant AZ as authorize (app/tools.py)
    participant LA as LineageAssistant (app/agent.py)
    participant ST as Store (app/store.py)
    C->>M: tool catalogue.search(role, query)
    M->>AZ: authorize(role, catalogue)
    M->>ST: search catalogue entries
    M-->>C: matching catalogue entries
    C->>M: tool lineage.ask(role, question)
    M->>LA: answer(role, question)
    LA->>AZ: authorize(role, lineage)
    LA->>ST: read catalogue entry and lineage records
    M-->>C: answer with citations, no values
    C->>M: tool context.read(role, subject_id)
    M->>AZ: authorize(role, read_context)
    M->>ST: read context records
    M-->>C: records with restricted fields masked
    C->>M: tool pipeline.run(role)
    M->>AZ: authorize(role, run_pipeline)
    M->>ST: ingest approved sources into raw, curated and context zones
    M-->>C: ingested count and skipped source IDs
```
