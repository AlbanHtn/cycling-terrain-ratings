"""The UCI race results file: download and integrity check."""

import hashlib
import tempfile
from collections.abc import Callable
from pathlib import Path

import kagglehub

# Kaggle mirror of DOI 10.17632/mkzht8948x.2, CC BY 4.0.
# The checksum is the one Mendeley Data publishes for that version.
DATASET = "mexwell/uci-race-results/versions/1"
FILENAME = "results_2021_10_08.csv"
SHA256 = "9c2e62ffc03ab1879cc6ad0bcc29391bd5de8773821b04d32e434074528ebcdb"
RAW_PATH = Path("data/raw/uci") / FILENAME


class ChecksumError(Exception):
    """The results file is not the one the project was built on."""


def sha256_of(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(path: Path, expected: str) -> None:
    actual = sha256_of(path)
    if actual != expected:
        raise ChecksumError(f"{path.name}: expected SHA-256 {expected}, got {actual}")


def fetch(
    destination: Path, expected: str, download: Callable[[Path], Path], attempts: int = 3
) -> None:
    """Install the file at `destination`, downloading it only if it is not there yet."""
    if destination.exists():
        verify(destination, expected)
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, attempts + 1):
        try:
            _download_and_install(destination, expected, download)
            return
        except OSError:
            if attempt == attempts:
                raise


def _download_and_install(
    destination: Path, expected: str, download: Callable[[Path], Path]
) -> None:
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".download-") as staging:
        downloaded = download(Path(staging))
        verify(downloaded, expected)
        downloaded.replace(destination)


def download_from_kaggle(directory: Path) -> Path:
    """kagglehub reads the access token from ~/.kaggle itself."""
    return Path(kagglehub.dataset_download(DATASET, path=FILENAME, output_dir=str(directory)))


def main() -> None:
    fetch(RAW_PATH, SHA256, download_from_kaggle)
    print(f"{RAW_PATH.as_posix()}: checksum verified")


if __name__ == "__main__":
    main()
