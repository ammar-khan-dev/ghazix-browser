from urllib.parse import parse_qs, urlparse

import pytest
from core.address import destination
from database.database_manager import DatabaseManager


@pytest.mark.parametrize("value,host", [
    ("google.com", "google.com"), ("https://github.com", "github.com"),
    ("youtube.com", "youtube.com"), (" python.org ", "python.org"),
    ("localhost:8080/path", "localhost"), ("https://example.org/a b","example.org"),
])
def test_address(value, host):
    assert destination(value).host() == host


@pytest.mark.parametrize("value", ["python oop programming", "C++ & OOP?", "3.11 python", "اردو"])
def test_search(value):
    parsed = urlparse(bytes(destination(value).toEncoded()).decode())
    assert parsed.netloc == "www.google.com"
    assert parse_qs(parsed.query) == {"q": [value]}


@pytest.mark.parametrize("value", ["", "http://", "file:///c:/secret", "javascript:alert(1)",
                                    "https://user:pass@host.com", "https://bad host.com"])
def test_invalid(value):
    with pytest.raises(ValueError):
        destination(value)


def test_shortcuts(tmp_path):
    path = tmp_path / "links.sqlite"
    db = DatabaseManager(path)
    db.save("Ali's link", "https://example.org")
    db.save("Ali's link", "https://example.com")
    assert DatabaseManager(path).shortcuts() == [("Ali's link", "https://example.com")]
    with pytest.raises(ValueError):
        destination("just words", False)
