"""Reading dates, stage tables and season calendars from the wikitext of a page."""

import html
import re
from dataclasses import dataclass
from datetime import date

import mwparserfromhell

MONTHS = (
    "january february march april may june july august september october november december"
).split()
# A season over two calendar years starts in October.
FIRST_MONTH_OF_A_SPLIT_SEASON = 10
# In the title of a result table that is not the one of a stage.
CLASSIFICATIONS = r"(?i)classification|general|points|mountain|team|young|overall|\bgc\b"
ATHLETE_TEMPLATES = ("flagathlete", "flag athlete", "flagcyclist")
# Written in place of a winner.
NO_WINNER = r"(?i)\b(cancell?ed|neutrali[sz]ed|annulled|not awarded|no (award|winner))\b"
# Checked in this order: "medium mountain" before "mountain", team before individual.
TERRAINS = (
    ("ttt", r"team[ -]time[ -]trial"),
    ("itt", r"time[ -]trial|prologue"),
    ("hilly", r"medium[ -]?mountain|hilly|intermediate|undulating|rolling"),
    ("mountain", r"mountain"),
    ("flat", r"flat|plain|sprinter"),
)


@dataclass(frozen=True)
class Stage:
    label: str
    winner: str
    terrain: str | None


@dataclass(frozen=True)
class SeasonRow:
    names: tuple[str, ...]
    start: date
    end: date


def _without_notes(text: str) -> str:
    text = re.sub(r"(?is)<(s|del|strike)>.*?</\1>", "", text)
    text = re.sub(r"(?s)<!--.*?-->", "", text)
    text = re.sub(r"(?is)<ref[^>]*/>", "", text)
    return re.sub(r"(?is)<ref[^>]*>.*?</ref>", "", text)


def _split_day(part: str) -> tuple[int | None, int | None, int | None]:
    words = re.findall(r"[a-z]+|\d+", part.lower())
    month = next((MONTHS.index(word) + 1 for word in words if word in MONTHS), None)
    day = next((int(w) for w in words if w.isdigit() and len(w) <= 2), None)
    year = next((int(w) for w in words if w.isdigit() and len(w) == 4), None)
    return day, month, year


def date_range(text: str, year: int) -> tuple[date, date] | None:
    """Start and end of a race written as a day or a span. `year` fills a missing year."""
    text = _without_notes(text)
    text = re.sub(
        r"(?i)\{\{\s*(?:start|end) date\s*\|\s*(\d{4})\s*\|\s*(\d+)\s*\|\s*(\d+)[^}]*\}\}",
        lambda m: f"{int(m[3])} {MONTHS[int(m[2]) - 1]} {m[1]}",
        text,
    )
    parts = re.split(r"\s*(?:–|—|-|\bto\b)\s*", html.unescape(text).strip())
    if len(parts) > 2:
        return None
    first, last = _split_day(parts[0]), _split_day(parts[-1])
    end_year = last[2] or first[2] or year
    start_month, end_month = first[1] or last[1], last[1] or first[1]
    try:
        start = date(first[2] or end_year, start_month, first[0])
        end = date(end_year, end_month, last[0])
    except (TypeError, ValueError):
        return None
    return (start, end) if start <= end else None


def infobox_dates(page: str, year: int) -> tuple[date, date] | None:
    for template in mwparserfromhell.parse(page).filter_templates():
        if str(template.name).strip().lower().startswith("infobox"):
            if template.has("date"):
                return date_range(str(template.get("date").value).strip(), year)
    return None


def _split_cells(line: str) -> list[str]:
    """Splits on || or !! outside links and templates."""
    cells, depth, start, index = [], 0, 0, 0
    while index < len(line):
        pair = line[index : index + 2]
        if pair in ("[[", "{{"):
            depth, index = depth + 1, index + 2
        elif pair in ("]]", "}}"):
            depth, index = depth - 1, index + 2
        elif depth == 0 and pair in ("||", "!!"):
            cells.append(line[start:index])
            start = index = index + 2
        else:
            index += 1
    return [*cells, line[start:]]


def _attributes_and_content(cell: str) -> tuple[str, str]:
    depth = 0
    for index, character in enumerate(cell):
        if cell[index : index + 2] in ("[[", "{{"):
            depth += 1
        elif cell[index : index + 2] in ("]]", "}}"):
            depth -= 1
        elif character == "|" and depth == 0:
            return cell[:index], cell[index + 1 :].strip()
    return "", cell.strip()


def _span(attributes: str, name: str) -> int:
    match = re.search(rf'{name}\s*=\s*"?\s*(\d+)', attributes, re.IGNORECASE)
    return int(match[1]) if match else 1


def _raw_tables(page: str) -> list[list[list[str]]]:
    found, rows, depth = [], None, 0
    for line in _without_notes(page).splitlines():
        stripped = line.strip()
        inside_markup = depth > 0
        if rows is None:
            if stripped.startswith("{|"):
                rows, depth = [[]], 0
            continue
        if not inside_markup and stripped.startswith("|}"):
            found.append([row for row in rows if row])
            rows = None
            continue
        if not inside_markup and stripped.startswith("|-"):
            rows.append([])
            continue
        if not inside_markup and stripped.startswith("|+"):
            continue
        if not inside_markup and stripped.startswith(("|", "!")):
            rows[-1].extend(_split_cells(stripped[1:]))
        elif rows[-1]:
            rows[-1][-1] += "\n" + line
        depth += stripped.count("{{") + stripped.count("[[")
        depth -= stripped.count("}}") + stripped.count("]]")
        depth = max(depth, 0)
    return found


def _grid(rows: list[list[str]]) -> list[list[str]]:
    grid, pending = [], {}
    for row in rows:
        line, cells = [], list(row)
        while cells or any(column >= len(line) for column in pending):
            if len(line) in pending:
                left, content = pending.pop(len(line))
                if left > 1:
                    pending[len(line)] = (left - 1, content)
                line.append(content)
                continue
            if not cells:
                line.append("")
                continue
            attributes, content = _attributes_and_content(cells.pop(0))
            for _ in range(_span(attributes, "colspan")):
                if _span(attributes, "rowspan") > 1:
                    pending[len(line)] = (_span(attributes, "rowspan") - 1, content)
                line.append(content)
        grid.append(line)
    return grid


def tables(page: str) -> list[list[list[str]]]:
    """Each table as rows of cell wikitext, spanning cells repeated."""
    return [_grid(rows) for rows in _raw_tables(page)]


def _plain(cell: str) -> str:
    text = mwparserfromhell.parse(cell).strip_code()
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", text))).strip()


def _links(cell: str) -> list[tuple[str, str]]:
    """Target and shown text of each link, files aside."""
    links = []
    for link in mwparserfromhell.parse(cell).filter_wikilinks():
        target = str(link.title).strip()
        if not target.lower().startswith(("file:", "image:")):
            shown = _plain(str(link.text)) if link.text else target
            links.append((target, shown))
    return links


def _rider(cell: str) -> str | None:
    name = None
    for template in mwparserfromhell.parse(cell).filter_templates():
        kind = str(template.name).strip().lower()
        if kind == "sortname" and template.has("1") and template.has("2"):
            name = f"{template.get('1').value} {template.get('2').value}"
        elif kind in ATHLETE_TEMPLATES and template.has("1"):
            value = str(template.get("1").value)
            name = _links(value)[0][1] if _links(value) else _plain(value)
        if name:
            break
    if not name:
        name = _links(cell)[0][1] if _links(cell) else _plain(cell)
    name = re.sub(r"\([^)]*\)|[*†‡#]", "", name).strip()
    if re.search(NO_WINNER, name):
        return None
    return name if len(name.split()) >= 2 else None


def _terrain(cells: list[str]) -> str | None:
    icons, written = [], []
    for cell in cells:
        code = mwparserfromhell.parse(cell)
        for link in code.filter_wikilinks():
            target = str(link.title).strip()
            if target.lower().startswith(("file:", "image:")):
                icons.append(target.lower())
                code.remove(link)
        written.append(_plain(str(code)).lower())
    # What is written wins over the icon, which is sometimes the wrong one.
    for source in (" ".join(written), " ".join(icons)):
        for terrain, pattern in TERRAINS:
            if re.search(pattern, source):
                return terrain
    return None


def _stage_table(grid: list[list[str]]) -> tuple[list[Stage], bool] | None:
    """The stages of a table with a stage and a winner column, and whether it also describes
    the course."""
    for number, row in enumerate(grid):
        header = [_plain(cell).lower() for cell in row]
        stage = next((i for i, name in enumerate(header) if name.startswith("stage")), None)
        winner = next((i for i, name in enumerate(header) if "winner" in name), None)
        if stage is None or winner is None or stage == winner:
            continue
        types = [i for i, name in enumerate(header) if name in ("type", "stage type")]
        describes = bool(types) or any(
            name.startswith(("date", "course", "route", "distance", "parcours")) for name in header
        )
        stages = []
        for line in grid[number + 1 :]:
            if len(line) <= max(stage, winner, *types):
                continue
            label = _plain(line[stage])
            if not re.search(r"(?i)\d|prologue|^p$", label):
                continue
            terrain = _terrain([line[i] for i in types]) if types else None
            rider = _rider(line[winner])
            if rider and terrain != "ttt" and _terrain(line) != "ttt":
                stages.append(Stage(label, rider, terrain))
        return stages, describes
    return None


def stage_list(page: str) -> list[Stage]:
    """Stages with a rider as winner. The table of the course is preferred to the table of the
    classification leaders, which gives no type."""
    candidates = [found for grid in tables(page) if (found := _stage_table(grid))]
    candidates = [(stages, describes) for stages, describes in candidates if stages]
    if not candidates:
        return []
    return max(candidates, key=lambda found: (found[1], len(found[0])))[0]


def announced_types(page: str) -> dict[str, str]:
    """The type of each stage by its number, from a table with a type column. Winners are not
    needed: a page written before a race has none."""
    best: dict[str, str] = {}
    for grid in tables(page):
        found = _typed_table(grid)
        if len(found) > len(best):
            best = found
    return best


def _typed_table(grid: list[list[str]]) -> dict[str, str]:
    for number, row in enumerate(grid):
        header = [_plain(cell).lower() for cell in row]
        types = [i for i, name in enumerate(header) if name in ("type", "stage type")]
        stage = next(
            (i for i, name in enumerate(header) if name.startswith("stage") and i not in types),
            None,
        )
        if stage is None or not types:
            continue
        found: dict[str, str] = {}
        for line in grid[number + 1 :]:
            if len(line) <= max(stage, *types):
                continue
            label = stage_number(_plain(line[stage]))
            terrain = _terrain([line[i] for i in types])
            if _terrain(line) == "ttt":
                terrain = "ttt"
            if label and terrain:
                found.setdefault(label, terrain)
        return found
    return {}


def stage_number(label: str) -> str | None:
    """ "Stage 2a" and "2a" are 2a, a prologue is p."""
    if re.search(r"(?i)prologue|^p$", label.strip()):
        return "p"
    found = re.search(r"\d+[ab]?", label.lower())
    return found[0] if found else None


def stage_results(page: str) -> dict[str, dict[int, str]]:
    """The first riders of each stage that has a result table, by stage number and place."""
    found: dict[str, dict[int, str]] = {}
    places = None
    for template in mwparserfromhell.parse(_without_notes(page)).filter_templates():
        kind = str(template.name).strip().lower().replace(" ", "")
        if kind == "cyclingresultstart":
            title = str(template.get("title").value) if template.has("title") else ""
            of_a_stage = re.search(r"(?i)stage|prologue", title)
            number = stage_number(title) if of_a_stage else None
            wanted = number and number not in found and not re.search(CLASSIFICATIONS, title)
            places = found.setdefault(number, {}) if wanted else None
        elif kind == "cyclingresultend":
            places = None
        elif kind == "cyclingresult" and places is not None and len(template.params) >= 2:
            rank = str(template.params[0].value).strip()
            rider = _rider(str(template.params[1].value))
            if rank.isdigit() and rider:
                places[int(rank)] = rider
    return {number: riders for number, riders in found.items() if riders}


def season_rows(page: str, title: str) -> list[SeasonRow]:
    """Races of a season page, with the names each row links."""
    first_year = int(title[:4])
    split = re.match(r"\d{4}[–-]\d\d ", title) is not None
    rows = []
    for grid in tables(page):
        columns = None
        for line in grid:
            header = [_plain(cell).lower() for cell in line]
            dated = next((i for i, name in enumerate(header) if name.startswith("date")), None)
            race = next((i for i, name in enumerate(header) if name.startswith("race")), None)
            if dated is not None and race is not None:
                columns = dated, race
                continue
            if not columns or len(line) <= max(columns):
                continue
            span = date_range(line[columns[0]], first_year)
            links = _links(line[columns[1]])
            names = links[0] if links else (_plain(line[columns[1]]),)
            if not span or not names[0]:
                continue
            start, end = span
            if split and start.month < FIRST_MONTH_OF_A_SPLIT_SEASON:
                start, end = (d.replace(year=first_year + 1) for d in (start, end))
            rows.append(SeasonRow(tuple(dict.fromkeys(names)), start, end))
    return rows
