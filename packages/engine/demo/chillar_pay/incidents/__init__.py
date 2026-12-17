"""Incident catalogue I01-I18 (SIMULATED): toy services modelled on public config-change postmortems.

Each module names its source postmortem in the docstring and exposes PROFILE,
handler, config_v1, config_v2 and traffic. demo/incident_catalogue.py wires them
to contracts and the real engine; docs/incidents.md is the table.
"""
