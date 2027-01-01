"""Static checks for the showcase page (no browser needed)."""

import gzip
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ["index.html", "assets/styles.css", "assets/app.js"]
COUNTER = "https://gc.zgo.at/count.js"


class _Refs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.ids = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.append(a["id"])
        for key in ("href", "src"):
            v = a.get(key)
            if v and not re.match(r"^(https?:|#|mailto:|\./?$|data:)", v):
                self.refs.append(v)


class SiteTest(unittest.TestCase):
    def setUp(self):
        self.parser = _Refs()
        self.parser.feed((ROOT / "index.html").read_text(encoding="utf-8"))

    def test_local_references_exist(self):
        for ref in self.parser.refs:
            self.assertTrue((ROOT / ref).is_file(), ref)

    def test_ids_used_by_script_exist(self):
        js = (ROOT / "assets" / "app.js").read_text(encoding="utf-8")
        used = set(re.findall(r"\$\('([\w-]+)'\)", js))
        self.assertTrue(used)
        self.assertEqual(used - set(self.parser.ids), set())
        self.assertEqual(len(self.parser.ids), len(set(self.parser.ids)), "duplicate ids")

    def test_bundle_budget(self):
        # Budget is for what goes over the wire (GitHub Pages serves gzip), with a raw ceiling
        # so unminified source cannot quietly balloon either.
        raw = b"".join((ROOT / f).read_bytes() for f in BUNDLE)
        self.assertLess(len(gzip.compress(raw, 9)), 25 * 1024)
        self.assertLess(len(raw), 48 * 1024, f"{len(raw)} bytes unminified")

    def test_no_third_party_requests(self):
        # Fonts, scripts and styles are served locally. The visit counter is the only exception.
        for f in BUNDLE:
            text = (ROOT / f).read_text(encoding="utf-8")
            for url in re.findall(r"""(?:src|href)=["'](https?://[^"']+)""", text):
                self.assertTrue(url.startswith("https://github.com/") or url == COUNTER, f"{f}: {url}")
            self.assertNotIn("@import", text)

    def test_catalog_text_is_never_parsed_as_html(self):
        js = (ROOT / "assets" / "app.js").read_text(encoding="utf-8")
        self.assertNotRegex(js, r"innerHTML|outerHTML|insertAdjacentHTML|document\.write")


if __name__ == "__main__":
    unittest.main()
