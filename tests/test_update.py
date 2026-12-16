import json, unittest, xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
import update


class TestRadar(unittest.TestCase):
    def test_rss(self):
        xml = b'<rss version="2.0"><channel><item><title>New Album</title><link>https://example.com/album/a?utm_source=x</link><pubDate>Fri, 11 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>'
        x = update.parse_feed({"name": "Test"}, xml, "https://example.com")[0]
        self.assertEqual(x["link"], "https://example.com/album/a")
        self.assertEqual(x["published"], "2026-12-11T10:00:00+00:00")

    def test_atom(self):
        xml = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>New Album</title><link href="/album/a"/><published>2026-12-10T14:00:00Z</published></entry></feed>'
        x = update.parse_feed({"name": "Test"}, xml, "https://example.com")[0]
        self.assertEqual(x["published"], "2026-12-10T14:00:00+00:00")

    def test_page(self):
        source = {"name": "Test", "pattern": "/album/[^/]+", "group": "comedy"}
        response = SimpleNamespace(
            url="https://example.com/music",
            content=b'<main><nav><a href="/album/ignored">Navigation</a></nav><a href="/album/a?utm=x"><h2>New album</h2></a><a href="/album/a">New album</a><a href="https://other.com/album/b">Other</a></main>',
        )
        items = update.read_page(source, response)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["group"], "comedy")
        self.assertEqual(
            items[0]["id"],
            update.entry(source, "Alternate title", "https://example.com/album/a")[
                "id"
            ],
        )

    def test_configs(self):
        sources = json.loads((update.ROOT / "sources.json").read_text())
        update.validate(sources)
        self.assertEqual(sum(s["group"] == "music" for s in sources), 10)
        self.assertEqual(sum(s["group"] == "comedy" for s in sources), 7)

    def test_label_artist_links(self):
        page = SimpleNamespace(
            url="https://example.bandcamp.com/music",
            content=b"""
        <li class="music-grid-item"><a href="https://artist.bandcamp.com/album/first?label=10">
        <p class="title">First <span class="artist-override">Singer</span></p></a></li>
        <a href="https://other.bandcamp.com/album/other">Not in the grid</a>""",
        )
        items = update.read_page(dict(name="Test", parser="bandcamp"), page)
        self.assertEqual([x["title"] for x in items], ["Singer — First"])

    def test_shop_imprints(self):
        page = SimpleNamespace(
            url="https://example.com/",
            content=b"""
        <div class="caption"><a class="h5" href="/one">Artist - Album - CD</a>
        <span class="CategoryProductItemNr">CD-SUND-1234</span></div>
        <div class="caption"><a class="h5" href="/two">Other - Excluded - LP</a>
        <span class="CategoryProductItemNr">LP-MH-1234</span></div>""",
        )
        items = update.read_page(dict(name="Sundazed", parser="sundazed"), page)
        self.assertEqual([x["title"] for x in items], ["Artist — Album"])

    def test_migration_and_failure(self):
        import tempfile
        from unittest.mock import patch

        sources = json.loads((update.ROOT / "sources.json").read_text())

        def mock_collect(s):
            url = "https://test.example/" + s["slug"]
            return [update.entry(s, "Artist & Band — Test record", url)], ""

        with tempfile.TemporaryDirectory() as d, patch.object(update, "OUT", Path(d)):
            out = Path(d)
            for filename in ["feed.xml", "comedy.xml"]:
                (out / filename).write_text("legacy")
            old = mock_collect(sources[0])[0][0]
            old.pop("version")
            old["first_seen"] = "2026-01-01T12:00:00+00:00"
            obsolete = update.entry(
                dict(name="Retired"), "Retired source", "https://example.com/retired"
            )
            (out / "state.json").write_text(json.dumps([old, obsolete]))
            with patch.object(update, "collect", side_effect=mock_collect):
                update.main()
            self.assertEqual(
                {p.name for p in out.glob("*.xml")},
                {s["slug"] + ".xml" for s in sources},
            )
            original = (out / "state.json").read_bytes()
            self.assertEqual(json.loads(original)[0]["first_seen"], old["first_seen"])
            self.assertNotIn(b"Retired", original)
            with patch.object(
                update, "collect", return_value=([], "network unavailable")
            ):
                update.main()
            self.assertEqual(original, (out / "state.json").read_bytes())
            for s in sources:
                ch = ET.parse(out / (s["slug"] + ".xml")).find("channel")
                self.assertEqual(ch.findtext("title"), s["name"])
                self.assertEqual(
                    [i.findtext("category") for i in ch.findall("item")], [s["name"]]
                )
                self.assertEqual(
                    ch.findtext("item/title"), "Artist & Band — Test record"
                )


if __name__ == "__main__":
    unittest.main()
