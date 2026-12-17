"""IPOG horizontal and vertical growth for pairwise and three-way coverage (§7.6).

params maps names to finite, hashable domains. constraint accepts a complete
assignment dictionary. A tuple is valid iff it extends to an accepted full row.
Extension search is exhaustive in the worst case for arbitrary predicates.
Strategy reference: Lei et al., IPOG (2007), horizontal then vertical growth.
https://pmc.ncbi.nlm.nih.gov/articles/PMC4652878/
"""
from itertools import combinations, product


def _domains(params, t):
    if t not in (2, 3):
        raise ValueError("only strengths 2 and 3 are supported")
    domains = {key: tuple(dict.fromkeys(values)) for key, values in params.items()}
    if any(not values for values in domains.values()):
        raise ValueError("parameter domains must not be empty")
    return domains


def _complete(partial, domains, constraint):
    missing = [key for key in domains if key not in partial]
    for values in product(*(domains[key] for key in missing)):
        row = {**partial, **dict(zip(missing, values, strict=True))}
        if constraint is None or constraint(row):
            return row
    return None


def _tuples(domains, t):
    for keys in combinations(domains, t):
        for values in product(*(domains[key] for key in keys)):
            yield tuple(zip(keys, values, strict=True))


def _covered(row, tuples):
    return {item for item in tuples if all(key in row and row[key] == value for key, value in item)}


def ipog(params, t=2, constraint=None):
    """Build deterministic rows using IPOG, with feasible-extension checks."""
    domains = _domains(params, t)
    names = list(domains)
    strength = min(t, len(names))
    seeds = {key: domains[key] for key in names[:strength]}
    rows = [dict(item) for item in _tuples(seeds, strength)
            if _complete(dict(item), domains, constraint) is not None]
    for index in range(strength, len(names)):
        name = names[index]
        prefix = {key: domains[key] for key in names[:index + 1]}
        uncovered = {item for item in _tuples(prefix, t)
                     if item[-1][0] == name and _complete(dict(item), domains, constraint) is not None}
        # Horizontal growth: choose the value covering the most missing tuples.
        for row in rows:
            candidates = [{**row, name: value} for value in domains[name]
                          if _complete({**row, name: value}, domains, constraint) is not None]
            chosen = max(candidates, key=lambda candidate: len(_covered(candidate, uncovered)))
            row.update(chosen)
            uncovered -= _covered(row, uncovered)
        # Vertical growth: merge compatible uncovered tuples into partial rows.
        extra = []
        ordered = list(_tuples(prefix, t))
        for item in ordered:
            if item not in uncovered:
                continue
            partial = dict(item)
            for row in extra:
                if all(key not in row or row[key] == value for key, value in partial.items()):
                    merged = {**row, **partial}
                    if _complete(merged, domains, constraint) is not None:
                        row.update(partial)
                        break
            else:
                row = partial
                extra.append(row)
            uncovered -= _covered(row, uncovered)
        for row in extra:
            completion = _complete(row, domains, constraint)
            rows.append({key: completion[key] for key in prefix})
    return rows


def measured_coverage(rows, params, t=2, constraint=None):
    """Share of extendable t-tuples covered by valid complete rows actually used.

    No valid tuples gives vacuous coverage 1.0. Invalid or partial rows do not
    contribute. Coverage is evidence of interactions tested, not a safety proof.
    """
    domains = _domains(params, t)
    valid = {item for item in _tuples(domains, t)
             if _complete(dict(item), domains, constraint) is not None}
    covered = set()
    for row in rows:
        if set(row) != set(domains) or any(row[key] not in values for key, values in domains.items()):
            continue
        if constraint is None or constraint(row):
            covered |= _covered(row, valid)
    return len(covered) / len(valid) if valid else 1.0
