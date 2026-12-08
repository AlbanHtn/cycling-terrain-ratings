"""Putting back rows the results file lacks.

The file appears to have lost every row identical to an earlier one: a rider who takes the same
place with the same gap twice in a race is missing the second time. The rule is in
docs/decisions.md, "Missing rows are restored".
"""

import re
from collections import Counter

NOT_CLASSIFIED = ("DNF", "DNS", "DSQ", "DQ", "OTL")


def _time(result: str | None) -> tuple[str, int] | None:
    """What a result writes, a gap behind the winner or a time, and how many seconds."""
    if not result or result in NOT_CLASSIFIED:
        return None
    text = result.strip().lstrip("'")
    kind = "gap" if text.startswith("+") else "time"
    if kind == "time" and not re.match(r"^\d{1,2}[:h.']\d{2}", text):
        return None
    if ":" in text:
        text = text.split(".")[0]
    seconds = 0
    for part in re.findall(r"\d+", text)[:3]:
        seconds = seconds * 60 + int(part)
    return kind, seconds


def _holes(places: list[int]) -> list[int]:
    """Places below the last one that no row takes, ties taking the places they share."""
    covered = {
        place for rank, count in Counter(places).items() for place in range(rank, rank + count)
    }
    return [place for place in range(2, max(places, default=0) + 1) if place not in covered]


def _fill(
    own: list[dict], by_rank: dict[int, list[dict]], points: dict[int, Counter], finish: dict
) -> list[int]:
    """The rows of the file that stand for the missing places of one stage."""
    timed = [(row["rank"], _time(row["result"])) for row in own if row["rank"] > 1]
    kinds = Counter(time[0] for _, time in timed if time)
    if not kinds:
        return []
    kind = kinds.most_common(1)[0][0]
    known = [(rank, time[1]) for rank, time in timed if time and time[0] == kind]
    present = {row["fullname"] for row in own}
    taken, found = set(), []
    for place in _holes([row["rank"] for row in own]):
        low = max((seconds for rank, seconds in known if rank < place), default=0)
        high = min((seconds for rank, seconds in known if rank > place), default=None)
        wanted = points[place].most_common(1)[0][0] if points.get(place) else "NA"
        candidates = {}
        for row in by_rank.get(place, []):
            if row["row"] >= finish["first_row"]:
                break
            time = _time(row["result"])
            if (
                row["fullname"] not in present
                and row["discipline"] == finish["discipline"]
                and row["points"] == wanted
                and time
                and time[0] == kind
                and time[1] >= low
                and (high is None or time[1] <= high)
            ):
                candidates[row["fullname"]] = row["row"]
        if len(candidates) == 1:
            ((name, source),) = candidates.items()
            if name not in taken:
                taken.add(name)
                found.append(source)
    return found


def restored_rows(rows: list[dict], stages: list[dict]) -> list[tuple[str, int]]:
    """For one race: `rows` are all its rows, `stages` its kept stages in order. Returns, for each
    place that can be filled, the stage and the row of the file to repeat in it.

    A place is filled when exactly one rider has an earlier row at that place that fits: same
    discipline, the points the earlier stages give that place, and a gap between those of the
    neighbouring places. Nothing after the stage is read.
    """
    ordered = sorted(rows, key=lambda row: row["row"])
    by_rank: dict[int, list[dict]] = {}
    for row in ordered:
        by_rank.setdefault(row["rank"], []).append(row)
    position = {row["row"]: index for index, row in enumerate(ordered)}
    points: dict[int, Counter] = {}
    found = []
    for stage in sorted(stages, key=lambda stage: stage["first_row"]):
        start = position[stage["first_row"]]
        own = [row for row in ordered[start : start + stage["riders"]] if row["rank"] is not None]
        found += [(stage["finish_id"], source) for source in _fill(own, by_rank, points, stage)]
        for row in own:
            points.setdefault(row["rank"], Counter())[row["points"]] += 1
    return found
