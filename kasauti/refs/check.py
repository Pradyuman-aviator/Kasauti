"""Typed reference checks (§7.16).

Specs are lists of {path, type}, with required_indexes for tables.
HTTP references are {name, api_version}. Compatibility maps code version to
API name to supported API versions. Resolver metadata is normalized.
"""
from copy import deepcopy
from datetime import datetime, timedelta
from typing import Protocol

from kasauti.compare.contract import MISSING, get_path


class Resolver(Protocol):
    def resolve(self, reference_type, reference):
        """Return metadata or raise on an unavailable lookup."""


class InMemoryResolver:
    def __init__(self, records):
        self.records = records

    def resolve(self, reference_type, reference):
        key = reference["name"] if isinstance(reference, dict) else reference
        record = self.records[(reference_type, key)]
        if isinstance(record, Exception):
            raise record
        return deepcopy(record)


class Boto3Resolver:
    """Inject boto3 clients. Uses only describe_certificate and describe_table.

    HTTP API metadata must be supplied through a resolver, since arbitrary HTTP
    APIs do not have an AWS Describe operation. Missing metadata stays uncertain.
    """
    def __init__(self, acm, dynamodb, http_resolver=None):
        self.acm = acm
        self.dynamodb = dynamodb
        self.http_resolver = http_resolver

    def resolve(self, reference_type, reference):
        if reference_type == "acm_certificate":
            cert = self.acm.describe_certificate(CertificateArn=reference)["Certificate"]
            return {"status": cert["Status"], "not_after": cert["NotAfter"]}
        if reference_type == "dynamodb_table":
            table = self.dynamodb.describe_table(TableName=reference)["Table"]
            indexes = table.get("GlobalSecondaryIndexes", []) + table.get("LocalSecondaryIndexes", [])
            return {"indexes": [index["IndexName"] for index in indexes]}
        if reference_type == "http_api" and self.http_resolver is not None:
            return self.http_resolver.resolve(reference_type, reference)
        raise LookupError("no Describe metadata available for reference type")


def check_references(config, references_spec, resolver, live_code_versions, compatibility, now):
    """Return a verdict and per-reference reasons. Errors never produce PASS."""
    reasons = []
    live_code_versions = list(live_code_versions)
    for spec in references_spec:
        path, kind = spec["path"], spec["type"]
        reference = get_path(config, path)
        reason = {"kind": "reference", "path": path, "type": kind}
        try:
            if reference is MISSING:
                raise LookupError("reference missing from config")
            metadata = resolver.resolve(kind, reference)
            if kind == "acm_certificate":
                expiry = metadata["not_after"]
                if isinstance(expiry, str):
                    expiry = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
                valid = metadata["status"] == "ISSUED" and expiry >= now + timedelta(days=14)
                why = "certificate must be issued and valid through the required horizon"
            elif kind == "http_api":
                if not live_code_versions:
                    raise LookupError("no live code versions supplied")
                supported = [compatibility[version][reference["name"]] for version in live_code_versions]
                valid = all(reference["api_version"] in versions for versions in supported)
                why = "API version must be supported by every live code version"
            elif kind == "dynamodb_table":
                valid = set(spec["required_indexes"]).issubset(metadata["indexes"])
                why = "required table indexes must be present"
            else:
                raise ValueError("unknown reference type")
            reason.update(effect="PASS" if valid else "BLOCKED", why=why)
        except Exception as exc:
            reason.update(effect="INCONCLUSIVE", why=f"reference lookup or validation error: {type(exc).__name__}")
        reasons.append(reason)
    effects = {r["effect"] for r in reasons}
    verdict = "BLOCKED" if "BLOCKED" in effects else "INCONCLUSIVE" if "INCONCLUSIVE" in effects else "PASS"
    return {"verdict": verdict, "reasons": reasons}
