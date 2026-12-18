from __future__ import annotations
import concurrent.futures, datetime as dt, hashlib, html, json, os, re
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit, urlencode
from email.utils import format_datetime, parsedate_to_datetime
import xml.etree.ElementTree as ET
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "public"
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
HEADERS = {
    "User-Agent": "RecordLabelRadar/2.0 (personal release discovery)",
    "Accept": "application/rss+xml, application/atom+xml, text/html, application/xml;q=0.9, */*;q=0.5",
}


def compact(t):
    return " ".join(
        re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", t or "").split()
    )


def clean(t):
    if re.search(r"</?[a-zA-Z][^>]*>", t or ""):
        return compact(BeautifulSoup(t, "html.parser").get_text(" ", strip=True))
    return compact(t)


def txt(node):
    return compact(node.get_text(" ", strip=True)) if node else ""


def canonical(url):
    u = urlsplit(url)
    return urlunsplit(
        (u.scheme.lower(), u.netloc.lower(), u.path.rstrip("/") or "/", "", "")
    )


def fetch(url, *, short=False):
    attempts = 1 if short else 2
    for attempt in range(attempts):
        try:
            r = requests.get(url, headers=HEADERS, timeout=(6, 12) if short else (18, 30))
            r.raise_for_status()
            return r
        except (requests.Timeout, requests.ConnectionError):
            if attempt == attempts - 1:
                raise


def entry(source, title, link, summary="", date=None):
    link = canonical(link)
    if not link.startswith(("https://", "http://")) or not title or len(title) < 1:
        return None
    return dict(
        version=2,
        id=hashlib.sha256((source["name"] + "\n" + link).encode()).hexdigest(),
        label=source["name"],
        group=source.get("group", "music"),
        title=clean(title),
        link=link,
        summary=clean(summary)[:500],
        published=date,
        first_seen=NOW.isoformat(),
    )


def parse_feed(source, content, base_url):
    root = ET.fromstring(content)
    kind = root.tag.split("}")[-1].lower()
    if kind not in ("rss", "feed", "rdf"):
        raise ValueError("Not an RSS/Atom feed")

    def name(node):
        return node.tag.split("}")[-1].lower()

    def field(node, *keys):
        for key in keys:
            for child in node:
                if name(child) == key:
                    return "".join(child.itertext()).strip()
        return ""

    items = []
    for e in [n for n in root.iter() if name(n) in ("entry", "item")][:25]:
        link = ""
        for child in e:
            if name(child) == "link" and child.get("rel", "alternate") == "alternate":
                link = child.get("href") or (child.text or "").strip()
                if link:
                    break
        stamp = field(e, "pubdate", "published", "date", "updated")
        date = None
        if stamp:
            try:
                try:
                    d = parsedate_to_datetime(stamp)
                except (ValueError, TypeError):
                    d = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                date = (
                    (d if d.tzinfo else d.replace(tzinfo=UTC))
                    .astimezone(UTC)
                    .isoformat()
                )
            except (ValueError, TypeError, OverflowError):
                pass
        if link:
            item = entry(
                source,
                field(e, "title"),
                urljoin(base_url, link),
                field(e, "summary", "description", "content", "encoded"),
                date,
            )
            if item:
                items.append(item)
    return items


def bandcamp(page, url):
    # A label's release grid can link to the artist's own domain.
    for card in page.select("li.music-grid-item"):
        a = card.select_one("a[href]")
        title = card.select_one(".title")
        if not a or not title:
            continue
        link = urljoin(url, a["href"])
        if not re.fullmatch(r"/(album|track)/[^/]+/?", urlsplit(link).path):
            continue
        artist = title.select_one(".artist-override")
        by = txt(artist.extract()) if artist else ""
        yield link, " — ".join(filter(None, [by, txt(title)]))


def blue_note(page, url):
    for card in page.select(".release-entry"):
        a = card.select_one(".entry-media a[href]")
        heading = card.select_one(".post-name")
        if a and heading:
            artists = [txt(n.extract()) for n in heading.select("a")]
            title = re.sub(r"(\s*[-–—]\s*)+$", "", txt(heading))
            yield urljoin(url, a["href"]), " — ".join(
                filter(None, [", ".join(artists), title])
            )


def drag_city(page, url):
    for card in page.select(".product"):
        a = card.select_one('h3 a[href*="/products/"]')
        if a and txt(a):
            yield urljoin(url, a["href"]), " — ".join(
                filter(None, [txt(card.select_one("h2")), txt(a)])
            )


def sundazed(page, url):
    # The store also sells other imprints. Only accept its own catalog numbers.
    for card in page.select(".caption"):
        a = card.select_one("a.h5[href]")
        code = txt(card.select_one(".CategoryProductItemNr"))
        if not a or not re.search(r"\bSUND-\d+", code, re.I):
            continue
        parts = txt(a).split(" - ")
        if len(parts) < 2:
            continue
        artist, album = parts[:2]
        if ", " in artist:
            surname, given = artist.split(", ", 1)
            first, sep, rest = given.partition(" and ")
            artist = first + " " + surname + sep + rest
        yield urljoin(url, a["href"]), artist + " — " + album


def listing(page, url, source):
    area = page.select_one("main, [role=main], #main, #content") or page
    if source.get("selector"):
        area = page
    for a in area.select(source.get("selector", "a[href]")):
        if a.find_parent(["nav", "header", "footer"]):
            continue
        link = urljoin(url, a["href"])
        target = urlsplit(link)
        if target.netloc.removeprefix("www.") != urlsplit(url).netloc.removeprefix(
            "www."
        ):
            continue
        if not re.search(source["pattern"], target.path.rstrip("/"), re.I):
            continue
        if source.get("exclude") and re.search(source["exclude"], target.path, re.I):
            continue
        n = a.select_one(
            source.get("title_selector", "h1,h2,h3,h4,h5,.product-item-link,.title")
        )
        if source.get("title_selector") and not n:
            continue
        title = txt(n or a)
        title = re.sub(r"\s+\$\d+(?:\.\d+)?(?:\s+.*)?$", "", title)
        if not title or title.startswith("http") or len(title) > 300:
            continue
        if source.get("slug") == "grapefruit":
            title = re.sub(
                r",?\s+(?:\d+)?CD(?:s)?(?:\s+Box Set)?$", "", title, flags=re.I
            )
            title = title.replace(": ", " — ", 1)
        yield link, title


PARSERS = {
    "bandcamp": bandcamp,
    "blue_note": blue_note,
    "drag_city": drag_city,
    "sundazed": sundazed,
}


def read_page(source, response):
    page = BeautifulSoup(response.content, "html.parser", from_encoding="utf-8")
    parser = PARSERS.get(source.get("parser"))
    pairs = (
        parser(page, response.url) if parser else listing(page, response.url, source)
    )
    unique = {}
    for link, title in pairs:
        if not urlsplit(link).hostname:
            continue
        item = entry(source, title, link)
        if item and item["title"]:
            unique.setdefault(item["id"], item)
    return list(unique.values())[:36]


def collect(source):
    try:
        r = fetch(source.get("feed", source["url"]))
        items = (
            parse_feed(source, r.content, r.url)
            if source.get("feed")
            else read_page(source, r)
        )
        if items:
            return items, ""
        return [], "No matching releases on this check."
    except Exception as exc:
        return [], compact(str(exc))[:180]


def when(item):
    return item.get("published") or item["first_seen"]


def validate(sources):
    names, slugs = set(), set()
    if not sources:
        raise ValueError("No sources configured")
    for s in sources:
        slug = s["slug"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug in (
            "feed",
            "comedy",
            "jazz",
        ):
            raise ValueError("Invalid feed name: " + slug)
        if s["name"] in names or slug in slugs:
            raise ValueError("Duplicate name or URL: " + slug)
        if s["parser"] not in (*PARSERS, "listing", "rss") or s["group"] not in (
            "music",
            "comedy",
        ):
            raise ValueError("Unknown parser or group")
        names.add(s["name"])
        slugs.add(slug)


def merge(source, fresh, old):
    # Keep the original GUID and discovery time for matching links.
    prior = {x["id"]: x for x in old if x["label"] == source["name"]}
    for item in fresh:
        assert item["label"] == source["name"]
        prev = prior.get(item["id"])
        if prev:
            item["first_seen"] = prev["first_seen"]
            item["published"] = item["published"] or prev.get("published")
        prior[item["id"]] = item
    return sorted(prior.values(), key=when, reverse=True)[:200]


def is_merch(source, item):
    if source["slug"] != "stand-up":
        return False
    return bool(
        re.search(
            r"\b(?:hat|hoodie|t-shirt|sticker|comic book|parody tract|pin set|bag of mystery)\b",
            item["title"],
            re.I,
        )
    )


def visible(source, history):
    current = [x for x in history if x.get("version") == 2]
    # Keep legacy state for migration, but avoid publishing old shop navigation,
    # catalog codes and dated news headings as new albums.
    if not current:
        current = [x for x in history if legacy_release(source, x)]
    seen = set()
    for item in current:
        assert item["label"] == source["name"]
        if is_merch(source, item):
            continue
        key = re.sub(r"\W+", " ", item["title"].casefold()).strip() or item["id"]
        if key not in seen:
            seen.add(key)
            yield item


def legacy_release(source, item):
    slug = source["slug"]
    if slug in ("sundazed", "omnivore"):
        return False
    if slug == "drag-city":
        return bool(re.search(r"/news/\d{4}-\d\d-\d\d-", item["link"]))
    if slug == "stand-up" and re.search(source["exclude"], item["link"], re.I):
        return False
    return not item["title"].startswith("http")


def base_url():
    configured = os.getenv("SITE_URL", "").strip().rstrip("/")
    if configured:
        return configured
    owner, repo = os.getenv(
        "GITHUB_REPOSITORY", "musicforcarports/record-label-radar"
    ).split("/", 1)
    return "https://" + owner.lower() + ".github.io/" + repo


ATOM = "http://www.w3.org/2005/Atom"
ET.register_namespace("atom", ATOM)


# The combined station uses dated audio releases, never discovery dates.
COMEDY_DAYS = 180
COMEDY_LIMIT = 100
AUDIO_URL = "https://800poundgorillamedia.com/audio-releases/"
PGF_MUSIC = "https://pgfrecords.bandcamp.com/music"
COMEDY_CHART = "https://www.popvortex.com/music/charts/comedy-albums.php"
COMEDY_DYNAMICS = "https://www.comedydynamics.com/catalog/"
EXTRA_BANDCAMP = {
    "Burn This Records": "https://burnthisrecords.bandcamp.com/music",
    "Rhizome / Helium Comedy": "https://rhizomecomedy.bandcamp.com/music",
}
EXTRA_CATALOGS = {
    "Comedy Records": "https://www.comedyrecords.ca/home/label",
    "Goat Song Records": "https://goatsongrecords.com/releases",
}
# Broad searches are supplemental: only Apple-tagged, dated audio albums qualify.
COMEDY_QUERIES = (
    "standup comedy", "stand up comedy", "comedy special",
    "Comedy Dynamics", "Comedy Records", "Helium Comedy Records",
    "Rhizome Comedy", "Goat Song Records", "Burn This Records",
)
# Artist searches supplement labels whose release pages are largely images.
# Rotate a small group daily, keeping dated matches in the same persistent cache.
COMEDY_ARTISTS = (
    "Neal Brennan", "Michelle Wolf", "Patton Oswalt", "Margaret Cho",
    "Drew Lynch", "Jim Jefferies", "Sammy Obeid", "Jena Friedman",
    "Arj Barker", "D.L. Hughley", "Robert Hawkins", "Emo Philips",
    "Sophia Johnson", "Callum O'Neil", "Daniel Woodrow", "Kate Davis",
)
# Known audio albums checked on Apple Music or Bandcamp in December 2026.
# These are release dates, not discovery dates; the normal window expires them.
COMEDY_SEEDS = (
    ("Comedy Dynamics", "Zack Lyman — Delightful", "https://music.apple.com/us/album/delightful/6779362158", "2026-07-03"),
    ("Comedy Dynamics", "Bob the Drag Queen — At Caroline's NYC", "https://music.apple.com/us/album/at-carolines-nyc/6774734686", "2026-06-26"),
    ("Comedy Dynamics", "Anthony Rodia — Laugh Till It Hurts", "https://music.apple.com/us/album/laugh-till-it-hurts/6794038261", "2026-08-07"),
    ("Comedy Dynamics", "J. Will — Keepin' It Will", "https://music.apple.com/us/album/keepin-it-will/6817491508", "2026-10-23"),
    ("Comedy Dynamics", "Chris Alan — Gotta Be Honest", "https://music.apple.com/us/album/gotta-be-honest/6826405685", "2026-11-06"),
    ("Goat Song Records", "Neal Brennan — Blocks", "https://music.apple.com/us/album/blocks/6828022707", "2026-11-02"),
    ("Stark Raving Black", "Ophira Eisenberg — I Used to Be Nicer", "https://music.apple.com/us/album/bad-mom/6780573297?i=6780573378", "2026-07-15"),
    ("Blonde Medicine", "Ryan Sickler — Live & Alive", "https://music.apple.com/us/album/live-alive/6825842690", "2026-10-23"),
    ("Blonde Medicine", "Punkie Johnson — Long Tiddie, Short Story", "https://music.apple.com/us/album/long-tiddie-short-story/6824983070", "2026-11-13"),
    ("Git-R-Done Records", "Tammy Pescatelli — Mrs. Saturday Night", "https://music.apple.com/us/album/mrs-saturday-night/6786468134", "2026-08-11"),
    ("iTunes Comedy Chart", "Demetri Martin — Standup Comedy for Christmas", "https://music.apple.com/us/album/standup-comedy-for-christmas/6828999039", "2026-11-28"),
    ("Viva Pictures", "Chad Daniels — Empty Nester", "https://music.apple.com/us/album/empty-nester/6839310763", "2026-11-14"),
    ("800 Pound Gorilla", "Nikki Glaser — Good Girl", "https://music.apple.com/us/album/good-girl/6798360504", "2026-08-14"),
    ("Burn This Records", "Reid Pegram — Thick Moranis", "https://burnthisrecords.bandcamp.com/album/thick-moranis-2", "2026-12-04"),
    ("Burn This Records", "Katie Novotny — Son of Your Dreams", "https://burnthisrecords.bandcamp.com/album/son-of-your-dreams", "2026-10-02"),
    ("Burn This Records", "Sal Calanni — Mental Spillness", "https://burnthisrecords.bandcamp.com/album/mental-spillness", "2026-07-10"),
)



def album_key(title):
    import unicodedata

    plain = unicodedata.normalize("NFKD", title.casefold().replace("&", " and "))
    return "".join(c for c in plain if c.isalnum())


def album_record(label, title, url, stamp):
    date = dt.date.fromisoformat(stamp[:10])
    key = album_key(title)
    return dict(
        label=label,
        title=compact(title),
        link=canonical(url),
        id=hashlib.sha256(("comedy-album:" + key).encode()).hexdigest(),
        group="comedy",
        published=date.isoformat() + "T00:00:00+00:00",
        summary=f'{title} • {label} • Released {date.strftime("%B %d, %Y")}',
    )


def apple_album_id(url):
    parts = urlsplit(url or "")
    if parts.hostname not in ("music.apple.com", "itunes.apple.com", "geo.music.apple.com"):
        return ""
    if "/album/" not in parts.path:
        return ""
    # A track deep link still names its parent album in the path.
    match = re.search(r"/(?:id)?(\d+)/?$", parts.path)
    return match[1] if match else ""


def unwanted_comedy(title):
    return bool(re.search(
        r"(?:\b(?:single|ep)\b|\((?:single|ep)\))\s*$|\b(?:podcasts?|trailers?|audiobooks?|sound effects|soundtrack|karaoke version|teaser)\b",
        title or "", re.I
    ))


def recent_albums(records, today):
    unique = {}
    for x in records:
        if not x or x.get("group") != "comedy" or not x.get("published"):
            continue
        try:
            days = (today - dt.date.fromisoformat(x["published"][:10])).days
        except (TypeError, ValueError):
            continue
        if not 0 <= days < COMEDY_DAYS:
            continue
        key = album_key(x["title"])
        if not key or unwanted_comedy(x["title"]):
            continue
        old = unique.get(key)
        # Prefer directly playable album links and known label attribution.
        def rank(rec):
            return (bool(apple_album_id(rec["link"])), not rec["label"].startswith(("iTunes ", "Apple Music ")))
        if old is None or rank(x) > rank(old) or (rank(x) == rank(old) and x["published"] < old["published"]):
            unique[key] = x
    # A chart link and a label link can refer to the same Apple Music album
    # even if artist/title punctuation differs.
    by_id = {}
    for x in unique.values():
        key = apple_album_id(x["link"]) or album_key(x["title"])
        old = by_id.get(key)
        if old is None or (old["label"].startswith(("iTunes ", "Apple Music ")) and not x["label"].startswith(("iTunes ", "Apple Music "))):
            by_id[key] = x
    return sorted(
        by_id.values(),
        key=lambda x: (
            -dt.date.fromisoformat(x["published"][:10]).toordinal(),
            x["title"].casefold(),
        ),
    )[:COMEDY_LIMIT]


def apple_record(obj, label, today, title=""):
    if obj.get("collectionType") != "Album" or "comedy" not in obj.get("primaryGenreName", "").lower():
        return None
    name = obj.get("collectionName", "")
    artist = obj.get("artistName", "")
    link = obj.get("collectionViewUrl", "")
    if not name or not artist or not apple_album_id(link) or unwanted_comedy(name):
        return None
    if not isinstance(obj.get("trackCount"), int) or obj["trackCount"] < 2:
        return None
    full = artist + " — " + name
    if title:
        # Exact normalized match: no guessing the album from a partial title.
        if album_key(title) != album_key(full):
            # Apple occasionally repeats the artist name in the album title.
            if album_key(title) != album_key(name) or not album_key(name).startswith(album_key(artist)):
                return None
    try:
        rec = album_record(label, title or full, link, obj["releaseDate"])
        age = (today - dt.date.fromisoformat(rec["published"][:10])).days
    except (KeyError, ValueError, TypeError):
        return None
    return rec if 0 <= age < COMEDY_DAYS else None


def apple_search(query, label, today, exact=False):
    url = "https://itunes.apple.com/search?" + urlencode(dict(
        term=re.sub(r"\s[—–]\s", " ", query), media="music", entity="album", country="US", limit=100 if not exact else 15
    ))
    results = fetch(url, short=True).json().get("results", [])
    return [r for obj in results if (r := apple_record(obj, label, today, query if exact else ""))]


def direct_album_links(page, base):
    ids = set()
    for a in page.select("a[href]"):
        key = apple_album_id(urljoin(base, a["href"]))
        if key:
            ids.add(key)
    return ids


def expanded_catalog_jobs():
    jobs = {}
    for label, url in EXTRA_BANDCAMP.items():
        try:
            pg = BeautifulSoup(fetch(url, short=True).content, "html.parser")
            for link, title in list(bandcamp(pg, url))[:18]:
                if "/album/" in link and (urlsplit(link).hostname or "").endswith(".bandcamp.com"):
                    jobs[canonical(link)] = (label, title)
        except Exception as exc:
            print(label, "catalog unavailable:", str(exc)[:100])
    try:
        pg = BeautifulSoup(fetch(COMEDY_DYNAMICS, short=True).content, "html.parser")
        for a in pg.select('a[href*="/catalog/"]'):
            link = canonical(urljoin(COMEDY_DYNAMICS, a["href"]))
            parts = urlsplit(link)
            title = txt(a)
            if parts.hostname not in ("www.comedydynamics.com", "comedydynamics.com"):
                continue
            if not re.fullmatch(r"/catalog/[^/]+", parts.path):
                continue
            if not title or title.lower() in ("continue reading", "read more") or ":" not in title:
                continue
            jobs[link] = ("Comedy Dynamics", title.replace(": ", " — ", 1))
            if sum(v[0] == "Comedy Dynamics" for v in jobs.values()) >= 30:
                break
    except Exception as exc:
        print("Comedy Dynamics catalog unavailable:", str(exc)[:100])
    return jobs


def chart_and_label_ids():
    ids = {}
    for label, url in {"iTunes Comedy Chart": COMEDY_CHART, **EXTRA_CATALOGS}.items():
        try:
            pg = BeautifulSoup(fetch(url, short=True).content, "html.parser")
            for key in direct_album_links(pg, url):
                ids.setdefault(key, label)
        except Exception as exc:
            print(label, "discovery unavailable:", str(exc)[:100])
    return ids


def lookup_comedy_ids(ids, today):
    results = []
    for i in range(0, len(ids), 50):
        subset = list(ids)[i:i+50]
        try:
            response = fetch("https://itunes.apple.com/lookup?" + urlencode(dict(id=",".join(subset), country="US")), short=True).json()
            for obj in response.get("results", []):
                key = str(obj.get("collectionId", ""))
                if key in ids:
                    rec = apple_record(obj, ids[key], today)
                    if rec:
                        results.append(rec)
        except Exception as exc:
            print("Additional Apple lookup unavailable:", str(exc)[:100])
    return results


def supplement_comedy(cache, today, albums):
    # Keep source outages isolated and retain all dated matches in cache.
    # Cache the discovery pass for a day to avoid repeatedly hitting catalogs.
    key = "discovery:chart-and-labels"
    item = cache.get(key, {})
    if today.isoformat() >= item.get("retry", ""):
        ids = chart_and_label_ids()
        found = lookup_comedy_ids(ids, today)
        merged = dict(item.get("resolved", {}))
        merged.update({r["id"]: r for r in found})
        cache[key] = {"label": "Cross-label discovery", "retry": (today + dt.timedelta(days=1)).isoformat(), "resolved": merged}
    # Apple catalog searches add cross-label and self-released comedy.
    pivot = (today.toordinal() * 4) % len(COMEDY_ARTISTS)
    artists = tuple(COMEDY_ARTISTS[(pivot + k) % len(COMEDY_ARTISTS)] for k in range(4))
    for q in (*COMEDY_QUERIES, *artists):
        key = "discovery:search:" + q
        old = cache.get(key, {})
        if today.isoformat() < old.get("retry", ""):
            continue
        try:
            found = apple_search(q, "Apple Music discovery", today)
            merged = dict(old.get("resolved", {}))
            merged.update({r["id"]: r for r in found})
            cache[key] = {"label": "Apple Music discovery", "retry": (today + dt.timedelta(days=2)).isoformat(), "resolved": merged}
        except Exception as exc:
            print("Apple discovery unavailable:", q, str(exc)[:90])
            break
    # Resolve the existing Bandcamp titles individually, even if their old
    # album-detail cache is fresh. Avoid replacing a record on a fuzzy match.
    recent = recent_albums(albums, today)
    have_apple = {album_key(x["title"]) for x in recent if apple_album_id(x["link"])}
    pending = [x for x in recent if not apple_album_id(x["link"]) and album_key(x["title"]) not in have_apple]
    checked = 0
    for rec in pending:
        if checked >= 10:
            break
        key = "discovery:match:" + album_key(rec["title"])
        old = cache.get(key, {})
        if today.isoformat() < old.get("retry", ""):
            continue
        try:
            checked += 1
            found = apple_search(rec["title"], rec["label"], today, exact=True)
            merged = dict(old.get("resolved", {}))
            merged.update({r["id"]: r for r in found})
            cache[key] = {"label": rec["label"], "retry": (today + dt.timedelta(days=14 if found else 3)).isoformat(), "resolved": merged}
        except Exception as exc:
            print("Apple match unavailable:", rec["title"], str(exc)[:90])
            break
    for key, item in list(cache.items()):
        if not key.startswith("discovery:"):
            continue
        # Drop expired records while retaining the retry marker.
        item["resolved"] = {r["id"]: r for r in recent_albums(item.get("resolved", {}).values(), today)}



def album_candidates(history, sources):
    # News feeds often mix audio releases with video specials and tour announcements.
    # Look at the label's audio catalog when available.
    labels = {s["slug"]: s["name"] for s in sources if s["group"] == "comedy"}
    jobs = {}

    def add(slug, url, title=""):
        if slug in labels:
            jobs[canonical(url)] = (labels[slug], title)

    if "800-pound-gorilla" in labels:
        try:
            pg = BeautifulSoup(fetch(AUDIO_URL, short=True).content, "html.parser")
            cards = pg.select('a[href*="800pgr.lnk.to/"]:has(img)')
            for a in cards[:32]:
                if urlsplit(a["href"]).hostname == "800pgr.lnk.to":
                    add("800-pound-gorilla", a["href"].replace("http://", "https://"))
        except Exception as exc:
            print("Audio catalog unavailable:", str(exc)[:100])
    if "pgf" in labels:
        try:
            pg = BeautifulSoup(fetch(PGF_MUSIC, short=True).content, "html.parser")
            for url, title in list(bandcamp(pg, PGF_MUSIC))[:15]:
                if "/album/" in url and urlsplit(url).hostname.endswith(
                    ".bandcamp.com"
                ):
                    add("pgf", url, title)
        except Exception as exc:
            print("PGF catalog unavailable:", str(exc)[:100])
    for slug, host in [
        ("aspecialthing", "bandcamp.com"),
        ("blonde-medicine", "bandcamp.com"),
        ("stand-up", "standuprecords.com"),
        ("monkey-barrel", "monkeybarrelrecords.com"),
        ("comedy-bureau", "thecomedybureau.com"),
    ]:
        if slug not in labels:
            continue
        limit = 22 if host == "bandcamp.com" else 12
        for item in history:
            if item["label"] != labels[slug] or item.get("version") != 2:
                continue
            url, title = item["link"], item["title"]
            parts = urlsplit(url)
            if parts.scheme != "https" or not (
                parts.hostname == host or (parts.hostname or "").endswith("." + host)
            ):
                continue
            if host == "bandcamp.com" and not parts.path.startswith("/album/"):
                continue
            if slug == "stand-up" and (
                not re.search(r"\b(?:cd|lp|vinyl|download|8-track)\b", title, re.I)
                or re.search(
                    r"\b(?:lathe|bundle|single|boxed set|7-inch|picture disc)\b",
                    title,
                    re.I,
                )
            ):
                continue
            if slug == "comedy-bureau":
                if not re.search(r"\balbum\b", title, re.I) or not item.get(
                    "published"
                ):
                    continue
                if (
                    NOW.date() - dt.date.fromisoformat(item["published"][:10])
                ).days >= COMEDY_DAYS:
                    continue
            add(slug, url, title)
            limit -= 1
            if not limit:
                break
    jobs.update(expanded_catalog_jobs())
    return jobs


def album_details(url, label, title):
    page = BeautifulSoup(fetch(url, short=True).content, "html.parser", from_encoding="utf-8")
    band = page.select_one("script[data-tralbum]")
    if band:
        data = json.loads(band["data-tralbum"])
        cur = data.get("current") or {}
        stamp = data.get("album_release_date") or cur.get("release_date")
        if not title:
            title = compact(str(data.get("artist") or "")) + " — " + compact(str(cur.get("title") or ""))
        tracks = data.get("trackinfo")
        if stamp and cur.get("type") != "track" and not unwanted_comedy(title) and (not isinstance(tracks, list) or len(tracks) >= 2):
            return {
                "album": album_record(
                    label, title, url, parsedate_to_datetime(stamp).date().isoformat()
                )
            }
    ids = sorted(direct_album_links(page, url))
    if not ids and label == "Comedy Dynamics":
        for a in page.select("a[href]"):
            if txt(a).casefold() not in ("itunes", "apple music"):
                continue
            link = urljoin(url, a["href"])
            if urlsplit(link).hostname not in ("apple.co", "bit.ly", "music.apple.com", "itunes.apple.com"):
                continue
            try:
                key = apple_album_id(fetch(link, short=True).url)
                if key:
                    ids.append(key)
                    break
            except Exception:
                continue
        # The catalog also contains video-only specials. Require an exact
        # title match to Apple Music audio metadata before admitting one.
        if not ids and title:
            matched = apple_search(title, label, NOW.date(), exact=True)
            if matched:
                return {"album": matched[0]}
    if ids:
        return {"ids": ids[:3]}
    # Only accept a store's explicit release date, never the listing date or the recording date.
    if label in ("Stand Up! Records", "Monkey Barrel Records"):
        match = re.search(
            r"\b(?:release date|released on|album released)\s*[:\-]?\s*(\w+ \d{1,2},? \d{4}|\d{4}-\d\d-\d\d)\b",
            txt(page),
            re.I,
        )
        if match:
            for fmt in ("%B %d %Y", "%b %d %Y", "%Y-%m-%d"):
                try:
                    date = dt.datetime.strptime(match[1].replace(",", ""), fmt).date()
                except ValueError:
                    continue
                name = re.sub(r"\s*\([^()]*\)\s*$", "", title)
                return {"album": album_record(label, name, url, date.isoformat())}
    return {}


def read_catalog(path):
    # A first deployment can work even during a source outage. Later runs
    # prefer the current cache, including an intentionally empty one.
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    initial = ROOT / "radar-starter.json"
    if initial.is_file():
        group = path.name.split("-")[0]
        return json.loads(initial.read_text(encoding="utf-8")).get(group, {})
    return {}


def comedy_albums(history, sources):
    path = OUT / "comedy-cache.json"
    cache = read_catalog(path)
    starter = ROOT / "radar-starter.json"
    if starter.is_file():
        try:
            for url, info in json.loads(starter.read_text(encoding="utf-8")).get("comedy", {}).items():
                cache.setdefault(url, info)
        except (ValueError, OSError):
            pass
    for label, title, url, stamp in COMEDY_SEEDS:
        if 0 <= (NOW.date() - dt.date.fromisoformat(stamp)).days < COMEDY_DAYS:
            cache.setdefault("seed:" + url, {"label": label, "album": album_record(label, title, url, stamp), "retry": "9999-12-31"})
    jobs = album_candidates(history, sources)
    day = NOW.date()

    def load_detail(pair):
        url, (label, title) = pair
        old = cache.get(url, {})
        if old.get("retry") and day < dt.date.fromisoformat(old["retry"]):
            return
        try:
            result = album_details(url, label, title)
            if (
                result.get("album")
                or result.get("ids")
                or not (old.get("album") or old.get("ids"))
            ):
                result.update(
                    label=label,
                    retry=(day + dt.timedelta(days=60 if result else 4)).isoformat(),
                )
                return url, result
        except Exception as exc:
            print("Album details unavailable:", url, str(exc)[:80])

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for result in pool.map(load_detail, list(jobs.items())):
            if result:
                url, info = result
                if info.get("ids") == cache.get(url, {}).get("ids") and info.get("ids"):
                    info["resolved"] = cache.get(url, {}).get("resolved", {})
                cache[url] = info
    # Resolve audio service links in a single batch, then reuse their dates.
    missing = set()
    for url in jobs:
        info = cache.get(url, {})
        missing.update(
            i for i in info.get("ids", []) if i not in info.get("resolved", {})
        )
    if missing:
        for rec in lookup_comedy_ids({i: next((cache[u]["label"] for u in jobs if i in cache.get(u, {}).get("ids", [])), "Apple Music discovery") for i in sorted(missing)}, day):
            key = apple_album_id(rec["link"])
            for url in jobs:
                info = cache.get(url, {})
                if key in info.get("ids", []):
                    info.setdefault("resolved", {})[key] = album_record(info["label"], rec["title"], rec["link"], rec["published"])
    raw = [e for info in cache.values() for e in [info.get("album"), *info.get("resolved", {}).values()] if e]
    supplement_comedy(cache, day, raw)
    keep = {}
    albums = []
    for url, info in cache.items():
        entries = [
            e for e in [info.get("album"), *info.get("resolved", {}).values()] if e
        ]
        if url in jobs or url.startswith("discovery:") or any(
            0 <= (day - dt.date.fromisoformat(e["published"][:10])).days < COMEDY_DAYS
            for e in entries
        ):
            keep[url] = info
            albums.extend(entries)
    path.write_text(
        json.dumps(keep, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return recent_albums(albums, day)


# Jazz Radar has a separate, dated cache. A quiet label never loses its
# places to a label with a larger catalog or a faster release schedule.
JAZZ_LABELS = (
    "Blue Note",
    "Impulse!",
    "ECM",
    "Jazz Dispensary",
    "International Anthem",
)
BLUE_CURRENT = (
    "https://store.bluenote.com/collections/new-releases/products.json?limit=80"
)
BLUE_CLASSICS = (
    "https://store.bluenote.com/collections/classic-vinyl-series/products.json?limit=80"
)
IMPULSE_NEW = "https://www.impulserecords.com/new-releases/"
VERVE = "https://store.ververecords.com/products.json?limit=200"
ECM_SHOP = "https://ecmrecords.com/shop/"
JAZZ_BC = {
    "International Anthem": "https://intlanthem.bandcamp.com/music",
    "Jazz Dispensary": "https://jazzdispensary.bandcamp.com/music",
}
SKIP_JAZZ = re.compile(
    r"\b(ambient|drone|soundscapes?|field recordings?|new age|neo[- ]?classical|classical|chamber music|string quartet|orchestral|meditation music|modern composition)\b",
    re.I,
)


def jazz_jobs(history):
    jobs = {}

    def add(url, label, kind, title=""):
        if urlsplit(url).scheme == "https" and not SKIP_JAZZ.search(title):
            jobs[url] = (label, kind, title)

    # Reuse the individual Blue Note station for contemporary titles.
    for item in [
        x for x in history if x["label"] == "Blue Note" and x.get("version") == 2
    ][:6]:
        if (urlsplit(item["link"]).hostname or "").endswith(".lnk.to"):
            add(item["link"], "Blue Note", "audio", item["title"])
    for catalog in [
        BLUE_CURRENT,
        BLUE_CLASSICS,
        IMPULSE_NEW,
        VERVE,
        ECM_SHOP,
        *JAZZ_BC.values(),
    ]:
        try:
            response = fetch(catalog)
            if catalog in (BLUE_CURRENT, BLUE_CLASSICS, VERVE):
                count = 0
                for product in response.json()["products"]:
                    title = product["title"]
                    if re.search(
                        r"\b(?:bundle|hoodie|print|tee|slipmat|shirt|tote|poster)\b",
                        title,
                        re.I,
                    ):
                        continue
                    if catalog == VERVE:
                        # Verve sells multiple imprints. Require explicit Impulse attribution.
                        if not re.search(
                            r"Acoustic Sounds|Verve By Request", title, re.I
                        ):
                            continue
                        if not re.search(
                            r"\b(?:on|for|with|by|from)\s+(?:the\s+)?Impulse!",
                            clean(product.get("body_html", "")),
                            re.I,
                        ):
                            continue
                    artist_title = re.split(r"\s+[-–—]\s+|:\s+", title, maxsplit=1)
                    if len(artist_title) != 2:
                        continue
                    title = re.sub(
                        r"\s*\((?:Blue Note Classic|Classic Vinyl|Acoustic Sounds|Verve By Request).*?\)",
                        "",
                        artist_title[1],
                        flags=re.I,
                    )
                    title = re.sub(r"\s+\d*LP\s*$", "", title, flags=re.I)
                    record_url = urljoin(catalog, "/products/" + product["handle"])
                    add(
                        record_url,
                        "Impulse!" if catalog == VERVE else "Blue Note",
                        "store" if catalog == BLUE_CURRENT else "reissue",
                        artist_title[0] + " — " + title,
                    )
                    count += 1
                    if count >= 5:
                        break
                continue
            doc = BeautifulSoup(response.content, "html.parser", from_encoding="utf-8")
            if catalog == ECM_SHOP:
                for card in doc.select(
                    "li.product_cat-jazz:not(.product_cat-classical) .product-inner-wrapper"
                )[:6]:
                    anchor = card.select_one("a.woocommerce-loop-product__link[href]")
                    artist = txt(card.select_one(".artist"))
                    title = txt(card.select_one(".woocommerce-loop-product__title"))
                    if anchor and artist and title:
                        address = anchor["href"]
                        if (
                            address.startswith("https://ecmrecords.com/product/")
                            and "?" not in address
                        ):
                            add(address, "ECM", "ecm", artist + " — " + title)
            elif catalog == IMPULSE_NEW:
                links = dict.fromkeys(
                    a["href"]
                    for a in doc.select("a[href]")
                    if (urlsplit(a["href"]).hostname or "").endswith(".lnk.to")
                )
                for link in list(links)[:8]:
                    add(canonical(link), "Impulse!", "audio")
            else:
                label = next(k for k, v in JAZZ_BC.items() if v == catalog)
                albums = [
                    (u, t)
                    for u, t in bandcamp(doc, catalog)
                    if "/album/" in u
                    and (urlsplit(u).hostname or "").endswith(".bandcamp.com")
                ]
                for url, title in albums[:7]:
                    add(canonical(url), label, "bandcamp", title)
        except Exception as exc:
            print(
                "Jazz source unavailable, keeping cached releases:",
                catalog,
                str(exc)[:70],
            )
    return jobs


def jazz_item(label, kind, title, link, stamp):
    date = dt.date.fromisoformat(stamp[:10])
    title = compact(title)
    if (
        not title
        or SKIP_JAZZ.search(title)
        or re.search(r"\s[-–—]\s*(single|EP)$", title, re.I)
    ):
        return None
    if label not in JAZZ_LABELS or not link.startswith("https://"):
        return None
    edition = "Reissue" if kind == "reissue" else "Release"
    return dict(
        group="jazz",
        label=label,
        kind=kind,
        title=title,
        link=link,
        id=hashlib.sha256(("jazz:" + album_key(title)).encode()).hexdigest(),
        published=date.isoformat() + "T00:00:00+00:00",
        summary=f'{title} • {label} • {edition} dated {date.strftime("%B %d, %Y")}',
    )


def jazz_detail(url, label, kind, title):
    doc = BeautifulSoup(fetch(url).content, "html.parser", from_encoding="utf-8")
    if kind == "audio":
        for a in doc.select('a[href*="music.apple.com/"][href*="/album/"]'):
            parts = urlsplit(a["href"])
            key = parts.path.rstrip("/").split("/")[-1]
            if (
                parts.hostname in ("music.apple.com", "geo.music.apple.com")
                and key.isdigit()
            ):
                return {"apple_id": key}
    elif kind == "bandcamp":
        tag = doc.select_one("script[data-tralbum]")
        if not tag:
            raise ValueError("Missing release metadata")
        data = json.loads(tag["data-tralbum"])
        tags = " ".join(txt(t) for t in doc.select("a.tag"))
        if SKIP_JAZZ.search(tags) or len(data.get("trackinfo") or []) < 2:
            return {"skip": True}
        stamp = data.get("album_release_date") or data.get("current", {}).get(
            "release_date"
        )
        return {
            "record": jazz_item(
                label, kind, title, url, parsedate_to_datetime(stamp).date().isoformat()
            )
        }
    elif kind == "ecm":
        stamp = re.search(
            r"\b\d\d\.\d\d\.\d{4}\b", txt(doc.select_one(".ecm-release-date"))
        )
        if stamp:
            date = dt.datetime.strptime(stamp[0], "%d.%m.%Y").date()
            return {"record": jazz_item(label, kind, title, url, date.isoformat())}
    elif kind in ("reissue", "store"):
        for tag in doc.select("[data-dates]"):
            for obj in json.loads(tag["data-dates"]):
                if obj.get("fixed"):
                    return {"record": jazz_item(label, kind, title, url, obj["fixed"])}
    return {}


def balanced_jazz(records, today):
    # Use release dates, not the day a page was scanned. Reserve two Blue
    # Note places for new sessions and two for vintage pressings when available.
    eligible = [
        r
        for r in records
        if r
        and r.get("group") == "jazz"
        and r.get("published")
        and 0 <= (today - dt.date.fromisoformat(r["published"][:10])).days < 365
        and not SKIP_JAZZ.search(r["title"])
    ]
    ordered = sorted(eligible, key=lambda r: (r["published"], r["title"]), reverse=True)
    distinct = {}
    for row in ordered:
        distinct.setdefault((row["label"], album_key(row["title"])), row)
    ordered = list(distinct.values())
    result = []
    used = set()
    for label in JAZZ_LABELS:
        options = [r for r in ordered if r["label"] == label]
        if label == "Blue Note":
            options = (
                [r for r in options if r["kind"] in ("audio", "store")][:2]
                + [r for r in options if r["kind"] == "reissue"][:2]
                + options
            )
        count = 0
        for r in options:
            key = album_key(r["title"])
            if key in used:
                continue
            used.add(key)
            result.append(r)
            count += 1
            if count == 4:
                break
    return sorted(result, key=lambda x: x["published"], reverse=True)


def jazz_albums(history):
    path = OUT / "jazz-cache.json"
    cache = read_catalog(path)
    jobs = jazz_jobs(history)
    today = NOW.date()

    def read(pair):
        url, (label, kind, title) = pair
        if cache.get(url, {}).get("retry", "") > today.isoformat():
            return
        try:
            data = jazz_detail(url, label, kind, title)
            if not data and (
                cache.get(url, {}).get("record") or cache.get(url, {}).get("apple_id")
            ):
                return
            data.update(
                label=label,
                retry=(today + dt.timedelta(days=45 if data else 7)).isoformat(),
            )
            return url, data
        except Exception as exc:
            print("Jazz metadata unavailable:", url, str(exc)[:65])

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(read, jobs.items()):
            if not result:
                continue
            url, data = result
            if (
                data.get("apple_id")
                and cache.get(url, {}).get("apple_id") == data["apple_id"]
            ):
                data["record"] = cache[url].get("record")
            cache[url] = data
    ids = sorted(
        {
            v["apple_id"]
            for v in cache.values()
            if v.get("apple_id") and not v.get("record") and not v.get("skip")
        }
    )
    if ids:
        try:
            objs = fetch("https://itunes.apple.com/lookup?id=" + ",".join(ids)).json()[
                "results"
            ]
            for obj in objs:
                for url, data in cache.items():
                    if data.get("apple_id") != str(obj.get("collectionId")):
                        continue
                    genre = obj.get("primaryGenreName", "")
                    if (
                        obj.get("collectionType") != "Album"
                        or obj.get("trackCount", 0) < 2
                        or SKIP_JAZZ.search(genre)
                    ):
                        data["skip"] = True
                        continue
                    title = re.sub(
                        r"\s+[\[(]feat\..*$", "", obj["collectionName"], flags=re.I
                    )
                    if title.isupper() and len(title) > 32:
                        title = (
                            title.title().replace("’S ", "’s ").replace("'S ", "'s ")
                        )
                    data["record"] = jazz_item(
                        data["label"],
                        "audio",
                        obj["artistName"] + " — " + title,
                        canonical(obj["collectionViewUrl"]),
                        obj["releaseDate"],
                    )
        except Exception as exc:
            print("Jazz date lookup unavailable:", str(exc)[:100])
    recent = (today - dt.timedelta(days=365)).isoformat()
    cache = {
        url: v
        for url, v in cache.items()
        if url in jobs or (v.get("record") or {}).get("published", "") >= recent
    }
    path.write_text(
        json.dumps(cache, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return balanced_jazz([v.get("record") for v in cache.values()], today)


def write_feed(source, items, base):
    rss = ET.Element("rss", version="2.0")
    ch = ET.SubElement(rss, "channel")
    filename = source["slug"] + ".xml"
    for k, v in [
        ("title", source["name"]),
        ("link", source["url"]),
        (
            "description",
            source.get("description")
            or source["genre"]
            + " · "
            + source["name"]
            + ". Undated entries use the discovery date.",
        ),
        ("language", "en-us"),
        ("lastBuildDate", format_datetime(NOW, usegmt=True)),
    ]:
        ET.SubElement(ch, k).text = v
    ET.SubElement(
        ch,
        "{" + ATOM + "}link",
        href=base + "/" + filename,
        rel="self",
        type="application/rss+xml",
    )
    for item in items:
        if source.get("aggregate"):
            if item.get("group") != source["slug"] or not item.get("published"):
                raise ValueError("Invalid album for combined feed")
        elif item["label"] != source["name"]:
            raise ValueError("Wrong label in " + filename)
        el = ET.SubElement(ch, "item")
        desc = item.get("summary") or (item["title"] + " · " + source["name"])
        for k, v in [
            ("title", item["title"]),
            ("link", item["link"]),
            ("description", desc),
            ("category", item["label"]),
        ]:
            ET.SubElement(el, k).text = v
        ET.SubElement(el, "guid", isPermaLink="false").text = item["id"]
        date = dt.datetime.fromisoformat(when(item)).astimezone(UTC)
        ET.SubElement(el, "pubDate").text = format_datetime(date, usegmt=True)
    ET.indent(rss)
    ET.ElementTree(rss).write(OUT / filename, encoding="utf-8", xml_declaration=True)


def panel(source, items, status, base):
    esc = html.escape
    slug = source["slug"]
    name = esc(source["name"])
    feed = esc(f"{base}/{slug}.xml")
    extras = slug == "blue-note" or source.get("group") == "comedy"
    title = esc(source["genre"])
    if slug == "jazz":
        title = "Blue Note, Impulse!, ECM, Jazz Dispensary and International Anthem"
    if slug == "comedy":
        title = f"Comedy albums released in the last {COMEDY_DAYS} days"
    lines = []
    for item in items:
        stamp = ""
        if source.get("aggregate"):
            date = dt.datetime.fromisoformat(item["published"])
            stamp = f'<div class="meta">{esc(item["label"])} · <time datetime="{date.date().isoformat()}">{date.strftime("%b %d, %Y")}</time></div>'
        lines.append(
            f'<li><a href="{esc(item["link"])}">{esc(item["title"])}</a>{stamp}</li>'
        )
    error = status.get("error")
    if error:
        note = (
            "Showing saved releases while this source is unavailable."
            if items
            else "Waiting for the first releases from this source."
        )
        warning = f'<p class="warning">{note}</p>'
    else:
        warning = ""
    n = len(items)
    noun = (
        ("album" if source.get("aggregate") else "entry")
        if n == 1
        else ("albums" if source.get("aggregate") else "entries")
    )
    source_link = (
        ""
        if source.get("aggregate")
        else f' · <a href="{esc(source["url"])}">Visit source</a>'
    )
    group = "optional" if extras else "primary"
    return f"""<article id="{slug}" class="{group}">
<div class="row"><div><h3>{name}</h3><p>{title}</p></div>
<button type="button" aria-label="Copy RSS link for {name}" data-link="{feed}">Copy RSS</button></div>
<details><summary>{n} {noun}<span class="sr"> for {name}</span></summary>{warning}
<label><span class="sr">{name} </span>RSS address<input readonly value="{feed}" onfocus="this.select()"></label>
<p class="links"><a href="{feed}">Open RSS</a>{source_link}</p>
<ul>{''.join(lines)}</ul></details></article>"""


def render(panels, combined, jazz):
    music = "".join(panels["music"])
    comedy = "".join(panels["comedy"])
    count = len(panels["music"]) + 1
    total = count + 1 + len(panels["comedy"])
    checked = NOW.strftime("%b %d, %Y · %H:%M UTC")
    return (
        """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Record Label Radar · RSS directory</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f8f6ef;color:#182e2b;font:17px/1.45 system-ui,sans-serif}
main,header,footer{max-width:830px;margin:auto;padding:0 22px}
header{padding-top:26px}
.brand{font-size:1.08rem;font-weight:800;display:flex;align-items:center;gap:11px;letter-spacing:-.02em}
.brand:before{content:"";width:42px;height:42px;background:radial-gradient(circle,#f8f6ef 5%,#c65831 6% 28%,#163732 29% 44%,#5c7771 45% 47%,#163732 48% 61%,#5c7771 62% 64%,#163732 65%);border-radius:50%}
h1{font-size:clamp(2rem,6vw,3.25rem);letter-spacing:-.05em;line-height:1.08;margin:22px 0 10px}
header p{max-width:560px;margin:0 0 18px;color:#415550}
.views{display:inline-flex;border:1px solid #b9c7c2;background:#edf0e9;border-radius:10px;padding:4px;gap:4px;width:100%;max-width:430px}
button,input{font:inherit}button{font-size:.93rem;min-height:45px;font-weight:680;line-height:1.3;border:0;cursor:pointer}
.views button{border-radius:7px;background:transparent;flex:1;color:#214c46;padding:9px}
.views button[aria-pressed=true]{background:#183e38;color:white}
h2{font-size:.82rem;color:#833c22;letter-spacing:.13em;text-transform:uppercase;margin:26px 0 0;border-bottom:2px solid #234a43;padding-bottom:9px}
article{border-bottom:1px solid #b7c6c0;padding:17px 0 9px;scroll-margin-top:12px}
.row{display:flex;gap:12px;align-items:center;justify-content:space-between}
h3{font-size:1.2rem;line-height:1.24;margin:0;letter-spacing:-.02em}
article p,footer,summary,.meta,label{font-size:.91rem;color:#455953;margin:4px 0 0}
[data-link]{background:#115b51;color:white;padding:11px 14px;border-radius:8px;min-width:104px;white-space:nowrap}
[data-link]:hover{background:#123c35}[data-link].ok{background:#873b20}
a{color:#11574e;text-underline-offset:3px;overflow-wrap:anywhere}summary{padding:6px 0 7px;cursor:pointer;font-weight:650;color:#11574e;width:fit-content}
summary::marker{color:#a6431f;font-size:.8em}
input{font-size:1rem;display:block;width:100%;border:1px solid #7d928d;border-radius:5px;padding:10px;margin-top:4px;color:#183e38}
ul{list-style:none;margin:10px 0;padding:0}li{padding:10px 0;border-top:1px solid #d2dcd4}
.links{padding:7px 0}.meta{font-size:.84rem}.warning{color:#853e20;margin:2px 0 12px}
footer{padding-top:25px;padding-bottom:40px}footer p{margin-top:6px}
:focus-visible{outline:3px solid #ae471c;outline-offset:3px}
[hidden],body.compact .optional{display:none!important}
.sr{position:absolute;width:1px;height:1px;clip-path:inset(50%);overflow:hidden}
@media(max-width:500px){main,header,footer{padding-inline:16px}.row{gap:10px}h3{font-size:1.12rem}[data-link]{min-width:96px;padding-inline:9px}.views button{font-size:.89rem;padding:8px 3px}}
</style></head><body>
<header><div class="brand">Record Label Radar</div>
<h1>Choose a feed</h1><p>Copy an RSS link into Manual Play. Select a count to preview the titles.</p>
<div class="views" role="group" aria-label="Feeds to show" hidden>
<button id="short" aria-pressed="true">Shortlist ("""
        + str(count)
        + """)</button>
<button id="all" aria-pressed="false">All feeds ("""
        + str(total)
        + """)</button></div>
<div id="status" role="status" class="sr"></div>
<noscript><style>button[data-link]{display:none}</style>Open a feed’s entry count to copy its address.</noscript>
</header>
<main><section><h2>Jazz &amp; comedy</h2>"""
        + jazz
        + combined
        + """</section>
<section id="music"><h2>Individual music labels</h2>"""
        + music
        + """</section>
<section id="separate" class="optional"><h2>Individual comedy sources</h2>"""
        + comedy
        + """</section></main>
<footer>Updated """
        + checked
        + """<p>Jazz Radar includes Blue Note. Choose All feeds for the standalone Blue Note feed and seven individual comedy sources.</p></footer>
<script>
const small=document.getElementById('short'),all=document.getElementById('all');
const announce=document.getElementById('status');
function changeView(full){
 document.body.classList.toggle('compact',!full);
 all.setAttribute('aria-pressed',String(full));small.setAttribute('aria-pressed',String(!full));
}
function fromLink(){
 const node=document.getElementById(location.hash.slice(1));
 if(node && node.closest('.optional')){changeView(true);node.scrollIntoView();}
}
changeView(false);fromLink();document.querySelector('.views').hidden=false;
window.addEventListener('hashchange',fromLink);
small.onclick=()=>{changeView(false);announce.textContent='Showing the shortlist.'};
all.onclick=()=>{changeView(true);announce.textContent='Showing every feed, including Blue Note and individual comedy sources.'};
for(const b of document.querySelectorAll('[data-link]')){
 b.addEventListener('click',async()=>{
  const card=b.closest('article'),name=card.querySelector('h3').textContent;
  try{
   await navigator.clipboard.writeText(b.dataset.link);
   b.textContent='Copied';b.classList.add('ok');announce.textContent=name+' RSS link copied.';
   clearTimeout(b.timer);b.timer=setTimeout(()=>{b.textContent='Copy RSS';b.classList.remove('ok')},2200);
  }catch{
   card.querySelector('details').open=true;
   const input=card.querySelector('input');input.focus();input.select();
   announce.textContent='Use Copy to copy the selected address for '+name+'.';
  }
 });
}
</script></body></html>"""
    )


def main():
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    validate(sources)
    OUT.mkdir(exist_ok=True)
    state = OUT / "state.json"
    old = json.loads(state.read_text(encoding="utf-8")) if state.exists() else []
    base = base_url()
    panels = {"music": [], "comedy": []}
    history = []
    status = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for source, (fresh, error) in zip(sources, pool.map(collect, sources)):
            cache = merge(source, fresh, old)
            history.extend(cache)
            entries = list(visible(source, cache))[:20]
            report = dict(
                name=source["name"],
                url=source["url"],
                file=source["slug"] + ".xml",
                count=len(entries),
                found=len(fresh),
                error=error,
            )
            status.append(report)
            write_feed(source, entries, base)
            panels[source["group"]].append(panel(source, entries, report, base))
            print(source["name"], len(entries), "entries", error, flush=True)
    if not any(r["count"] for r in status):
        raise RuntimeError(
            "No entries or saved history. Check source availability before publishing."
        )
    titles = jazz_albums(history)
    jazz_station = dict(
        name="Jazz Radar",
        slug="jazz",
        aggregate=True,
        url=base + "/#jazz",
        genre="Blue Note · Impulse! · ECM · Jazz Dispensary · International Anthem",
        description="New jazz albums and archival reissues from five labels. Up to four records per label from the past year.",
    )
    write_feed(jazz_station, titles, base)
    jazz = panel(
        jazz_station,
        titles,
        {"error": "" if titles else "Waiting for dated releases."},
        base,
    )
    print(len(titles), "Jazz Radar albums")
    albums = comedy_albums(history, sources)
    station = dict(
        name="New Comedy Albums",
        slug="comedy",
        aggregate=True,
        url=base + "/#comedy",
        genre=f"Combined feed · Last {COMEDY_DAYS} days",
        description="Recent comedy albums with confirmed release dates from label catalogs, independent artists and Apple Music discovery, newest first.",
    )
    write_feed(station, albums, base)
    combined = panel(
        station,
        albums,
        {"error": "" if albums else "No recent releases with verified dates yet."},
        base,
    )
    print(len(albums), "recent comedy albums")
    for feed, items in [(jazz_station, titles), (station, albums)]:
        status.append(
            dict(
                name=feed["name"],
                url=base + "/" + feed["slug"] + ".xml",
                file=feed["slug"] + ".xml",
                count=len(items),
                found=len(items),
                aggregate=True,
                error="" if items else "No dated albums in this window",
            )
        )
    for path, data in [(state, history), (OUT / "status.json", status)]:
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    (OUT / "index.html").write_text(render(panels, combined, jazz), encoding="utf-8")
    (OUT / ".nojekyll").touch()
    (OUT / "feed.xml").unlink(missing_ok=True)
    successful = sum(bool(row["found"]) for row in status if not row.get("aggregate"))
    print(f"{successful}/{len(sources)} sources returned entries.")


if __name__ == "__main__":
    main()
