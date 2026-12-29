# Data Architecture for an Agent Platform (ch36)

An insurance-style data layer for agents: three synthetic source systems are ingested into raw, curated
and context zones; every context record carries a source ID and a lineage record; restricted columns are
hidden from roles without PII clearance; and a lineage assistant answers "where does this field come from?"
from the catalogue. All data is synthetic.

## Architecture and flow diagrams

### Architecture

Full description: [docs/architecture.md](docs/architecture.md)

```mermaid
flowchart LR
    ST_OWN["Data steward approves a source"] --> API["FastAPI app (app/main.py)"]
    MC["MCP client with role argument"] --> MCP["FastMCP server (app/mcp_server.py)"]
    API --> AZ["authorize(role, action), deny by default (app/tools.py)"]
    MCP --> AZ
    API --> PL["run_pipeline (app/tools.py): approved sources only"]
    MCP --> PL
    PL --> RAW["Raw zone records"]
    RAW --> CUR["Curated zone records"]
    CUR --> CTX["Context zone records with source_id and subject_id"]
    PL --> LIN["Lineage records and catalogue IDs"]
    API --> LA["LineageAssistant (app/agent.py): rule-based, no model"]
    MCP --> LA
    LA --> LIN
    LA --> CAT["Catalogue (app/tools.py search_catalogue)"]
    CTX -.-> AWS["AwsPublisher (app/aws.py), optional S3, DynamoDB and Lake Formation, not run by tests"]
    RAW --> DB[("PostgreSQL records, MemoryStore in tests")]
    CUR --> DB
    CTX --> DB
    LIN --> DB
    CAT --> DB
```

### Request flow

Full description: [docs/request-flow.md](docs/request-flow.md)

```mermaid
sequenceDiagram
    participant U as Analyst
    participant API as FastAPI (app/main.py)
    participant AZ as authorize (app/tools.py)
    participant LA as LineageAssistant (app/agent.py)
    participant LLM as parse_question (app/llm.py)
    participant ST as Store (app/store.py)
    U->>API: POST /v1/lineage/questions with X-Role
    API->>AZ: require lineage
    alt role not allowed
        AZ-->>API: denied
        API-->>U: 403 forbidden
    else role allowed
        API->>LA: answer(role, question)
        LA->>LLM: parse question to a catalogue field
        alt no field matches
            LA-->>API: handoff answer to a data steward
        else field found
            LA->>ST: read catalogue entry
            alt restricted field and role has no PII clearance
                LA-->>API: answer with catalogue ID only, no path
            else allowed
                LA->>ST: read lineage records for the catalogue ID
                LA-->>API: path and catalogue citation, no values
            end
        end
        API-->>U: 200 AnswerOut JSON
    end
```

### Agentic flow

Full description: [docs/agentic-flow.md](docs/agentic-flow.md)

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

### MCP and agent invocations

Full description: [docs/mcp-agent-invocations.md](docs/mcp-agent-invocations.md)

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

## Architecture

```
steward approves source ──> pipeline (approved sources only, idempotent)
    SRC-POLICY / SRC-CLAIMS / SRC-CUSTOMER / (SRC-UNAPPROVED is skipped)
        raw zone ──> curated zone ──> context zone (fields with source_id, subject_id)
                                      └── lineage record: source -> raw -> curated -> context + catalogue ids
X-Role header ──> authorize(role, action)   deny by default
LineageAssistant (app/agent.py): rule-based loop, no model in the core path, no LangGraph
    question -> catalogue field -> restricted? hide path -> lineage -> answer citing the catalogue entry
Store: MemoryStore (tests) / PostgresStore (compose)
AWS (optional, DATA_PUBLISH_TO_AWS=true): S3 raw zone, DynamoDB context table, Lake Formation grant (not applied from code)
```

- **Column-level access.** `customer_dob` and `customer_email` are returned as `[restricted]` to
  `agent-developer`; `data-steward` and `data-engineer` have PII clearance.
- **Approval.** Only a `data-steward` may approve a source; the pipeline never ingests an unapproved source.
- **Freshness.** `/v1/freshness` reports each approved source against `DATA_FRESHNESS_HOURS` (default 1).
- **Lineage answers never contain values**, only paths and catalogue IDs, so the assistant cannot widen access.

## Endpoints

Swagger UI: http://localhost:19036/docs (OpenAPI at `/openapi.json`). All routes except health need `X-Role`.

| Method | Path | Role | Purpose |
|---|---|---|---|
| GET | `/health/live`, `/health/ready` | none | probes |
| GET | `/v1/sources` | read_sources | sources and approval state |
| POST | `/v1/sources/{source_id}/approve` | data-steward | approve a source |
| POST | `/v1/pipeline/runs` | data-steward, data-engineer | ingest approved sources (201) |
| GET | `/v1/freshness` | read_sources | freshness per approved source |
| GET | `/v1/context-records?subject_id=` | read_context | context records, restricted fields masked |
| GET | `/v1/context-records/{context_id}/lineage` | lineage | lineage path |
| GET | `/v1/catalogue?q=` | catalogue | search the catalogue |
| POST | `/v1/lineage/questions` | lineage | lineage assistant |

Errors use `{"code", "message"}`: 401 `unauthenticated`, 403 `forbidden`, 404 `not_found`.

## MCP tools

`python -m app.mcp_server` (stdio). Each tool takes `role`.

| Tool | Purpose |
|---|---|
| `catalogue.search` | search catalogue entries |
| `lineage.trace` | lineage path for a context record |
| `lineage.ask` | lineage assistant answer with citations (no values) |
| `context.read` | context records with restricted columns masked |
| `pipeline.run` | run ingestion (data-steward or data-engineer) |

## Run with Docker Compose

```
docker compose up --build
curl http://localhost:19036/health/live
curl -X POST -H 'X-Role: data-steward' http://localhost:19036/v1/sources/SRC-POLICY/approve
```

Postgres (pgvector image; this project needs no vector columns) listens on port 25036. The demo database
password in `docker-compose.yml` is local only.

## Tests

```
python -m pytest -q tests/unit --cov=app --cov-report=term
```

Measured: **32 passed**. Line coverage of `app/`: **86%** overall; **91%** excluding `app/aws.py`
(AWS adapter, excluded by convention), which has no unit tests.

Acceptance criteria covered by tests:
- every context record traces to a source ID (`test_every_context_record_traces_to_a_source_id`)
- a restricted column is hidden from an unauthorised role (`test_restricted_column_is_hidden_from_unauthorised_role`)
- pipeline freshness is within 1 hour for the test sources (`test_pipeline_freshness_is_within_one_hour_for_test_sources`)
- lineage answers cite the catalogue entry (`test_lineage_answer_cites_the_catalogue_entry`)
- safety: unapproved sources are never ingested; only a steward approves; deny by default for roles; restricted lineage hidden from developers

## Docker verification (measured)

- `GET /health/live` returned `{"status":"ok"}`.
- Steward approved three sources; `POST /v1/pipeline/runs` returned 201 with `ingested: 8`, `skipped: ["SRC-UNAPPROVED"]`.
- `GET /v1/context-records?subject_id=CUST-002` as `agent-developer` returned `customer_dob` and `customer_email` as `[restricted]`.
- `POST /v1/lineage/questions` ("Where does policy premium come from?") returned the path `SRC-POLICY -> raw -> curated -> context` and citation `CAT-POLICY-PREMIUM`.

## Not exercised

- `app/aws.py`: S3 writes, DynamoDB writes and the Lake Formation grant are not called by tests (no AWS credentials).
- AWS Glue (pipelines and catalogue), Amazon Athena and Amazon DataZone are named in the target design but are not called in code; the catalogue is local.
- Lake Formation column-level enforcement itself (the grant document is built but not applied).
- Freshness against live source systems and the 1-hour target on real pipelines; the test check uses synthetic timestamps.
- Infrastructure-as-code deployment and the enterprise-wide migration (out of scope for this project).
