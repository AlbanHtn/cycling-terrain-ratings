import pytest

from cycling_ratings.riders import names_match


@pytest.mark.parametrize(
    ("file_name", "page_name", "same"),
    [
        ("Alejandro VALVERDE BELMONTE", "Alejandro Valverde", True),
        ("Simon Philip YATES", "Simon Yates", True),
        ("Primoz ROGLIC", "Primož Roglič", True),
        ("Michael MORKOV", "Michael Mørkøv", True),
        ("Adam YATES", "Simon Yates", False),
        ("Luis SANCHEZ", "Sánchez", False),
    ],
)
def test_names_match_on_their_words(file_name, page_name, same):
    assert names_match(file_name, page_name) is same
