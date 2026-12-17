from kasauti.reconcile.gate import check_gate

ARN = "arn:aws:appconfig:ap-south-1:000000000000:extension/abc123/1"


class FakeAppConfig:
    def __init__(self, pages):
        self.pages = pages

    def list_extension_associations(self, ResourceIdentifier, NextToken=None):  # noqa: N803
        return self.pages[int(NextToken or 0)]


def test_present_by_id_or_arn():
    ac = FakeAppConfig([{"Items": [{"ExtensionArn": ARN}]}])
    assert check_gate(ac, "app-arn", "abc123") is None
    assert check_gate(ac, "app-arn", ARN) is None


def test_removed_raises_alert():
    alert = check_gate(FakeAppConfig([{"Items": []}]), "app-arn", "abc123")
    assert alert["state"] == "GATE_REMOVED" and alert["associated"] == []


def test_wrong_extension_and_paging():
    other = "arn:aws:appconfig:ap-south-1:000000000000:extension/zzz/1"
    ac = FakeAppConfig([{"Items": [{"ExtensionArn": other}], "NextToken": "1"}, {"Items": [{"ExtensionArn": ARN}]}])
    assert check_gate(ac, "app-arn", "abc123") is None
    assert check_gate(FakeAppConfig([{"Items": [{"ExtensionArn": other}]}]), "a", "abc123")["associated"] == ["zzz"]
