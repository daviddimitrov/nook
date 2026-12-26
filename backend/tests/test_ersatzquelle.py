import io
import json

import pytest

import buecher

VOLUMES = buecher.openlibrary_volumes  # echte Funktion, die Fixture ersetzt sie sonst


@pytest.mark.parametrize("q, param", [("Shining King", "q=Shining+King"), ("isbn:3404", "isbn=3404")])
def test_open_library_treffer_in_google_form(monkeypatch, q, param):
    doc = {
        "key": "/works/OL81633W",
        "title": "The Shining",
        "author_name": ["Stephen King"],
        "first_publish_year": 1977,
        "language": ["eng", "ger"],
        "editions": {"docs": [{"title": "Shining. Roman.", "language": ["ger"], "cover_i": 7}]},
    }
    urls = []

    def urlopen(req, timeout):
        urls.append(req.full_url)
        return io.BytesIO(json.dumps({"docs": [doc]}).encode())

    monkeypatch.setattr(buecher.urllib.request, "urlopen", urlopen)
    hit = buecher.volume(VOLUMES(q=q)[0])
    assert param in urls[0]
    assert hit["googleId"] == "OL81633W" and hit["title"] == "Shining" and hit["published"] == "1977"
    assert hit["cover"] == "https://covers.openlibrary.org/b/id/7-M.jpg"
