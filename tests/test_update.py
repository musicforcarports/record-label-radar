import json, unittest, xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
import update

class TestRadar(unittest.TestCase):
    def test_rss(self):
        xml=b'<rss version="2.0"><channel><item><title>New Album</title><link>https://example.com/album/a?utm_source=x</link><pubDate>Fri, 11 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>'
        x=update.parse_feed({'name':'Test'},xml,'https://example.com')[0]
        self.assertEqual(x['link'],'https://example.com/album/a')
        self.assertEqual(x['published'],'2026-12-11T10:00:00+00:00')
    def test_atom(self):
        xml=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>New Album</title><link href="/album/a"/><published>2026-12-10T14:00:00Z</published></entry></feed>'
        x=update.parse_feed({'name':'Test'},xml,'https://example.com')[0]
        self.assertEqual(x['published'],'2026-12-10T14:00:00+00:00')
    def test_page(self):
        source={'name':'Test','pattern':'/album/[^/]+','group':'comedy'}
        response=SimpleNamespace(url='https://example.com/music',content=b'<main><nav><a href="/album/ignored">Navigation</a></nav><a href="/album/a?utm=x"><h2>New album</h2></a><a href="/album/a">New album</a><a href="https://other.com/album/b">Other</a></main>')
        items=update.read_page(source,response)
        self.assertEqual(len(items),1);self.assertEqual(items[0]['group'],'comedy')
        self.assertEqual(items[0]['id'],update.entry(source,'Alternate title','https://example.com/album/a')['id'])
    def test_configs(self):
        s=json.loads((update.ROOT/'sources.json').read_text())
        self.assertEqual(len(s),27);self.assertEqual(len({i['name'] for i in s}),27)
        for i in s: update.re.compile(i['pattern'])

if __name__=='__main__':unittest.main()
