// File URL snapshot. See web/README.md for refresh instructions.
window.offlineRecords = {
  "N1": {
    "verify": {
      "run_id": "run_6f65112f8c40",
      "stage": "pre-deploy",
      "verdict": "BLOCKED",
      "reasons": [
        {
          "kind": "contract",
          "id": "no-new-risky-approvals",
          "requests": 37,
          "of": 2000,
          "examples": [
            "p_42_00013",
            "p_42_00227",
            "p_42_00326",
            "p_42_00334",
            "p_42_00396"
          ],
          "effect": "BLOCKED"
        },
        {
          "kind": "behaviour",
          "field": "$.decision",
          "from": "STEP_UP",
          "to": "APPROVE",
          "count": 185,
          "of": 2000,
          "examples": [
            "p_42_00005",
            "p_42_00055",
            "p_42_00106",
            "p_42_00258",
            "p_42_00391"
          ],
          "effect": "REVIEW_REQUIRED",
          "why": "declared intended change INT-1 on a critical field awaits an independent authorizer"
        },
        {
          "kind": "behaviour",
          "field": "$.decision",
          "from": "DECLINE",
          "to": "APPROVE",
          "count": 37,
          "of": 2000,
          "examples": [
            "p_42_00013",
            "p_42_00334",
            "p_42_00396",
            "p_42_00439",
            "p_42_00745"
          ],
          "effect": "BLOCKED",
          "why": "critical-field change that is not permitted"
        }
      ],
      "notes": [],
      "versions": {
        "candidate": 43,
        "baseline": 42
      },
      "uncertainty": [],
      "blast": {
        "found": "74 of 2000 replayed (targeted, not a rate)",
        "label": "MEASURED"
      }
    },
    "repair": {
      "conflicts": [
        [
          "device_rules.new_device.fallback",
          "device_rules.new_device.velocity_limit_per_hour"
        ]
      ],
      "options": [
        {
          "option": 1,
          "revert": [
            "device_rules.new_device.fallback"
          ],
          "kept": 153,
          "of": 154,
          "weight": 1.0,
          "exact": true,
          "verdict": "PASS",
          "reasons": []
        },
        {
          "option": 2,
          "revert": [
            "device_rules.new_device.velocity_limit_per_hour"
          ],
          "kept": 153,
          "of": 154,
          "weight": 1.0,
          "exact": true,
          "verdict": "REVIEW_REQUIRED",
          "reasons": [
            {
              "kind": "behaviour",
              "field": "$.decision",
              "from": "STEP_UP",
              "to": "APPROVE",
              "count": 185,
              "of": 2000,
              "examples": [
                "p_42_00005",
                "p_42_00055",
                "p_42_00106",
                "p_42_00258",
                "p_42_00391"
              ],
              "effect": "REVIEW_REQUIRED",
              "why": "declared intended change INT-1 on a critical field awaits an independent authorizer"
            }
          ]
        }
      ],
      "guarantee": "minimum among repairs consistent with the failures found",
      "tests_run": 26,
      "seconds": 7.2,
      "note": ""
    }
  },
  "N2": {
    "verify": {
      "run_id": "run_64b6e6d114af",
      "stage": "pre-deploy",
      "verdict": "BLOCKED",
      "reasons": [
        {
          "kind": "contract",
          "id": "fee-at-most-3-percent",
          "requests": 108,
          "of": 2000,
          "examples": [
            "p_42_00029",
            "p_42_00033",
            "p_42_00046",
            "p_42_00081",
            "p_42_00096"
          ],
          "effect": "BLOCKED"
        },
        {
          "kind": "behaviour",
          "field": "$.fee",
          "from": "changed",
          "to": "changed",
          "count": 108,
          "of": 2000,
          "examples": [
            "p_42_00029",
            "p_42_00081",
            "p_42_00096",
            "p_42_00103",
            "p_42_00120"
          ],
          "effect": "BLOCKED",
          "why": "critical-field change that is not permitted"
        },
        {
          "kind": "behaviour",
          "field": "$.mdr_rate",
          "count": 108,
          "of": 2000,
          "effect": "REVIEW_REQUIRED",
          "why": "non-critical difference above the 1% review threshold"
        }
      ],
      "notes": [],
      "versions": {
        "candidate": 2,
        "baseline": 1
      },
      "uncertainty": [],
      "blast": {
        "found": "216 of 2000 replayed (targeted, not a rate)",
        "label": "MEASURED"
      }
    },
    "repair": {
      "conflicts": [
        [
          "categories.5411.mdr_rate"
        ]
      ],
      "options": [
        {
          "option": 1,
          "revert": [
            "categories.5411.mdr_rate"
          ],
          "kept": 0,
          "of": 1,
          "weight": 1.0,
          "exact": true,
          "verdict": "PASS",
          "reasons": []
        }
      ],
      "guarantee": "minimum among repairs consistent with the failures found",
      "tests_run": 1,
      "seconds": 0.1,
      "note": ""
    }
  },
  "S6": {
    "ok": {
      "verdict": "PASS",
      "effect": 5,
      "inventory_size": 4306,
      "authorized_abs": 5,
      "message": "Authorized <= 5. Effect 5 of 4,306. PASS.",
      "target_set": [
        "md00003",
        "md00010",
        "md00042",
        "md00077",
        "md00100"
      ],
      "target_set_sha256": "e093fc719cc8ae12a6c65558cd0d86f98230d425148fbece9bd6cfc77c7ebd44",
      "inventory_digest": "695b5765e9156b793083718e91edbdfa5f2026477850a9c73ba72580eb00e6cd"
    },
    "bad": {
      "verdict": "BLOCKED",
      "effect": 1100,
      "inventory_size": 4306,
      "authorized_abs": 5,
      "message": "Authorized <= 5. Effect 1,100 of 4,306. BLOCKED.",
      "target_set": [
        "md00000",
        "md00001",
        "md00002",
        "md00003",
        "md00004"
      ],
      "target_set_sha256": "64bb5c5b10713b7272f654c969e89dccff40e9186616c0470745698abbbfc25f",
      "inventory_digest": "695b5765e9156b793083718e91edbdfa5f2026477850a9c73ba72580eb00e6cd"
    }
  }
};
