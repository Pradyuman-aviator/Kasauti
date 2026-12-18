from kasauti.reconcile.tamper import classify

WATCH = {"app_id": "abc1234", "enforce_function": "kasauti-EnforceFunction-XYZ",
         "signer_key_id": "1111-2222"}


def ev(source, name, req=None, error=None):
    d = {"eventSource": source, "eventName": name, "requestParameters": req or {},
         "userIdentity": {"arn": "arn:aws:iam::123:user/mallory"}, "sourceIPAddress": "203.0.113.9",
         "eventTime": "2026-12-17T12:00:00Z", "awsRegion": "ap-south-1", "eventID": "e1"}
    if error:
        d["errorCode"] = error
    return {"detail-type": "AWS API Call via CloudTrail", "detail": d}


def test_removing_the_gate_association_alerts_with_who_and_where():
    a = classify(ev("appconfig.amazonaws.com", "DeleteExtensionAssociation",
                    {"extensionAssociationId": "xa1"}), WATCH)
    assert a["state"] == "GATE_TAMPER" and a["event"] == "DeleteExtensionAssociation"
    assert a["who"].endswith("user/mallory") and a["source_ip"] == "203.0.113.9" and a["succeeded"]


def test_redefining_a_deployment_strategy_alerts():
    assert classify(ev("appconfig.amazonaws.com", "UpdateDeploymentStrategy"), WATCH)["control"].startswith("appconfig")


def test_failed_attempt_is_labelled_attempt():
    a = classify(ev("appconfig.amazonaws.com", "DeleteExtension", error="AccessDenied"), WATCH)
    assert a["state"] == "GATE_TAMPER_ATTEMPT" and a["succeeded"] is False and a["error"] == "AccessDenied"


def test_guarded_app_deletion_alerts_only_for_that_app():
    assert classify(ev("appconfig.amazonaws.com", "DeleteEnvironment", {"applicationId": "abc1234"}), WATCH)
    assert classify(ev("appconfig.amazonaws.com", "DeleteEnvironment", {"applicationId": "other"}), WATCH) is None


def test_enforce_function_changes_alert_by_name_or_arn_and_qualifier():
    for ref in ("kasauti-EnforceFunction-XYZ",
                "arn:aws:lambda:ap-south-1:123:function:kasauti-EnforceFunction-XYZ",
                "arn:aws:lambda:ap-south-1:123:function:kasauti-EnforceFunction-XYZ:live"):
        a = classify(ev("lambda.amazonaws.com", "UpdateFunctionCode20150331v2", {"functionName": ref}), WATCH)
        assert a and a["control"] == "Stage 2 Enforce function"
    assert classify(ev("lambda.amazonaws.com", "UpdateFunctionCode20150331v2",
                       {"functionName": "some-other-fn"}), WATCH) is None


def test_signer_key_disable_or_deletion_alerts():
    for name in ("DisableKey", "ScheduleKeyDeletion", "PutKeyPolicy"):
        assert classify(ev("kms.amazonaws.com", name,
                           {"keyId": "arn:aws:kms:ap-south-1:123:key/1111-2222"}), WATCH)
    assert classify(ev("kms.amazonaws.com", "DisableKey", {"keyId": "9999"}), WATCH) is None


def test_unrelated_or_malformed_events_are_ignored():
    assert classify(ev("s3.amazonaws.com", "DeleteBucket"), WATCH) is None
    assert classify(ev("appconfig.amazonaws.com", "StartDeployment"), WATCH) is None
    assert classify({"detail": "garbage"}, WATCH) is None
    assert classify({}, WATCH) is None
    assert classify({"detail": {"eventSource": "appconfig.amazonaws.com", "eventName": "DeleteExtension",
                                "requestParameters": ["x"], "userIdentity": "x"}}, WATCH)["who"] == "unknown"
