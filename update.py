from __future__ import annotations
import concurrent.futures, datetime as dt, hashlib, html, json, os, re, sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from email.utils import format_datetime, parsedate_to_datetime
import xml.etree.ElementTree as ET
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'public'
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
HEADERS = {'User-Agent':'RecordLabelRadar/1.0 (personal release discovery; one scheduled check per day)', 'Accept':'application/rss+xml, application/atom+xml, text/html, application/xml;q=0.9, */*;q=0.5'}

def clean(t): return ' '.join(BeautifulSoup(t or '', 'html.parser').get_text(' ', strip=True).split())
def canonical(url):
    u=urlsplit(url)
    return urlunsplit((u.scheme.lower(),u.netloc.lower(),u.path.rstrip('/') or '/', '', ''))
def fetch(url):
    r=requests.get(url,headers=HEADERS,timeout=(8,20)); r.raise_for_status(); return r

def entry(source,title,link,summary='',date=None):
    link=canonical(link)
    if not link.startswith(('https://','http://')) or not title or len(title)<4: return None
    return dict(id=hashlib.sha256((source['name']+'\n'+link).encode()).hexdigest(), label=source['name'],group=source.get('group','music'),title=clean(title),link=link,summary=clean(summary)[:500],published=date,first_seen=NOW.isoformat())

def parse_feed(source, content, base_url):
    root=ET.fromstring(content)
    kind=root.tag.split('}')[-1].lower()
    if kind not in ('rss','feed','rdf'): raise ValueError('Not an RSS/Atom feed')
    def name(node): return node.tag.split('}')[-1].lower()
    def field(node,*keys):
        for key in keys:
            for child in node:
                if name(child)==key:
                    return ''.join(child.itertext()).strip()
        return ''
    items=[]
    for e in [n for n in root.iter() if name(n) in ('entry','item')][:25]:
        link=''
        for child in e:
            if name(child)=='link' and child.get('rel','alternate')=='alternate':
                link=child.get('href') or (child.text or '').strip()
                if link: break
        stamp=field(e,'pubdate','published','date','updated'); date=None
        if stamp:
            try:
                try: d=parsedate_to_datetime(stamp)
                except (ValueError,TypeError): d=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
                date=(d if d.tzinfo else d.replace(tzinfo=UTC)).astimezone(UTC).isoformat()
            except (ValueError,TypeError,OverflowError): pass
        if link:
            item=entry(source,field(e,'title'),urljoin(base_url,link),field(e,'summary','description','content','encoded'),date)
            if item: items.append(item)
    return items

def read_feed(source,url):
    r=fetch(url); return parse_feed(source,r.content,r.url)

def read_page(source, response):
    soup=BeautifulSoup(response.content,'html.parser'); items={}
    pattern=re.compile(source['pattern'],re.I)
    excludes=re.compile(source.get('exclude',r'/(?:cart|account|search|contact|about|privacy|policies|pages)/|gift.card|\.pdf$'),re.I)
    area=soup.select_one('main, [role=main], #main, #content') or soup
    for a in area.select('a[href]'):
        if a.find_parent(['nav','header','footer']): continue
        link=canonical(urljoin(response.url,a['href'])); path=urlsplit(link).path
        if urlsplit(link).netloc.removeprefix('www.') != urlsplit(response.url).netloc.removeprefix('www.'): continue
        if not pattern.search(path) or excludes.search(path) or link==canonical(response.url): continue
        title=''
        for sel in ['h1,h2,h3,h4,h5','.title','.product-title','.trackTitle']:
            n=a.select_one(sel)
            if n: title=clean(n.get_text(' ',strip=True)); break
        title=title or clean(a.get_text(' ',strip=True)) or clean(a.get('aria-label','')) or clean(a.get('title',''))
        if not title or re.fullmatch(r'(read more|learn more|shop now|buy now|pre.order|listen|view|details|more|shop|buy|add to cart|sold out|\$[\d.]+)',title,re.I):
            img=a.select_one('img[alt]'); title=clean(img.get('alt','')) if img else ''
        if not title or len(title)>240 or re.fullmatch(r'(read more|learn more|shop now|buy now|pre.order|listen|view|details|more|shop|buy|add to cart|sold out)',title,re.I): continue
        item=entry(source,title,link)
        if item and (link not in items or len(item['title'])>len(items[link]['title'])): items[link]=item
    return list(items.values())[:25]

def collect(source):
    errors=[]; tried=set()
    if source.get('feed'):
        try:
            tried.add(source['feed']); items=read_feed(source,source['feed'])
            if items: return items, 'native feed', ''
            errors.append('Feed empty')
        except Exception as e: errors.append(str(e)[:180])
    try:
        r=fetch(source['url']); soup=BeautifulSoup(r.content,'html.parser')
        # Only use autodiscovery when the source has not explicitly selected a narrow listing.
        if source.get('feed'):
            for tag in soup.select('link[rel=alternate][href]'):
                if tag.get('type') not in ('application/rss+xml','application/atom+xml'): continue
                u=urljoin(r.url,tag['href'])
                if u in tried or 'comment' in u.lower(): continue
                tried.add(u)
                try:
                    items=read_feed(source,u)
                    if items: return items,'discovered feed',''
                except Exception: pass
        items=read_page(source,r)
        if items: return items,'page scan',''
        errors.append('No matching release links; source may need a selector update')
    except Exception as e: errors.append(str(e)[:180])
    return [],'needs attention','; '.join(errors)[:400]

def when(item): return item.get('published') or item['first_seen']
def write_feed(items,group,base):
    rss=ET.Element('rss',version='2.0'); ch=ET.SubElement(rss,'channel')
    title='Record Label Radar' if group=='music' else 'Record Label Radar – Comedy'
    for k,v in [('title',title),('link',base+'/'),('description','Newly discovered label releases and announcements. Undated entries use first-seen dates.'),('language','en-us'),('lastBuildDate',format_datetime(NOW,usegmt=True))]: ET.SubElement(ch,k).text=v
    for item in items[:250]:
        el=ET.SubElement(ch,'item')
        for k,v in [('title',f"{item['label']}: {item['title']}"),('link',item['link']),('description',item['summary'] or f"Discovered on {item['label']}. Click through for details."),('category',item['label'])]: ET.SubElement(el,k).text=v
        ET.SubElement(el,'guid',isPermaLink='false').text=item['id']
        ET.SubElement(el,'pubDate').text=format_datetime(dt.datetime.fromisoformat(when(item)).astimezone(UTC),usegmt=True)
    ET.indent(rss); ET.ElementTree(rss).write(OUT/('feed.xml' if group=='music' else 'comedy.xml'),encoding='utf-8',xml_declaration=True)

def render(items,status):
    esc=html.escape
    cards=''.join(f'<article data-group="{esc(x["group"])}" data-label="{esc(x["label"],quote=True)}"><small>{esc(x["label"])} · {esc(when(x)[:10])}{" · discovered" if not x.get("published") else ""}</small><h2><a href="{esc(x["link"],quote=True)}">{esc(x["title"])}</a></h2><p>{esc(x["summary"])}</p></article>' for x in items[:600])
    labels=''.join(f'<option>{esc(l)}</option>' for l in sorted({x['name'] for x in status}))
    rows=''.join(f'<tr><th scope="row"><a href="{esc(s["url"],quote=True)}">{esc(s["name"])}</a></th><td>{esc(s["mode"])}</td><td>{s["count"]}</td><td>{esc(s["error"])}</td></tr>' for s in status)
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Record Label Radar</title><link rel="alternate" type="application/rss+xml" title="Music" href="feed.xml"><link rel="alternate" type="application/rss+xml" title="Comedy" href="comedy.xml"><style>body{{font:18px/1.55 system-ui,sans-serif;background:#f5f0e4;color:#222;max-width:900px;margin:auto;padding:24px}}h1{{font-size:clamp(2rem,6vw,3.8rem);line-height:1.05;letter-spacing:-.05em}}a{{color:#164c59;text-underline-offset:3px}}a:focus,button:focus,select:focus{{outline:3px solid #a84b19;outline-offset:3px}}article{{border-top:1px solid #b5ad9f;padding:18px 0}}h2{{font-size:1.25rem;margin:.25rem 0}}small{{color:#52504a}}select,button{{font:inherit;padding:.4rem;max-width:100%}}table{{border-collapse:collapse;width:100%;font-size:.85rem}}td,th{{border-bottom:1px solid #bbb;text-align:left;padding:.4rem;overflow-wrap:anywhere}}[hidden]{{display:none}}</style><header><h1>Record Label Radar</h1><p>Independent labels, archival treasures, adventurous jazz &amp; comedy records.</p><p><a href="feed.xml">Music RSS</a> · <a href="comedy.xml">Comedy RSS</a> · <a href="#sources">Source status</a></p><small>Last check: {NOW.strftime('%Y-%m-%d %H:%M UTC')}. Undated entries show discovery date, not release date.</small></header><main><p><label for="group">Feed</label> <select id="group"><option value="music">Music</option><option value="comedy">Comedy</option><option value="all">All</option></select> <label for="label">Label</label> <select id="label"><option value="all">All labels</option>{labels}</select></p><p id="count" aria-live="polite"></p><section id="items">{cards or '<p>No items collected yet. Check source status.</p>'}</section><h2 id="sources">Source status</h2><p>Failed sources keep their previously discovered items. A page scan may include older catalog titles or non-release news.</p><div style="overflow-x:auto"><table><thead><tr><th>Source</th><th>Method</th><th>Items found</th><th>Notes</th></tr></thead><tbody>{rows}</tbody></table></div></main><script>const g=document.getElementById('group'),l=document.getElementById('label');function filter(){{let n=0;document.querySelectorAll('article').forEach(a=>{{a.hidden=!( (g.value==='all'||a.dataset.group===g.value)&&(l.value==='all'||a.dataset.label===l.value));if(!a.hidden)n++}});document.getElementById('count').textContent=n+' entries';}}g.addEventListener('change',filter);l.addEventListener('change',filter);filter();</script></html>'''

def main():
    OUT.mkdir(exist_ok=True); sources=json.loads((ROOT/'sources.json').read_text()); state=OUT/'state.json'
    existing=json.loads(state.read_text()) if state.exists() else []
    seen={i['id']:i for i in existing}; status=[]; successful=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        for source,(items,mode,error) in zip(sources,pool.map(collect,sources)):
            if items: successful+=1
            for x in items:
                old=seen.get(x['id'])
                if old:
                    x['first_seen']=old['first_seen']; x['published']=old.get('published') or x['published']
                seen[x['id']]=x
            status.append(dict(name=source['name'],url=source['url'],mode=mode,count=len(items),error=error)); print(source['name'], mode, len(items), flush=True)
    items=sorted(seen.values(),key=when,reverse=True)[:3000]
    base=os.environ.get('SITE_URL','').rstrip('/')
    if not base:
        owner,repo=os.environ.get('GITHUB_REPOSITORY','local/record-label-radar').split('/',1); base=f'https://{owner.lower()}.github.io/{repo}'
    state.write_text(json.dumps(items,ensure_ascii=False,indent=2)+'\n'); (OUT/'status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n')
    for group in ['music','comedy']: write_feed([i for i in items if i['group']==group],group,base)
    (OUT/'index.html').write_text(render(items,status)); (OUT/'.nojekyll').touch()
    print(f'{successful}/{len(sources)} sources returned entries')
    if not successful: print('WARNING: no sources returned entries; prior items preserved',file=sys.stderr)

if __name__=='__main__': main()
