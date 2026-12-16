from __future__ import annotations
import concurrent.futures, datetime as dt, hashlib, html, json, os, re
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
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


def fetch(url):
    for attempt in range(2):
        try:
            r = requests.get(url, headers=HEADERS, timeout=(18, 30))
            r.raise_for_status()
            return r
        except (requests.Timeout, requests.ConnectionError):
            if attempt:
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


def visible(source, history):
    current = [x for x in history if x.get("version") == 2]
    # Keep legacy state for migration, but avoid publishing old shop navigation,
    # catalog codes and dated news headings as new albums.
    if not current:
        current = [x for x in history if legacy_release(source, x)]
    seen = set()
    for item in current:
        assert item["label"] == source["name"]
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


def write_feed(source, items, base):
    rss = ET.Element("rss", version="2.0")
    ch = ET.SubElement(rss, "channel")
    filename = source["slug"] + ".xml"
    for k, v in [
        ("title", source["name"]),
        ("link", source["url"]),
        (
            "description",
            source["genre"]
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
        if item["label"] != source["name"]:
            raise ValueError("Wrong label in " + filename)
        el = ET.SubElement(ch, "item")
        desc = item.get("summary") or (item["title"] + " · " + source["name"])
        for k, v in [
            ("title", item["title"]),
            ("link", item["link"]),
            ("description", html.escape(desc)),
            ("category", source["name"]),
        ]:
            ET.SubElement(el, k).text = v
        ET.SubElement(el, "guid", isPermaLink="false").text = item["id"]
        date = dt.datetime.fromisoformat(when(item)).astimezone(UTC)
        ET.SubElement(el, "pubDate").text = format_datetime(date, usegmt=True)
    ET.indent(rss)
    ET.ElementTree(rss).write(OUT / filename, encoding="utf-8", xml_declaration=True)


def panel(source, items, status, base):
    esc = html.escape
    name = esc(source["name"])
    slug = source["slug"]
    link = esc(base + "/" + slug + ".xml")
    preview = "".join(
        f'<li><a href="{esc(x["link"])}">{esc(x["title"])}</a></li>' for x in items[:5]
    )
    note = f"{len(items)} entries"
    if status["error"]:
        note = "Saved entries" if items else "Awaiting first update"
    warning = (
        ('<p class="warn">' + esc(status["error"]) + "</p>") if status["error"] else ""
    )
    return f"""<article id="{slug}">
<div class="row"><div><h3>{name}</h3><p>{esc(source["genre"])}</p></div>
<button type="button" aria-label="Copy RSS link for {name}" data-link="{link}">Copy RSS</button></div>
<details><summary>{note}<span class="sr"> for {name}</span></summary>
{warning}<p class="links"><a href="{link}">Open RSS</a> · <a href="{esc(source["url"])}">Visit source</a></p>
<label>Feed address<input type="text" readonly value="{link}" onfocus="this.select()"></label>
{('<h4>Recent entries</h4><ul>'+preview+'</ul>') if preview else ''}</details></article>"""


def render(panels):
    return (
        """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Record Label Radar · Individual feeds</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f8f6ef;color:#182f2f;font:17px/1.45 system-ui,sans-serif}
main,header,footer{max-width:810px;margin:auto;padding:0 20px}
header{padding-top:28px}header p{max-width:590px;margin:12px 0 20px}
.brand{font-weight:750;letter-spacing:.13em;font-size:.77rem;color:#8e3a21;display:flex;align-items:center;gap:10px}
.brand:before{content:"";width:34px;height:34px;background:radial-gradient(circle,#f8f6ef 4%,#b64522 5% 25%,#143e3c 26% 46%,#54716b 47% 49%,#143e3c 50% 60%,#54716b 61% 63%,#143e3c 64%);border-radius:50%}
h1{font-size:clamp(2rem,7vw,3.4rem);line-height:1.05;margin:18px 0 8px;letter-spacing:-.055em}
h2{font-size:1.2rem;margin:24px 0 8px;border-bottom:2px solid #173f3d;padding:0 0 9px}
h3{font-size:1.15rem;margin:0;line-height:1.25}h4{margin:14px 0 0}ul{margin:6px 0;padding-left:22px}
article{border-bottom:1px solid #bbc5bd;padding:16px 0 12px}.row{display:flex;align-items:center;justify-content:space-between;gap:14px}
article p,footer,summary,label{font-size:.91rem;color:#455959;margin:4px 0 0}
button,input{font:inherit}button{background:#145650;border:0;padding:11px 16px;border-radius:8px;white-space:nowrap;color:white;font-size:.94rem;min-width:110px;font-weight:660;min-height:46px;cursor:pointer}
button:hover{background:#103f3d}button.ok{background:#87391d}
input{display:block;border:1px solid #748786;border-radius:4px;width:100%;margin-top:4px;padding:10px;background:#fff;color:#173f3d;font-size:1rem}
a{color:#12544f;text-underline-offset:.18em}a,li{overflow-wrap:anywhere}li{padding:4px 0}
summary{cursor:pointer;width:fit-content;padding:5px 0;color:#145650;font-weight:600}
.links{padding-bottom:12px}.warn{color:#92361a;overflow-wrap:anywhere}
#comedy{margin-top:22px}#comedy>summary{font-size:1.15rem;padding:12px 0}
:focus-visible{outline:3px solid #b13e11;outline-offset:4px}
footer{padding-top:18px;padding-bottom:40px}.sr{position:absolute;width:1px;height:1px;clip-path:inset(50%);overflow:hidden}
@media(max-width:480px){main,header,footer{padding-inline:15px}button{min-width:98px;padding-inline:10px}.row{gap:8px}h3{font-size:1.06rem}}
</style></head><body>
<header><div class="brand">RECORD LABEL RADAR</div><h1>Choose a label</h1>
<p>Copy a label’s RSS link and paste it into Manual Play. Each link adds one source. Open the entry count to preview a few titles.</p>
<div class="sr" role="status" id="status"></div></header>
<main><section><h2>Music · """
        + str(len(panels["music"]))
        + """ labels</h2>"""
        + "".join(panels["music"])
        + """</section>
<details id="comedy"><summary>Comedy · """
        + str(len(panels["comedy"]))
        + """ separate sources</summary>"""
        + "".join(panels["comedy"])
        + """</details></main>
<footer>Checked """
        + NOW.strftime("%d %b %Y at %H:%M UTC")
        + """<br>Undated releases use the day they first appeared here. Older records may appear on the first check.</footer>
<script>
for (const button of document.querySelectorAll('button[data-link]')) {
  button.addEventListener('click', async () => {
    const card=button.closest('article'), label=card.querySelector('h3').textContent;
    const message=document.getElementById('status');
    try {
      await navigator.clipboard.writeText(button.dataset.link);
      button.textContent='Copied';button.classList.add('ok');
      message.textContent=label+' RSS link copied.';
      clearTimeout(button.timer);
      button.timer=setTimeout(()=>{button.textContent='Copy RSS';button.classList.remove('ok')},2400);
    } catch {
      card.querySelector('details').open=true;
      const input=card.querySelector('input');input.focus();input.select();
      message.textContent='Link selected. Use Copy to copy the address for '+label+'.';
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
    for path, data in [(state, history), (OUT / "status.json", status)]:
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    (OUT / "index.html").write_text(render(panels), encoding="utf-8")
    (OUT / ".nojekyll").touch()
    # Supersede only the two legacy mixed RSS files.
    for filename in ["feed.xml", "comedy.xml"]:
        (OUT / filename).unlink(missing_ok=True)
    print(
        f"{sum(bool(r['found']) for r in status)}/{len(status)} sources returned entries."
    )


if __name__ == "__main__":
    main()
