"""A stand-in for AppConfig deployments, for tests and `make judge` (no AWS).

It behaves like the parts Kasauti relies on: `StartDeployment` invokes the
PRE_START_DEPLOYMENT extension (Stage 2) and refuses if it raises; one
deployment number sequence per environment; `LatestDeploymentNumber` guards
against conflicting updates; `Description` comes back from `GetDeployment`.
Faults can be injected to test ambiguous responses (N26).
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from typing import Any


class ConflictException(Exception):
    pass


class ConnectTimeout(Exception):
    """A client-side timeout: the caller can't tell whether the call took effect."""


@dataclass
class FakeAppConfig:
    contents: dict[tuple[str, str, Any], bytes]            # (app, profile, version) -> bytes
    strategies: dict[str, dict[str, Any]]
    extension: Any = None                                   # callable(event) -> raises to refuse
    deployments: dict[tuple[str, str], list[dict[str, Any]]] = field(default_factory=dict)
    faults: list[str] = field(default_factory=list)         # consumed in order: timeout_after, timeout_before
    calls: int = 0

    def get_strategy(self, strategy_id: str) -> dict[str, Any]:
        return self.strategies[strategy_id]

    def latest_deployment_number(self, app: str, env: str) -> int:
        deps = self.deployments.get((app, env), [])
        return deps[-1]["DeploymentNumber"] if deps else 0

    def list_deployments(self, app: str, env: str) -> list[dict[str, Any]]:
        return [{"DeploymentNumber": d["DeploymentNumber"], "State": d["State"]}
                for d in self.deployments.get((app, env), [])]

    def get_deployment(self, app: str, env: str, number: int) -> dict[str, Any]:
        return next(d for d in self.deployments[(app, env)] if d["DeploymentNumber"] == number)

    def start_deployment(self, *, app: str, env: str, profile: str, version: Any, strategy: str,
                         description: str, latest_deployment_number: int | None = None) -> int:
        self.calls += 1
        fault = self.faults.pop(0) if self.faults else None
        if fault == "timeout_before":
            raise ConnectTimeout("read timed out (request never reached AppConfig)")
        if latest_deployment_number is not None and latest_deployment_number != self.latest_deployment_number(app, env):
            raise ConflictException("LatestDeploymentNumber is stale")
        content = self.contents[(app, profile, version)]
        if self.extension is not None:
            self.extension({"Application": {"Id": app}, "Environment": {"Id": env},
                            "ConfigurationProfile": {"Id": profile}, "ConfigurationVersion": version,
                            "Content": base64.b64encode(content).decode(), "Description": description,
                            "DeploymentNumber": self.latest_deployment_number(app, env) + 1})
        n = self.latest_deployment_number(app, env) + 1
        self.deployments.setdefault((app, env), []).append({
            "DeploymentNumber": n, "ConfigurationVersion": version, "ConfigurationProfileId": profile,
            "DeploymentStrategyId": strategy, "Description": description, "State": "COMPLETE"})
        if fault == "timeout_after":
            raise ConnectTimeout("read timed out (AppConfig accepted the deployment)")
        return n

    def direct_start(self, **kw: Any) -> int:
        """What a role other than the broker would attempt (IAM denies it in AWS; Stage 2 still checks)."""
        return self.start_deployment(**kw)
