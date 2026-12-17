"""Upload the simulated v43 candidate to an existing AppConfig hosted profile."""

import json
from typing import Any

from demo.chillar_pay.data import risk_features_v43


def publish_v43(
    client: Any,
    *,
    application_id: str,
    profile_id: str,
    latest_version_number: int | None = None,
) -> dict[str, Any]:
    """Create a hosted version without deploying it to any environment."""
    request = {
        "ApplicationId": application_id,
        "ConfigurationProfileId": profile_id,
        "Content": json.dumps(risk_features_v43(), sort_keys=True).encode("utf-8"),
        "ContentType": "application/json",
        "VersionLabel": "v43",
    }
    if latest_version_number is not None:
        request["LatestVersionNumber"] = latest_version_number
    return client.create_hosted_configuration_version(**request)
