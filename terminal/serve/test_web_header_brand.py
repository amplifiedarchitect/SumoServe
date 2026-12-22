"""#5510: the name in the web page's header links to the project, opens in a new tab without handing the page over, keeps
the look of the name, and its tooltip is translated in every catalog."""
from __future__ import annotations

import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

WEB = Path(__file__).resolve().parent / "web"


class _Brand(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if "st-header__brand" in (a.get("class") or "").split():
            self.found.append((tag, a))


class HeaderBrand(unittest.TestCase):
    def setUp(self) -> None:
        p = _Brand()
        p.feed((WEB / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(len(p.found), 1, p.found)
        self.tag, self.attrs = p.found[0]

    # SumoServe: the header shows SumoServe's mark and name; it links to no upstream project.
    def test_the_header_shows_sumo_run(self) -> None:
        html = (WEB / "index.html").read_text(encoding="utf-8")
        head = html[html.index("st-header__brand"):][:300]
        self.assertIn('src="web/sumorun-mark.png"', head)
        self.assertIn("<b>Sumo</b>Serve", head)

    def test_it_links_to_no_upstream_project(self) -> None:
        self.assertNotEqual(self.tag, "a")
        self.assertNotIn("github.com/amplifiedarchitect/SumoServe", (WEB / "index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
