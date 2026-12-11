import pytest

from cycling_ratings.ingest.wikipedia import (
    TEST_SEASON_PAGES,
    Busy,
    CacheError,
    Client,
    ForbiddenTitleError,
    collect,
    season_of,
)


@pytest.mark.parametrize(
    ("title", "season"),
    [
        ("2015 Milan–San Remo", 2015),
        ("2009–10 UCI Asia Tour", 2010),
        ("2019–20 UCI Asia Tour", 2020),
        ("Milan–San Remo", None),
        ("List of 2015 races", None),
    ],
)
def test_a_title_belongs_to_the_season_it_starts_with(title, season):
    assert season_of(title) == season


class FakeWiki:
    """Answers the two queries of the collector from a small set of pages."""

    def __init__(self, pages=None, redirects=None):
        self.pages = pages or {}
        self.redirects = redirects or {}
        self.sent = []

    def __call__(self, params):
        self.sent.append(params)
        if "revids" in params:
            wanted = {int(revid) for revid in params["revids"].split("|")}
            titles = [t for t, (revid, _) in self.pages.items() if revid in wanted]
        else:
            titles = params["titles"].split("|")
        if params["prop"] == "info":
            followed = [
                {"from": title, "to": self.redirects[title]}
                for title in titles
                if title in self.redirects
            ]
            targets = [self.redirects.get(title, title) for title in titles]
            pages = [
                {"title": title} if title in self.pages else {"title": title, "missing": True}
                for title in targets
            ]
            return {"query": {"redirects": followed, "pages": pages}}
        return {
            "query": {
                "pages": [
                    {
                        "title": title,
                        "revisions": [
                            {
                                "revid": self.pages[title][0],
                                "timestamp": "2026-01-01T00:00:00Z",
                                "slots": {"main": {"content": self.pages[title][1]}},
                            }
                        ],
                    }
                    for title in titles
                ]
            }
        }

    def content_requests(self):
        return [params for params in self.sent if params["prop"] == "revisions"]


def client(send):
    return Client(send, sleep=lambda seconds: None)


def test_pages_are_returned_by_the_title_that_was_asked(tmp_path):
    wiki = FakeWiki(pages={"2015 Milan–San Remo": (7, "text")})

    pages = collect(["2015 Milan–San Remo", "2015 Nowhere"], client(wiki), tmp_path)

    assert pages["2015 Milan–San Remo"].text == "text"
    assert pages["2015 Milan–San Remo"].revid == 7
    assert pages["2015 Nowhere"] is None


@pytest.mark.parametrize(
    "title", ["2021 Tour de France", "2020–21 UCI Asia Tour", "Tour de France"]
)
def test_a_title_outside_the_past_seasons_is_never_sent(tmp_path, title):
    wiki = FakeWiki()

    with pytest.raises(ForbiddenTitleError):
        collect(["2015 Milan–San Remo", title], client(wiki), tmp_path)

    assert wiki.sent == []


@pytest.mark.parametrize("target", ["Milan–San Remo", "2016 Milan–San Remo", "2021 Milan–San Remo"])
def test_the_content_of_a_redirect_to_another_season_is_never_asked(tmp_path, target):
    wiki = FakeWiki(pages={target: (7, "text")}, redirects={"2015 Milan–San Remo": target})

    pages = collect(["2015 Milan–San Remo"], client(wiki), tmp_path)

    assert pages == {"2015 Milan–San Remo": None}
    assert wiki.content_requests() == []


def test_a_redirect_within_the_season_is_followed(tmp_path):
    wiki = FakeWiki(
        pages={"2015 Milan–San Remo": (7, "text")},
        redirects={"2015 Milano-Sanremo": "2015 Milan–San Remo"},
    )

    pages = collect(["2015 Milano-Sanremo"], client(wiki), tmp_path)

    assert pages["2015 Milano-Sanremo"].title == "2015 Milan–San Remo"


def test_a_cached_page_is_not_asked_again(tmp_path):
    titles = ["2015 Milan–San Remo", "2015 Nowhere"]
    collect(titles, client(FakeWiki(pages={titles[0]: (7, "text")})), tmp_path)
    second = FakeWiki()

    pages = collect(titles, client(second), tmp_path)

    assert second.sent == []
    assert pages[titles[0]].text == "text"
    assert pages[titles[1]] is None


def test_a_cached_page_that_changed_on_disk_is_refused(tmp_path):
    title = "2015 Milan–San Remo"
    collect([title], client(FakeWiki(pages={title: (7, "text")})), tmp_path)
    (tmp_path / "pages" / "7.wiki").write_text("edited", encoding="utf-8")

    with pytest.raises(CacheError):
        collect([title], client(FakeWiki()), tmp_path)


def test_a_pinned_title_is_asked_by_its_revision(tmp_path):
    title = "2015 Milan–San Remo"
    wiki = FakeWiki(pages={title: (7, "text")})

    pages = collect(
        [title, "2015 Nowhere"], client(wiki), tmp_path, pins={title: 7, "2015 Nowhere": None}
    )

    assert pages[title].text == "text"
    assert [params["revids"] for params in wiki.sent] == ["7"]


def test_a_busy_server_is_asked_again_after_a_growing_wait():
    answers = [Busy(None), Busy(30), {"query": {}}]
    waits = []

    def send(params):
        answer = answers.pop(0)
        if isinstance(answer, Busy):
            raise answer
        return answer

    list(Client(send, pause=1, sleep=waits.append).query({"prop": "info"}))

    assert waits == [1, 5, 1, 30, 1]


def test_a_server_that_stays_busy_stops_the_collection():
    def send(params):
        raise Busy(None)

    with pytest.raises(Busy):
        list(client(send).query({"prop": "info"}))


def test_a_long_answer_is_read_to_the_end():
    sent = []

    def send(params):
        sent.append(params)
        if "rvcontinue" in params:
            return {"query": {"pages": [2]}}
        return {"query": {"pages": [1]}, "continue": {"rvcontinue": "x", "continue": "||"}}

    answers = list(client(send).query({"prop": "revisions"}))

    assert [answer["query"]["pages"] for answer in answers] == [[1], [2]]
    assert sent[1]["rvcontinue"] == "x"


def test_the_test_season_is_collected_only_when_it_is_asked_for(tmp_path):
    wiki = FakeWiki(pages={"2021 Tour de France": (9, "text"), "2015 Milan–San Remo": (7, "t")})

    pages = collect(["2021 Tour de France"], client(wiki), tmp_path, seasons=TEST_SEASON_PAGES)

    assert pages["2021 Tour de France"].revid == 9
    with pytest.raises(ForbiddenTitleError):
        collect(["2015 Milan–San Remo"], client(wiki), tmp_path, seasons=TEST_SEASON_PAGES)
