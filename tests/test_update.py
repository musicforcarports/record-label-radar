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

    def test_comedy_window(self):
        today = update.dt.date(2026, 12, 16)
        rec = update.album_record
        records = [
            rec("First", "Comic — Title", "https://example.org/1", "2026-12-08"),
            rec("Second", "COMIC - Title", "https://example.org/2", "2026-12-08"),
            rec("First", "Comic — Older", "https://example.org/3", "2026-09-17"),
            rec("First", "Comic — Next", "https://example.org/4", "2026-12-17"),
            rec("First", "Comic — Newest", "https://example.org/5", "2026-12-16"),
            rec(
                "First", "Comic — Skit - Single", "https://example.org/6", "2026-12-13"
            ),
            rec("First", "Comic — Last day", "https://example.org/7", "2026-09-18"),
            {"group": "comedy", "title": "Undated"},
            {"group": "music", "title": "Not comedy"},
        ]
        out = update.recent_albums(records, today)
        self.assertEqual(
            [x["title"] for x in out],
            ["Comic — Newest", "Comic — Title", "Comic — Last day"],
        )
        self.assertEqual(records[0]["id"], records[1]["id"])

    def test_starter_only_on_first_run(self):
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d, patch.object(update, "ROOT", Path(d)):
            p = Path(d, "jazz-cache.json")
            Path(d, "radar-starter.json").write_text('{"jazz":{"initial":1}}')
            self.assertEqual(update.read_catalog(p), {"initial": 1})
            p.write_text('{"new":2}')
            self.assertEqual(update.read_catalog(p), {"new": 2})
            p.write_text("{}")
            self.assertEqual(update.read_catalog(p), {})

    def test_store_cleanup(self):
        s = dict(name="Stand Up! Records", slug="stand-up")
        old = update.entry(s, "Dad-style baseball hat", "https://example.com/cap")
        album = update.entry(
            s, "David Cross - Bigger and Blackerer", "https://example.com/lp"
        )
        self.assertEqual(list(update.visible(s, [old, album])), [album])

    def test_album_cache(self):
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d, patch.object(
            update, "OUT", Path(d)
        ), patch.object(update, "ROOT", Path(d)):
            date = update.NOW.date().isoformat()
            first = update.album_record(
                "A", "One — Record", "https://test.example/a", date
            )
            second = update.album_record(
                "B", "Other — Special", "https://test.example/b", date
            )
            jobs = {
                "https://test.example/a": ("A", "first"),
                "https://test.example/b": ("B", "second"),
            }
            with patch.object(
                update, "album_candidates", return_value=jobs
            ), patch.object(
                update,
                "album_details",
                side_effect=[{"album": first}, {"album": second}],
            ):
                results = update.comedy_albums([], [])
                self.assertEqual(len(results), 2)
            with patch.object(update, "album_candidates", return_value={}):
                self.assertEqual(results, update.comedy_albums([], []))
            station = dict(
                name="New Comedy Albums",
                slug="comedy",
                genre="Comedy",
                aggregate=True,
                url="https://example.org/",
            )
            update.write_feed(station, results, "https://example.org")
            root = ET.parse(Path(d) / "comedy.xml")
            self.assertEqual(root.findtext("channel/title"), "New Comedy Albums")
            self.assertEqual(
                set(n.text for n in root.findall("channel/item/category")), {"A", "B"}
            )
            with self.assertRaises(ValueError):
                update.write_feed(
                    station, [dict(first, group="music")], "https://example.org"
                )

    def test_jazz_balance(self):
        day = update.dt.date(2026, 12, 16)
        records = []
        for label in update.JAZZ_LABELS:
            for i in range(7):
                records.append(
                    update.jazz_item(
                        label,
                        "audio" if i < 4 else "reissue",
                        f"{label} — Album {i}",
                        "https://example.com/album",
                        (day - update.dt.timedelta(days=i)).isoformat(),
                    )
                )
        records.append(
            update.jazz_item(
                "Blue Note",
                "audio",
                "Band — Future",
                "https://example.com/album",
                "2026-12-17",
            )
        )
        out = update.balanced_jazz(records + records, day)
        self.assertEqual(len(out), 20)
        self.assertEqual(len(set(e["id"] for e in out)), 20)
        for label in update.JAZZ_LABELS:
            self.assertEqual(sum(e["label"] == label for e in out), 4)
        self.assertEqual(
            sum(e["kind"] == "reissue" and e["label"] == "Blue Note" for e in out), 2
        )
        self.assertFalse(any("Future" in e["title"] for e in out))
        self.assertIsNone(
            update.jazz_item(
                "ECM",
                "ecm",
                "Artist — Ambient Soundscapes",
                "https://example.com/u",
                "2026-10-10",
            )
        )
        self.assertEqual(
            update.balanced_jazz(records, day + update.dt.timedelta(days=400)), []
        )

    def test_jazz_outage(self):
        import tempfile
        from unittest.mock import patch

        day = update.NOW.date()
        with tempfile.TemporaryDirectory() as d, patch.object(
            update, "OUT", Path(d)
        ), patch.object(update, "ROOT", Path(d)):
            seed = update.jazz_item(
                "ECM", "ecm", "Quartet — Live", "https://example.com/x", day.isoformat()
            )
            Path(d, "jazz-cache.json").write_text(
                json.dumps({"https://example.com/x": {"record": seed}})
            )
            with patch.object(
                update, "fetch", side_effect=ValueError("simulated outage")
            ):
                self.assertEqual(update.jazz_albums([]), [seed])

    def test_migration_and_failure(self):
        import tempfile
        from unittest.mock import patch

        sources = json.loads((update.ROOT / "sources.json").read_text())

        def mock_collect(s):
            url = "https://test.example/" + s["slug"]
            return [update.entry(s, "Artist & Band — Test record", url)], ""

        with tempfile.TemporaryDirectory() as d, patch.object(
            update, "OUT", Path(d)
        ), patch.object(update, "album_candidates", return_value={}), patch.object(
            update, "jazz_jobs", return_value={}
        ), patch.object(
            update, "fetch", side_effect=RuntimeError("offline")
        ):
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
                {s["slug"] + ".xml" for s in sources} | {"comedy.xml", "jazz.xml"},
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
