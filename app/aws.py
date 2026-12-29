"""AWS publishing adapters: S3 for the raw zone and DynamoDB for agent context records.

Used only when DATA_PUBLISH_TO_AWS=true. Not exercised by the unit tests (no AWS calls in tests).
Lake Formation column grants are described in `lake_formation_grant` and are not applied from code.
"""

from __future__ import annotations

import json
from typing import Any

from app.config import Settings


def lake_formation_grant(role_arn: str, table: str, excluded_columns: list[str]) -> dict[str, Any]:
    """The column-level grant the design asks for: the role sees the table minus restricted columns."""
    return {"Principal": {"DataLakePrincipalIdentifier": role_arn},
            "Resource": {"TableWithColumns": {"DatabaseName": "agent_context", "Name": table,
                                              "ColumnWildcard": {"ExcludedColumnNames": excluded_columns}}},
            "Permissions": ["SELECT"]}


class AwsPublisher:
    def __init__(self, settings: Settings) -> None:
        import boto3
        from botocore.config import Config

        cfg = Config(connect_timeout=5, read_timeout=5, retries={"max_attempts": 3, "mode": "standard"})
        self._s3 = boto3.client("s3", region_name=settings.aws_region, config=cfg)
        self._ddb = boto3.resource("dynamodb", region_name=settings.aws_region, config=cfg).Table(settings.context_table)
        self._bucket = settings.raw_bucket

    def publish_raw(self, key: str, record: dict[str, Any]) -> None:
        self._s3.put_object(Bucket=self._bucket, Key=key, Body=json.dumps(record).encode(), ServerSideEncryption="AES256")

    def publish_context(self, record: dict[str, Any]) -> None:
        self._ddb.put_item(Item={"pk": record["subject_id"], "sk": record["id"], "source_id": record["source_id"],
                                 "fields": json.dumps(record["fields"])})
