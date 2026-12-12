"""WCAG 2.x contrast of every text/background pair in the HTML report palettes."""

from __future__ import annotations

import re

import pytest

from cutproof.report import render_plan_html

HEX = r"#[0-9a-fA-F]{6}"
MIN_RATIO = 4.5  # WCAG AA for normal text


def _css(html: str) -> str:
    match = re.search(r"<style>(.*?)</style>", html, re.DOTALL)
    assert match is not None
    return match.group(1)


def _rule(css: str, selector: str) -> str:
    for found_selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if found_selector.strip() == selector:
            return body
    raise AssertionError(f"CSS rule {selector!r} not found")


def _variables(css: str, selector: str) -> dict[str, str]:
    body = _rule(css, selector)
    return {name: value for name, value in re.findall(rf"--([a-z-]+)\s*:\s*({HEX})", body)}


def _code_background(css: str, theme: str) -> str:
    selector = "body.dark code, body.dark pre" if theme == "dark" else "code"
    body = _rule(css, selector)
    match = re.search(rf"background\s*:\s*({HEX})", body)
    assert match is not None, f"no background in {selector!r}"
    return match.group(1)


def _badge_colour(css: str) -> str:
    body = _rule(css, ".badge")
    match = re.search(rf"background\s*:\s*({HEX})", body)
    assert match is not None
    return match.group(1)


def _channel(value: float) -> float:
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def _luminance(colour: str) -> float:
    raw = colour.lstrip("#")
    red, green, blue = (int(raw[index : index + 2], 16) / 255 for index in (0, 2, 4))
    return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)


def contrast(foreground: str, background: str) -> float:
    first = _luminance(foreground)
    second = _luminance(background)
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


PLAN = {
    "optimal": True,
    "status": "optimal",
    "total_cost": 3,
    "lower_bound": 3,
    "scope_complete": True,
    "selected": [{"id": "c1", "type": "disable_account", "cost": 3, "covers_paths": 2}],
}


def test_contrast_math_matches_known_values():
    assert round(contrast("#000000", "#ffffff"), 1) == 21.0
    assert round(contrast("#ffffff", "#ffffff"), 1) == 1.0
    assert round(contrast("#1f2328", "#f6f8fa"), 1) == 14.8


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_every_text_pair_reaches_wcag_aa(theme):
    html = render_plan_html(PLAN, theme=theme)
    css = _css(html)
    variables = _variables(css, ":root" if theme == "light" else "body.dark")
    code = _code_background(css, theme)
    pairs = [
        ("body text", variables["fg"], variables["bg"]),
        ("body text on card", variables["fg"], variables["card"]),
        ("muted text", variables["muted"], variables["bg"]),
        ("muted text on card", variables["muted"], variables["card"]),
        ("accent text", variables["accent"], variables["bg"]),
        ("body text on code", variables["fg"], code),
        ("table header on card", variables["muted"], variables["card"]),
    ]
    for name, foreground, background in pairs:
        ratio = contrast(foreground, background)
        assert ratio >= MIN_RATIO, (
            f"{theme}: {name} {foreground} on {background} is {ratio:.2f}:1 (needs {MIN_RATIO}:1)"
        )


@pytest.mark.parametrize("optimal", [True, False])
def test_badge_text_reaches_wcag_aa_in_both_themes(optimal):
    plan = dict(PLAN, optimal=optimal)
    for theme in ("light", "dark"):
        css = _css(render_plan_html(plan, theme=theme))
        badge = _badge_colour(css)
        ratio = contrast("#ffffff", badge)
        assert ratio >= MIN_RATIO, (
            f"{theme}: badge text on {badge} is {ratio:.2f}:1 (needs {MIN_RATIO}:1)"
        )


def test_dark_theme_uses_a_dark_background():
    css = _css(render_plan_html(PLAN, theme="dark"))
    dark = _variables(css, "body.dark")
    light = _variables(css, ":root")
    assert _luminance(dark["bg"]) < 0.05
    assert _luminance(light["bg"]) > 0.85
