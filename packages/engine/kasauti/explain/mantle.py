"""Signed Bedrock Mantle chat completions for Stage 1. No provider fallback."""

import json


class MantleClient:
    def __init__(self, region):
        import boto3
        from botocore.httpsession import URLLib3Session

        self.region = region
        self.session = boto3.Session(region_name=region)
        self.http = URLLib3Session(timeout=40)

    def create(self, **payload):
        from botocore.auth import SigV4Auth
        from botocore.awsrequest import AWSRequest

        if payload["model"] not in {"mistral.ministral-3-3b-instruct", "mistral.ministral-3-8b-instruct"}:
            raise ValueError("Unsupported Stage 1 model")
        request = AWSRequest(
            method="POST", url=f"https://bedrock-mantle.{self.region}.api.aws/v1/chat/completions",
            headers={"Content-Type": "application/json"}, data=json.dumps(payload).encode(),
        )
        credentials = self.session.get_credentials().get_frozen_credentials()
        SigV4Auth(credentials, "bedrock-mantle", self.region).add_auth(request)
        response = self.http.send(request.prepare())
        if response.status_code != 200:
            raise ConnectionError(f"Bedrock HTTP {response.status_code}")
        return json.loads(response.content)
