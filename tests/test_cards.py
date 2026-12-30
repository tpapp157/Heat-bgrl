from heat.cards import CORE_CARDS, HEAT, STRESS, CardType, start_deck


def by(attr):
    return [c.name for c in CORE_CARDS if getattr(c, attr)]


def test_the_core_table():
    assert [c.name for c in CORE_CARDS] == ["1", "2", "3", "4", "0", "5", "Stress", "Heat"]
    assert [c.speeds for c in CORE_CARDS] == [(1,), (2,), (3,), (4,), (0,), (5,), (), ()]
    assert (CORE_CARDS[STRESS].name, CORE_CARDS[HEAT].name) == ("Stress", "Heat")


def test_attributes():
    assert by("speed_symbol") == by("basic") == ["1", "2", "3", "4"]        # not 0 and 5
    assert by("playable") == ["1", "2", "3", "4", "0", "5", "Stress"]
    assert by("discardable") == ["1", "2", "3", "4", "0", "5"]
    assert [c.name for c in CORE_CARDS if c.symbols.get("flip")] == ["Stress"]


def test_start_deck():
    assert start_deck(3) == [3, 3, 3, 3, 1, 1, 3, 1]
    assert sum(start_deck(3)) == 18
    assert start_deck(2)[STRESS] == 2                       # Mexico


def test_the_table_can_grow():
    six = CardType("6", (6,), copies=1)
    assert start_deck(3, CORE_CARDS + (six,)) == start_deck(3) + [1]
