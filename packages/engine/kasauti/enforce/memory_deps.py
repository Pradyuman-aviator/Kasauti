"""In-memory dependencies for Stage 2 and the broker: tests, `make judge`, the playground."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class MemoryDeps:
    public_key: Any
    attestations: dict[tuple[str, str, str, str], tuple[str, dict[str, Any]]] = field(default_factory=dict)
    state: dict[tuple[str, str, str], dict[str, Any]] = field(default_factory=dict)
    intents: dict[str, dict[str, Any]] = field(default_factory=dict)
    env_policy: dict[str, dict[str, Any]] = field(default_factory=lambda: {
        "prod": {"strategies": ["lin20-5m"], "rollback_only": ["AllAtOnce"]},
        "staging": {"strategies": ["lin20-5m", "AllAtOnce"], "rollback_only": []},
    })
    strategies: dict[str, dict[str, Any]] = field(default_factory=dict)

    def find_attestation(self, app, env, profile, sha256):
        return self.attestations.get((app, env, profile, sha256))

    def current_state(self, app, env, profile):
        return self.state[(app, env, profile)]

    def consume_intent(self, app, env, profile, version, sha256, action_token=None):
        # conditional update: only an unconsumed matching intent, exactly once
        for it in self.intents.values():
            if (it["app"], it["env"], it["profile"], str(it["version"]), it["sha256"]) == \
                    (app, env, profile, str(version), sha256) and not it["consumed"] and \
                    (action_token is None or it.get("action_token") == action_token):
                it["consumed"] = True
                return it
        return None

    def strategy_params(self, strategy_id):
        return self.strategies.get(strategy_id)

    def strategy_allowed(self, env_name, strategy_id, purpose):
        pol = self.env_policy.get(env_name, {"strategies": [], "rollback_only": []})
        return strategy_id in pol["strategies"] or (purpose == "rollback" and strategy_id in pol["rollback_only"])
