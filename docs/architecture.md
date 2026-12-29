# Architecture

This diagram shows the data layer for the agent platform: approved source systems flow through the pipeline into raw, curated and context zones, with lineage records and a local catalogue beside them. The REST API and the MCP server both check the role before each action, and the lineage assistant answers from the catalogue and lineage records only. The AWS publisher is optional and is not called by the unit tests; the store is PostgreSQL records, with an in-memory store in tests.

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
