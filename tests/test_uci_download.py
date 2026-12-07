import hashlib

import pytest

from cycling_ratings.ingest.uci import ChecksumError, fetch

CONTENT = b"year,rank\n2018,1\n"
DIGEST = hashlib.sha256(CONTENT).hexdigest()


def downloader(content, calls):
    def fake_download(directory):
        calls.append(directory)
        path = directory / "downloaded.csv"
        path.write_bytes(content)
        return path

    return fake_download


def test_missing_file_is_downloaded_into_place(tmp_path):
    destination = tmp_path / "raw" / "results.csv"
    calls = []

    fetch(destination, DIGEST, downloader(CONTENT, calls))

    assert destination.read_bytes() == CONTENT
    assert list(destination.parent.iterdir()) == [destination]


def test_verified_file_is_not_downloaded_again(tmp_path):
    destination = tmp_path / "results.csv"
    destination.write_bytes(CONTENT)
    calls = []

    fetch(destination, DIGEST, downloader(CONTENT, calls))

    assert calls == []


def test_altered_file_fails_and_is_left_untouched(tmp_path):
    destination = tmp_path / "results.csv"
    destination.write_bytes(b"altered")
    calls = []

    with pytest.raises(ChecksumError, match=hashlib.sha256(b"altered").hexdigest()):
        fetch(destination, DIGEST, downloader(CONTENT, calls))

    assert destination.read_bytes() == b"altered"
    assert calls == []


def test_unexpected_download_is_not_installed(tmp_path):
    destination = tmp_path / "results.csv"

    with pytest.raises(ChecksumError):
        fetch(destination, DIGEST, downloader(b"another release", []))

    assert list(tmp_path.iterdir()) == []


def flaky_downloader(failures, calls):
    def fake_download(directory):
        calls.append(directory)
        if len(calls) <= failures:
            (directory / "partial.csv").write_bytes(CONTENT[:5])
            raise ConnectionError("connection broken")
        path = directory / "downloaded.csv"
        path.write_bytes(CONTENT)
        return path

    return fake_download


def test_broken_connection_is_retried(tmp_path):
    destination = tmp_path / "results.csv"
    calls = []

    fetch(destination, DIGEST, flaky_downloader(2, calls))

    assert destination.read_bytes() == CONTENT
    assert len(calls) == 3
    assert len({call.name for call in calls}) == 3
    assert list(tmp_path.iterdir()) == [destination]


def test_download_gives_up_after_three_broken_connections(tmp_path):
    destination = tmp_path / "results.csv"
    calls = []

    with pytest.raises(ConnectionError):
        fetch(destination, DIGEST, flaky_downloader(3, calls))

    assert len(calls) == 3
    assert list(tmp_path.iterdir()) == []
