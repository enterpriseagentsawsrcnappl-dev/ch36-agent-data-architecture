"""Demo data: three synthetic insurance-style source systems, their catalogue entries and approvals.

Nothing here is real policyholder data. Names, e-mails and dates of birth are invented.
"""

from __future__ import annotations

from typing import Any

from app.store import Store

SOURCES = [
    {"id": "SRC-POLICY", "name": "Policy administration (synthetic)", "steward": "steward-01", "approved": True,
     "rows": [
         {"policy_no": "POL-0001", "customer_id": "CUST-001", "premium": 812.50, "status": "in_force", "region": "north"},
         {"policy_no": "POL-0002", "customer_id": "CUST-002", "premium": 455.00, "status": "in_force", "region": "south"},
         {"policy_no": "POL-0003", "customer_id": "CUST-003", "premium": 1290.00, "status": "lapsed", "region": "north"},
     ]},
    {"id": "SRC-CLAIMS", "name": "Claims intake (synthetic)", "steward": "steward-01", "approved": True,
     "rows": [
         {"claim_no": "CLM-0100", "customer_id": "CUST-001", "amount": 240.00, "status": "open", "region": "north"},
         {"claim_no": "CLM-0101", "customer_id": "CUST-002", "amount": 75.25, "status": "closed", "region": "south"},
     ]},
    {"id": "SRC-CUSTOMER", "name": "Customer master (synthetic)", "steward": "steward-01", "approved": True,
     "rows": [
         {"customer_id": "CUST-001", "segment": "family", "tenure_years": 6, "email": "fake.one@example.test", "dob": "1980-01-01"},
         {"customer_id": "CUST-002", "segment": "single", "tenure_years": 2, "email": "fake.two@example.test", "dob": "1990-02-02"},
         {"customer_id": "CUST-003", "segment": "single", "tenure_years": 9, "email": "fake.three@example.test", "dob": "1975-03-03"},
     ]},
    {"id": "SRC-UNAPPROVED", "name": "Experimental feed (not approved)", "steward": None, "approved": False,
     "rows": [{"feed_id": "EXP-1", "value": 1}]},
]

# Catalogue: one entry per context field. Lineage answers cite these ids.
CATALOGUE = [
    {"id": "CAT-POLICY-PREMIUM", "field": "policy_premium", "source_id": "SRC-POLICY", "description": "Annual premium per policy", "steward": "steward-01"},
    {"id": "CAT-POLICY-STATUS", "field": "policy_status", "source_id": "SRC-POLICY", "description": "Policy status (in_force, lapsed)", "steward": "steward-01"},
    {"id": "CAT-CLAIM-AMOUNT", "field": "claim_amount", "source_id": "SRC-CLAIMS", "description": "Claimed amount in GBP", "steward": "steward-01"},
    {"id": "CAT-CUST-SEGMENT", "field": "customer_segment", "source_id": "SRC-CUSTOMER", "description": "Customer household segment", "steward": "steward-01"},
    {"id": "CAT-CUST-TENURE", "field": "customer_tenure_years", "source_id": "SRC-CUSTOMER", "description": "Years as a customer", "steward": "steward-01"},
    {"id": "CAT-CUST-DOB", "field": "customer_dob", "source_id": "SRC-CUSTOMER", "description": "Date of birth (restricted)", "steward": "steward-01"},
    {"id": "CAT-CUST-EMAIL", "field": "customer_email", "source_id": "SRC-CUSTOMER", "description": "E-mail address (restricted)", "steward": "steward-01"},
]


def seed(store: Store) -> None:
    if store.list("source"):
        return
    for source in SOURCES:
        store.put("source", {k: v for k, v in source.items() if k != "rows"})
        store.put("raw_bundle", {"id": source["id"], "rows": source["rows"]})
    for entry in CATALOGUE:
        store.put("catalogue", entry)
