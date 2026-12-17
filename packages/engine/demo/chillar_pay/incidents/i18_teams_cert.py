"""I18 (LIMITATION): a certificate expires with no change to gate (SIMULATED).

Source: Microsoft Teams outage, 3 Feb 2020. Microsoft's status account said an
authentication certificate had expired; no public post-incident report was
found (press report: https://www.theregister.com/2020/02/03/teams_down/).

Why Kasauti misses it: Kasauti runs when a change is proposed. Its reference
check (kasauti/refs) blocks a change whose certificate expires within 14 days
of verification, but if the last change was verified earlier than that and
nothing changes afterwards, nothing runs on expiry day. Expected verdict:
PASS at the last verification, a miss. A scheduled reference check would catch
it; that is not part of the change gate today.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from kasauti.refs.check import InMemoryResolver, check_references

EXPIRY = datetime(2020, 2, 3, 13, 0, tzinfo=timezone.utc)
CONFIG = {"auth": {"certificate": "teams-auth-2019"}}
REFS = [{"path": "auth.certificate", "type": "acm_certificate"}]


def check_at(now: datetime) -> dict[str, Any]:
    resolver = InMemoryResolver({("acm_certificate", "teams-auth-2019"): {"status": "ISSUED", "not_after": EXPIRY}})
    return check_references(CONFIG, REFS, resolver, [], {}, now)


def last_verification() -> datetime:
    return EXPIRY - timedelta(days=30)


def hypothetical_change_near_expiry() -> datetime:
    return EXPIRY - timedelta(days=5)
