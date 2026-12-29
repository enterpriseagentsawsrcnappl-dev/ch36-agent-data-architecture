# Data Architecture for an Agent Platform (ch36)

An insurance-style data layer for agents: three synthetic source systems are ingested into raw, curated
and context zones; every context record carries a source ID and a lineage record; restricted columns are
hidden from roles without PII clearance; and a lineage assistant answers "where does this field come from?"
from the catalogue. All data is synthetic.

PRD: [PRD-CH36-AGENT-DATA-ARCHITECTURE](../../../PRDs/PRD-CH36-AGENT-DATA-ARCHITECTURE.md)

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

Postgres (pgvector image; this PRD needs no vector columns) listens on port 25036. The demo database
password in `docker-compose.yml` is local only.

## Tests

```
python -m pytest -q tests/unit --cov=app --cov-report=term
```

Measured: **32 passed**. Line coverage of `app/`: **86%** overall; **91%** excluding `app/aws.py`
(AWS adapter, excluded by convention), which has no unit tests.

PRD acceptance criteria covered by tests:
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
- AWS Glue (pipelines and catalogue), Amazon Athena and Amazon DataZone are named in the PRD but are not called in code; the catalogue is local.
- Lake Formation column-level enforcement itself (the grant document is built but not applied).
- Freshness against live source systems and the 1-hour target on real pipelines; the test check uses synthetic timestamps.
- Infrastructure-as-code deployment and the enterprise-wide migration (out of scope in the PRD).
