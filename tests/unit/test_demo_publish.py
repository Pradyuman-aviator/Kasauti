import json
from unittest.mock import Mock

import pytest

from demo.chillar_pay.data import risk_features_v42, risk_features_v43
from demo.chillar_pay.publish import publish_v43
from kasauti.diff.units import diff


@pytest.mark.parametrize("latest", [None, 42])
def test_publish_v43_creates_hosted_version(latest):
    client = Mock(spec=["create_hosted_configuration_version"])
    client.create_hosted_configuration_version.return_value = {
        "VersionNumber": 51,
        "VersionLabel": "v43",
    }

    result = publish_v43(
        client,
        application_id="example-app",
        profile_id="example-profile",
        latest_version_number=latest,
    )

    client.create_hosted_configuration_version.assert_called_once()
    request = client.create_hosted_configuration_version.call_args.kwargs
    assert request.pop("ApplicationId") == "example-app"
    assert request.pop("ConfigurationProfileId") == "example-profile"
    assert request.pop("ContentType") == "application/json"
    assert request.pop("VersionLabel") == "v43"
    candidate = json.loads(request.pop("Content"))
    assert candidate == risk_features_v43()
    assert len(diff(risk_features_v42(), candidate)) == 154
    assert request == ({} if latest is None else {"LatestVersionNumber": latest})
    assert result["VersionNumber"] == 51
