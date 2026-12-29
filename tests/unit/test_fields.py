"""Each field keeps only its value, not the sentence (29 Dec: since = "I thought it has been some past three days")."""
import pytest

from app.core.fields import clean_place, clean_since


@pytest.mark.parametrize(("said", "value"), [
    ("I thought it has been some past three days", "3 days"),
    ("3 days ago", "3 days"), ("for five days", "5 days"), ("since 2 months", "2 months"),
    ("two weeks back", "2 weeks"), ("since last week", "1 week"), ("a few days", "a few days"),
    ("many days", "many days"), ("for a long time", "a long time"), ("today morning", "today"),
    ("पाच दिवसांपासून", "5 days"), ("दोन-तीन दिवस झाले", "3 days"), ("आठवडाभर", "1 week"),
    ("गेल्या महिन्यापासून", "1 month"), ("१० दिवस", "10 days"), ("काल पासून", "1 day"),
    ("तीन दिन से", "3 days"), ("कल से", "1 day"), ("पिछले हफ्ते से", "1 week"), ("एक साल से", "1 year"),
])
def test_since_keeps_only_the_time(said, value):
    assert clean_since(said) == value


@pytest.mark.parametrize("said", ["Thank you", "", None, "it is very bad", "हो"])
def test_since_without_a_time_is_left_empty(said):
    assert clean_since(said) is None


@pytest.mark.parametrize(("said", "value"), [
    ("Village Gurgaon University", "Gurgaon University"), ("it is kapshi", "Kapshi"), ("Kapshi village", "Kapshi"),
    ("ward 12", "Ward 12"), ("Shivaji Nagar", "Shivaji Nagar"), ("माझे गाव कापशी आहे", "कापशी"),
    ("कौपशी गाँव", "कौपशी"), ("मेरा गाँव बोधडी है", "बोधडी"),
])
def test_place_keeps_only_the_name(said, value):
    assert clean_place(said) == value


@pytest.mark.parametrize("said", ["Thank you", "it is my village", "हो जी", None])
def test_place_without_a_name_is_left_empty(said):
    assert clean_place(said) is None
