from tqa.catalog import read_price_list
from tqa.destinations import resolve

OFFERS = read_price_list()


def test_an_italian_place_name_becomes_the_price_list_name():
    assert resolve("Rodi", OFFERS) == ["Rhodes"]


def test_a_country_gives_every_place_in_it():
    assert set(resolve("Grecia", OFFERS)) == {"Rhodes", "Crete", "Santorini"}


def test_a_name_inside_a_sentence_is_found():
    assert resolve("a week in Costa del Sol", OFFERS) == ["Costa del Sol"]


def test_a_place_we_do_not_sell_gives_nothing():
    assert resolve("Giappone", OFFERS) == []
    assert resolve("", OFFERS) == []


def test_a_word_inside_another_word_does_not_match():
    assert resolve("splitting the bill", OFFERS) == []  # not Split
