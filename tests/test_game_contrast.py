"""The colours of the game read from its code: text 4.5 to 1 against what it is on, signs 3 to 1."""

import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / "app/components/game"
CSS = (GAME / "game.css").read_text(encoding="utf-8")
BOARD = (GAME / "board.mjs").read_text(encoding="utf-8")
MOTION = (GAME / "motion.mjs").read_text(encoding="utf-8")
THEMES = tomllib.loads((ROOT / ".streamlit/config.toml").read_text(encoding="utf-8"))["theme"]

TEXT, SIGN = 4.5, 3.0
HEX = r"#[0-9a-fA-F]{6}"


def rgb(colour):
    return [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]


def luminance(colour):
    def linear(value):
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

    red, green, blue = map(linear, rgb(colour))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one, other):
    high, low = sorted((luminance(one), luminance(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def mix(first, share, second):
    """`color-mix(in srgb, first share%, second)`."""
    mixed = [share * a + (1 - share) * b for a, b in zip(rgb(first), rgb(second), strict=True)]
    return "#" + "".join(f"{round(255 * value):02x}" for value in mixed)


def constant(source, name):
    return re.search(rf'export const {name} = "({HEX})"', source).group(1)


def declarations(selector):
    """What the rule of this selector sets, as a dict; the last rule of the file wins."""
    found = {}
    for block in re.finditer(rf"(?:^|\n)\s*{re.escape(selector)}\s*{{([^}}]*)}}", CSS):
        for name, value in re.findall(r"([\w-]+):\s*([^;]+);", block.group(1)):
            found[name] = value.strip()
    assert found, f"no rule for {selector}"
    return found


def palette(theme):
    """Every colour a rule of the stylesheet can name, in this theme."""
    colours = THEMES[theme]
    background = colours["backgroundColor"]
    text = colours["textColor"]
    root = declarations(".game")
    quiet = re.search(r"color-mix\(in srgb, var\(--st-text-color\) (\d+)%", root["--quiet"])
    return {
        "--st-background-color": background,
        "--st-text-color": text,
        "--st-secondary-background-color": colours["secondaryBackgroundColor"],
        "--st-primary-color": colours["primaryColor"],
        "--st-border-color": colours["borderColor"],
        "--mine": root["--mine"],
        "--on-mine": root["--on-mine"],
        "--podium": root["--podium"],
        "--top10": root["--top10"],
        "--quiet": mix(text, int(quiet.group(1)) / 100, background),
    }


def colour(value, theme):
    named = re.fullmatch(r"var\((--[\w-]+)\)", value)
    return palette(theme)[named.group(1)] if named else value


@pytest.fixture(params=["light", "dark"])
def theme(request):
    return request.param


def test_the_quiet_text_is_readable_on_both_backgrounds(theme):
    quiet = colour("var(--quiet)", theme)
    for ground in ("--st-background-color", "--st-secondary-background-color"):
        assert contrast(quiet, colour(f"var({ground})", theme)) >= TEXT


def test_the_main_button_is_readable(theme):
    button = declarations(".primary")
    assert contrast(colour(button["color"], theme), colour(button["background"], theme)) >= TEXT


def test_the_rider_chosen_in_the_ranking_and_in_the_names_is_readable():
    assert contrast(constant(BOARD, "INK"), constant(BOARD, "MINE")) >= TEXT
    assert contrast("#ffffff", constant(BOARD, "INK")) >= TEXT


def test_the_colour_of_a_rider_stands_out_around_the_name():
    ink = constant(BOARD, "INK")
    for jersey in re.findall(HEX, re.search(r"COLOURS = \[(.*?)\]", MOTION, re.S).group(1)):
        assert contrast(jersey, ink) >= SIGN


@pytest.mark.parametrize("kind", range(4))
def test_each_dot_of_the_hundred_stands_out_from_the_page(theme, kind):
    dot = {**declarations(".dot"), **declarations(f".kind{kind}")}
    assert "opacity" not in dot
    edge = dot["border-color"] if "border-color" in dot else dot["border"].split()[-1]
    sign = edge if edge != "transparent" else dot["background"]

    assert contrast(colour(sign, theme), colour("var(--st-background-color)", theme)) >= SIGN


def test_the_dots_of_the_podium_and_of_the_first_ten_differ_by_more_than_their_fill():
    assert declarations(".kind2")["border-color"] == "var(--podium)"


def test_the_card_of_the_rider_chosen_is_bordered_in_the_colour_of_the_text(theme):
    card = declarations(".rider:has(input:checked)")
    ground = colour("var(--st-background-color)", theme)

    assert card["border-color"] == "var(--st-text-color)"
    assert contrast(colour(card["border-color"], theme), ground) >= SIGN
    assert contrast(colour(card["color"], theme), colour(card["background"], theme)) >= TEXT


def test_the_card_of_the_rider_chosen_says_so_with_a_mark():
    assert "✓" in declarations(".rider:has(input:checked)::after")["content"]


@pytest.mark.parametrize("bar", ["flat", "hilly", "mountain", "none"])
def test_each_bar_of_the_ribbon_stands_out_from_the_page(theme, bar):
    ground = colour("var(--st-background-color)", theme)

    assert contrast(colour(declarations(f".{bar}-bar")["background"], theme), ground) >= SIGN


def test_the_lines_of_the_list_are_readable(theme):
    line = declarations(".stages button")
    ground = colour(line["background"], theme)

    assert contrast(colour("var(--st-text-color)", theme), ground) >= TEXT
    for selector in (".stages small", ".stages b"):
        assert contrast(colour(declarations(selector)["color"], theme), ground) >= TEXT


def test_what_is_awaited_is_readable(theme):
    notice = declarations(".notice")

    assert contrast(colour(notice["color"], theme), colour(notice["background"], theme)) >= TEXT
