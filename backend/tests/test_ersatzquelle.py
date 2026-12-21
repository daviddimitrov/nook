import io
import json
import urllib.error

import buecher


def test_google_faellt_aus_open_library_springt_ein(monkeypatch):
    doc = {
        "key": "/works/OL81633W",
        "title": "The Shining",
        "author_name": ["Stephen King"],
        "first_publish_year": 1977,
        "language": ["eng", "ger"],
        "editions": {"docs": [{"title": "Shining. Roman.", "language": ["ger"], "isbn": ["3404"]}]},
    }
    urls = []

    def urlopen(req, timeout):
        url = getattr(req, "full_url", req)
        urls.append(url)
        if url.startswith(buecher.API):
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
        return io.BytesIO(json.dumps({"docs": [doc]}).encode())

    monkeypatch.setattr(buecher.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(buecher, "dnb_cover", lambda isbn: f"https://portal.dnb.de/{isbn}")
    hit = buecher.volume(buecher.google(q='intitle:"Shining" inauthor:"Stephen King"', maxResults=5)[0])
    assert "title=Shining" in urls[1] and "author=Stephen+King" in urls[1]
    assert hit["googleId"] == "OL81633W" and hit["title"] == "Shining" and hit["cover"] == "https://portal.dnb.de/3404"
    assert hit["published"] == "1977"
