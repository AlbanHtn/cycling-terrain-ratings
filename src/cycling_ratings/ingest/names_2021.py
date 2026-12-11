"""The race names of 2021 that the catalogues do not know yet. Only names are read; see
docs/decisions.md, "How the 2021 pages are taken"."""

import polars as pl

from cycling_ratings.ingest.editions import read_titles
from cycling_ratings.ingest.scope import read_results, season_2021_names
from cycling_ratings.ingest.uci import RAW_PATH, SHA256, verify
from cycling_ratings.terrain import read_catalogue


def unknown_names(
    names: pl.DataFrame, titles: dict[str, list[str]], catalogue: dict[str, str]
) -> dict[str, list[str]]:
    competitions = names["competition"].unique().sort().to_list()
    one_day = (
        names.filter(pl.col("class").str.starts_with("1."))["competition"].unique().sort().to_list()
    )
    return {
        "titles": [name for name in competitions if name not in titles],
        "catalogue": [name for name in one_day if name not in catalogue],
    }


def main() -> None:
    verify(RAW_PATH, SHA256)
    names = season_2021_names(read_results(RAW_PATH))
    found = unknown_names(names, read_titles(), read_catalogue())
    print(f"2021: {names['competition'].n_unique()} races in the scope")
    for kind, missing in found.items():
        print(f"not in the {kind}: {len(missing)}")
        for name in missing:
            print(f"  {name}")


if __name__ == "__main__":
    main()
