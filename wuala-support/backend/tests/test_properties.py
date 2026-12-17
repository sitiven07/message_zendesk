"""
Pruebas basadas en propiedades (Hypothesis) — functional-design §7.

Perfil determinista (semilla fija, sin deadline) para que CI sea reproducible.
"""

import string

from django.core.exceptions import ValidationError
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from apps.integrations import rules
from apps.integrations.resilience import backoff_delay, parse_retry_after
from apps.integrations.schemas import VALID_OPS, validate_conditions
from apps.knowledge.engine import _match_option, normalize

settings.register_profile(
    "ci", derandomize=True, deadline=None, max_examples=150, suppress_health_check=[HealthCheck.too_slow]
)
settings.load_profile("ci")

keys = st.text(alphabet=string.ascii_lowercase + "_", min_size=1, max_size=8)
scalars = st.one_of(st.none(), st.booleans(), st.integers(-(10**6), 10**6), st.text(max_size=20))
facts_strategy = st.recursive(scalars, lambda c: st.dictionaries(keys, c, max_size=4), max_leaves=12).filter(
    lambda x: isinstance(x, dict)
)
json_values = st.recursive(
    scalars, lambda c: st.lists(c, max_size=3) | st.dictionaries(keys, c, max_size=3), max_leaves=10
)


# ------------------------------------------------------------------ lookup / render
@given(facts_strategy, st.lists(keys, min_size=1, max_size=3))
def test_lookup_never_raises_and_matches_manual_walk(facts, path):
    expected = facts
    for part in path:
        if isinstance(expected, dict) and part in expected:
            expected = expected[part]
        else:
            expected = "<missing>"
            break
    assert rules.lookup(facts, ".".join(path), "<missing>") == expected


@given(json_values, facts_strategy)
def test_render_without_placeholders_is_identity(value, facts):
    def has_braces(v):
        if isinstance(v, str):
            return "{" in v
        if isinstance(v, list):
            return any(map(has_braces, v))
        if isinstance(v, dict):
            return any(map(has_braces, v.values()))
        return False

    if not has_braces(value):
        assert rules.render(value, facts) == value


@given(keys, scalars)
def test_render_whole_placeholder_preserves_type(name, value):
    assert rules.render("{" + name + "}", {name: value}) == value


@given(json_values, facts_strategy)
def test_render_preserves_container_type(value, facts):
    once = rules.render(value, facts)
    assert type(once) is type(value) or isinstance(value, str)


# ------------------------------------------------------------------ condiciones
@given(facts_strategy, keys, st.sampled_from(sorted(VALID_OPS)), json_values)
def test_condition_ok_is_total(facts, fact, op, value):
    result = rules.condition_ok({"fact": fact, "op": op, "value": value}, facts)
    assert isinstance(result, bool)


@given(keys, scalars)
def test_exists_and_missing_are_complements(name, value):
    facts = {name: value}
    exists = rules.condition_ok({"fact": name, "op": "exists"}, facts)
    missing = rules.condition_ok({"fact": name, "op": "missing"}, facts)
    assert exists != missing


@given(keys, scalars)
def test_eq_and_ne_are_complements(name, value):
    facts = {name: value}
    assert rules.condition_ok({"fact": name, "op": "eq", "value": value}, facts)
    assert not rules.condition_ok({"fact": name, "op": "ne", "value": value}, facts)


# ------------------------------------------------------------------ esquema
@given(st.lists(st.fixed_dictionaries({"fact": keys, "op": st.sampled_from(["exists", "missing"])}), max_size=5))
def test_well_formed_conditions_validate(conds):
    validate_conditions(conds)


@given(json_values)
def test_validate_conditions_is_total(value):
    try:
        validate_conditions(value)
    except ValidationError:
        pass


# ------------------------------------------------------------------ texto / menú
@given(st.text(max_size=40))
def test_normalize_is_idempotent_and_lowercase(text):
    once = normalize(text)
    assert normalize(once) == once
    assert once == once.lower()


@given(st.text(max_size=20), st.one_of(st.none(), st.text(max_size=10)))
def test_match_option_returns_known_value_or_none(text, value):
    options = [{"label": "1. Técnica", "value": "cat:tecnica"}, {"label": "2. Operativa", "value": "cat:operativa"}]
    result = _match_option(text, value, options)
    assert result is None or result in {o["value"] for o in options}


# ------------------------------------------------------------------ resiliencia
@given(st.integers(0, 50), st.floats(0, 10), st.floats(0, 30), st.one_of(st.none(), st.floats(-5, 1000)))
def test_backoff_always_within_bounds(attempt, base, cap, retry_after):
    delay = backoff_delay(attempt, base=base, cap=cap, retry_after=retry_after)
    assert 0 <= delay <= cap


@given(st.text(max_size=40))
def test_parse_retry_after_never_raises(value):
    result = parse_retry_after(value)
    assert result is None or result >= 0
