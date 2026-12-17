"""Build a served-version index for explicitly selected hosted configurations."""

from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from kasauti.configaccess import content_digest


def hosted_version_index(
    client: Any,
    application_id: str,
    profiles: Iterable[tuple[str, str, Iterable[int]]],
) -> dict[str, dict[str, int]]:
    """Map profile names to exact-content digests and unique version numbers.

    Each profile entry contains its name, AppConfig ID, and candidate version
    numbers. Identical bytes across versions leave the digest unresolved.
    """
    versions_by_profile: dict[str, dict[str, set[int]]] = {}
    for name, profile_id, versions in profiles:
        by_digest = versions_by_profile.setdefault(name, defaultdict(set))
        for version in dict.fromkeys(versions):
            response = client.get_hosted_configuration_version(
                ApplicationId=application_id,
                ConfigurationProfileId=profile_id,
                VersionNumber=version,
            )
            with response["Content"] as content:
                digest = content_digest(content.read())
            by_digest[digest].add(response["VersionNumber"])
    return {
        name: {digest: next(iter(versions)) for digest, versions in by_digest.items() if len(versions) == 1}
        for name, by_digest in versions_by_profile.items()
    }
