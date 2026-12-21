"""U2 — validación cerrada del widget (BR-WG-01/02): contraste AA, textos, orígenes (con PBT)."""

import string

import pytest
from hypothesis import given
from hypothesis import strategies as st

from apps.widgets import schema
from apps.widgets.schema import contrast_ratio, normalize_origin, on_color, origin_matches, validate_config

hex_colors = st.integers(min_value=0, max_value=0xFFFFFF).map(lambda n: f"#{n:06x}")
labels = st.text(alphabet=string.ascii_lowercase + string.digits, min_size=1, max_size=8)
hosts = st.lists(labels, min_size=2, max_size=3).map(".".join)


@given(hex_colors, hex_colors)
def test_contrast_is_symmetric_and_bounded(a, b):
    ratio = contrast_ratio(a, b)
    assert 1.0 <= ratio <= 21.0 + 1e-9
    assert ratio == pytest.approx(contrast_ratio(b, a))


@given(hex_colors)
def test_on_color_picks_the_better_contrast(primary):
    chosen = on_color(primary)
    other = schema.DARK if chosen == schema.LIGHT else schema.LIGHT
    assert contrast_ratio(chosen, primary) >= contrast_ratio(other, primary)


def test_contrast_reference_values():
    assert contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0)
    assert contrast_ratio("#777777", "#777777") == pytest.approx(1.0)
    with pytest.raises(ValueError):
        schema.luminance("red")


@given(hosts, st.lists(hosts, max_size=4))
def test_exact_origins_match_only_when_listed(host, listed):
    allowed = [f"https://{h}" for h in listed]
    assert origin_matches(f"https://{host}", allowed) == (f"https://{host}" in allowed)


@given(labels, hosts)
def test_wildcard_matches_subdomains_only(sub, base):
    allowed = [f"https://*.{base}"]
    assert origin_matches(f"https://{sub}.{base}", allowed)
    assert not origin_matches(f"https://{base}", allowed)
    assert not origin_matches(f"https://x{base}", allowed)
    assert not origin_matches(f"http://{sub}.{base}", allowed)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://www.wuala.com", "https://www.wuala.com"),
        ("https://WWW.Wuala.com/", "https://www.wuala.com"),
        ("https://wuala.com:443", "https://wuala.com"),
        ("https://wuala.com:8443", "https://wuala.com:8443"),
        ("https://*.wuala.com", "https://*.wuala.com"),
        ("*", None),
        ("https://*", None),
        ("https://*.com", None),
        ("https://wuala.com/ruta", None),
        ("https://wuala.com?x=1", None),
        ("https://u:p@wuala.com", None),
        ("http://wuala.com", None),
        ("ftp://wuala.com", None),
        (" https://wuala.com", None),
        ("https://wua la.com", None),
        ("https://wuala.com:99999", None),
        (123, None),
    ],
)
def test_normalize_origin(raw, expected):
    assert normalize_origin(raw) == expected


def test_normalize_origin_local_and_no_wildcard():
    assert normalize_origin("http://localhost:3000", allow_http=True) == "http://localhost:3000"
    assert normalize_origin("https://*.wuala.com", allow_wildcard=False) is None
    assert not origin_matches("nada", ["https://wuala.com"])


def test_validate_config_defaults_and_normalization():
    config, errors = validate_config({"allowed_origins": ["https://Wuala.com/", "https://wuala.com"]})
    assert errors == {}
    assert config["allowed_origins"] == ["https://wuala.com"]
    assert config["theme"] == schema.DEFAULT_THEME and config["texts"] == schema.DEFAULT_TEXTS


def test_validate_config_rejects_everything_unsafe():
    _, errors = validate_config(
        {
            "theme": {
                "primary": "#787878",  # ni blanco ni negro alcanzan 4,5:1
                "background": "#ffffff",
                "text": "#eeeeee",
                "radius": 99,
                "font": "comic",
                "position": "top",
                "launcher_icon": "bomb",
                "css": "body{}",
            },
            "texts": {"title": "<script>", "greeting": "x" * 200, "launcher_label": "", "html": "<b>"},
            "avatar_url": "http://wuala.com/a.png",
            "allowed_origins": ["*", "https://wuala.com/x"],
            "custom_css": "x",
        }
    )
    expected = {
        "theme",
        "theme.radius",
        "theme.font",
        "theme.position",
        "theme.launcher_icon",
        "theme.text",
        "theme.primary",
        "texts",
        "texts.title",
        "texts.greeting",
        "texts.launcher_label",
        "avatar_url",
        "allowed_origins",
        "non_field_errors",
    }
    assert expected <= set(errors)


def test_validate_config_type_errors():
    assert "non_field_errors" in validate_config([])[1]
    _, errors = validate_config({"theme": [], "texts": "x", "allowed_origins": "https://a.com"})
    assert {"theme", "texts", "allowed_origins"} <= set(errors)
    _, errors = validate_config({"theme": {"primary": "verde", "radius": True}})
    assert {"theme.primary", "theme.radius"} <= set(errors)
    _, errors = validate_config({"avatar_url": "https://u:p@x.com/a.png"})
    assert errors["avatar_url"] == ["Sin credenciales en la URL."]
    _, errors = validate_config({"allowed_origins": [f"https://s{i}.wuala.com" for i in range(21)]})
    assert "allowed_origins" in errors


def test_validate_config_local_allows_http():
    config, errors = validate_config(
        {"avatar_url": "http://localhost/a.png", "allowed_origins": ["http://localhost:3000"]}, local=True
    )
    assert errors == {} and config["allowed_origins"] == ["http://localhost:3000"]


def test_public_view_never_includes_origins():
    view = schema.public_view({"theme": {"primary": "#0d7a43"}, "allowed_origins": ["https://a.com"]})
    assert "allowed_origins" not in view
    assert view["theme"]["on_primary"] == "#ffffff" and view["theme"]["font_stack"].startswith("system-ui")
