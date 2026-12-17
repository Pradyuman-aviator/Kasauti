from io import BytesIO
from unittest.mock import Mock

from kasauti.capture.version_index import hosted_version_index
from kasauti.configaccess import content_digest


def test_hosted_version_index_uses_exact_bytes_and_excludes_ambiguous_versions():
    raw = b'{"enabled": true}'
    other = b'{"enabled":true}'
    streams = []

    def read_version(**request):
        version = request["VersionNumber"]
        stream = BytesIO(other if version == 3 else raw)
        streams.append(stream)
        return {"Content": stream, "VersionNumber": version}

    client = Mock()
    client.get_hosted_configuration_version.side_effect = read_version

    index = hosted_version_index(
        client,
        "app",
        [("risk", "risk-id", [1, 2, 3, 3]), ("pricing", "pricing-id", [1]), ("empty", "empty-id", [])],
    )

    assert index == {"risk": {content_digest(other): 3}, "pricing": {content_digest(raw): 1}, "empty": {}}
    assert client.get_hosted_configuration_version.call_count == 4
    client.get_hosted_configuration_version.assert_any_call(
        ApplicationId="app", ConfigurationProfileId="risk-id", VersionNumber=2
    )
    assert all(stream.closed for stream in streams)
