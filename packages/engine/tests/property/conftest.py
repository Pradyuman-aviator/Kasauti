"""Hypothesis profiles for the property suite.

``ci`` (the default) is derandomized: the same examples on every run, so CI is
deterministic and the whole property suite stays well under two minutes.
``stress`` runs many more examples (still derandomized, so a failure there
reproduces): ``HYPOTHESIS_PROFILE=stress python -m pytest tests/property``.
"""

import os

from hypothesis import HealthCheck, settings

_COMMON = dict(
    derandomize=True,
    deadline=None,            # replay timings vary across machines; hangs are caught by explicit bounds
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large, HealthCheck.filter_too_much],
)

settings.register_profile("ci", **_COMMON)
settings.register_profile("stress", **_COMMON)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))
