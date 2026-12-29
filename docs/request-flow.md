# Request flow

This diagram follows one lineage question from the REST API through the role check, the lineage assistant, the catalogue and lineage records, and back as an answer. The role is read from the `X-Role` header, and a role without the lineage permission gets a 403 before any record is read. Restricted fields are answered with their catalogue ID only, so no field value is returned.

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
