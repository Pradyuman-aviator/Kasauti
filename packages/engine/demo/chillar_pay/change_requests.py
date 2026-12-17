"""Change requests that accompany config versions (SIMULATED).

The generator declares the fallback change as intended. It touches a critical
field, so it is a proposal until an independent human authorizes it (§7.7).
"""

V43_CHANGE_REQUEST = {
    "id": "CR-881",
    "requester": "generator (standing in for an AI agent)",
    "intents": [
        {
            "id": "INT-1",
            "path": "device_rules.new_device.fallback",
            "field": "$.decision",
            "transitions": [["STEP_UP", "APPROVE"]],
            "authorized": False,
        }
    ],
}
