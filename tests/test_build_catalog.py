"""Unit tests for scripts/build_catalog.py (no network access)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_catalog as bc  # noqa: E402


VERSION_PHP = """<?php
$plugin->component = 'qtype_confidence';
$plugin->version   = 2026122104;
$plugin->requires  = 2024100700; // Moodle 4.5 LTS.
$plugin->supported = [405, 503];
$plugin->maturity  = MATURITY_STABLE;
$plugin->release   = '1.0.0';
"""

README = """<div align="center">

# Example plugin

![Moodle](https://img.shields.io/badge/Moodle-5.0-orange)

`local_example` · Author: Someone · © 2026

**Does one thing** well, with `local_example` and a [link](https://example.com).

## Highlights

- First *feature*.
- Second feature with `code_span`
+ Third feature

## Installation

- Not a feature
"""


class ParsingTest(unittest.TestCase):
    def test_component_from_repo(self):
        self.assertEqual(bc.component_from_repo("moodle-qtype_confidence"), "qtype_confidence")
        self.assertEqual(bc.component_from_repo("moodle-quizaccess_shield"), "quizaccess_shield")
        self.assertIsNone(bc.component_from_repo("MMSS"))
        self.assertIsNone(bc.component_from_repo("examguard-releases"))

    def test_parse_version_php(self):
        meta = bc.parse_version_php(VERSION_PHP)
        self.assertEqual(meta["component"], "qtype_confidence")
        self.assertEqual(meta["release"], "1.0.0")
        self.assertEqual(meta["maturity"], "stable")
        self.assertEqual(meta["requires"], 2024100700)
        self.assertEqual(meta["supported"], [405, 503])

    def test_moodle_range(self):
        self.assertEqual(bc.moodle_range({"supported": [405, 503]}), "4.5–5.3")
        self.assertEqual(bc.moodle_range({"supported": [500, 500]}), "5.0")
        self.assertEqual(bc.moodle_range({"requires": 2025041400}), "5.0+")
        self.assertEqual(bc.moodle_range({"requires": 2024100700}), "4.5+")
        self.assertEqual(bc.moodle_range({}), "4.5–5.3")

    def test_parse_pluginname(self):
        lang = "<?php\n$string['pluginname'] = 'Shield: quiz integrity';\n$string['x'] = 'y';\n"
        self.assertEqual(bc.parse_pluginname(lang), "Shield: quiz integrity")
        self.assertEqual(bc.parse_pluginname("$string['pluginname'] = 'Teacher\\'s pet';"), "Teacher's pet")
        self.assertIsNone(bc.parse_pluginname("<?php"))

    def test_readme_summary_skips_badges_and_byline(self):
        self.assertEqual(
            bc.readme_summary(README),
            "Does one thing well, with local_example and a link.",
        )

    def test_readme_summary_heading_in_same_block(self):
        text = "# moodle-local_x\nKeeps the quiz timer in sync with overrides, live.\n"
        self.assertEqual(bc.readme_summary(text), "Keeps the quiz timer in sync with overrides, live.")

    def test_readme_features(self):
        self.assertEqual(
            bc.readme_features(README),
            ["First feature", "Second feature with code_span", "Third feature"],
        )
        self.assertEqual(bc.readme_features("# Title\n\nNo sections here."), [])

    def test_readme_features_wrapped_lines(self):
        readme = (
            "# T\n\n## Features\n\n"
            "- Live preview of typed answers, for example for\n  missing brackets.\n"
            "- Second\n  - nested bullet stays out\n"
            "- Third\n\nA paragraph after the list.\n"
            "- " + "A long first sentence. " + "Then many more words " * 20 + "\n"
        )
        self.assertEqual(
            bc.readme_features(readme),
            [
                "Live preview of typed answers, for example for missing brackets",
                "Second",
                "Third",
                "A long first sentence",
            ],
        )

    def test_two_line_summary(self):
        short = "Short summary."
        self.assertEqual(bc.two_line_summary(short), short)
        long = "First sentence is here. " + "Second sentence goes on and on " * 10
        self.assertEqual(bc.two_line_summary(long), "First sentence is here.")
        nosent = "word " * 60
        out = bc.two_line_summary(nosent)
        self.assertTrue(out.endswith("…"))
        self.assertLessEqual(len(out), 161)

    def test_clean_tag(self):
        self.assertEqual(bc.clean_tag("v0.4.1 (smarter search)"), "v0.4.1")
        self.assertEqual(bc.clean_tag("v3.0.1-beta"), "v3.0.1-beta")
        self.assertEqual(bc.clean_tag("1.0.0"), "1.0.0")
        self.assertIsNone(bc.clean_tag(None))

    def test_category_for(self):
        self.assertEqual(bc.category_for("qtype_x"), "Assessment & Question Types")
        self.assertEqual(bc.category_for("quizaccess_x"), "Exam Security & Proctoring")
        self.assertEqual(bc.category_for("format_x"), "Course Formats & Blocks")
        self.assertEqual(bc.category_for("block_x"), "Course Formats & Blocks")
        self.assertEqual(bc.category_for("local_x"), "AI & Study Tools")
        self.assertEqual(bc.category_for("assignfeedback_x"), "AI & Study Tools")
        self.assertEqual(bc.category_for("tool_x"), "Admin & Dev Utilities")
        self.assertEqual(bc.category_for("qbank_x"), "Admin & Dev Utilities")
        self.assertEqual(bc.category_for("unknown_x"), bc.DEFAULT_CATEGORY)
        self.assertEqual(bc.category_for(None), bc.DEFAULT_CATEGORY)


class IconTest(unittest.TestCase):
    def test_generate_icon_is_deterministic_and_escaped(self):
        a = bc.generate_icon("Turbo <Suite>", "Admin & Dev Utilities", "moodle-tool_turbo")
        b = bc.generate_icon("Turbo <Suite>", "Admin & Dev Utilities", "moodle-tool_turbo")
        self.assertEqual(a, b)
        self.assertIn(">TS</text>", a)
        self.assertIn("Turbo &lt;Suite&gt;", a)
        self.assertTrue(bc.is_safe_svg(a.encode()))

    def test_single_word_initials(self):
        svg = bc.generate_icon("Timeline", "Assessment & Question Types", "moodle-qtype_timeline")
        self.assertIn(">Ti</text>", svg)

    def test_is_safe_svg(self):
        self.assertTrue(bc.is_safe_svg(b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0"/></svg>'))
        self.assertFalse(bc.is_safe_svg(b"<svg><script>alert(1)</script></svg>"))
        self.assertFalse(bc.is_safe_svg(b'<svg onload="x()"></svg>'))
        self.assertFalse(bc.is_safe_svg(b'<svg><a href="javascript:x()"/></svg>'))
        self.assertFalse(bc.is_safe_svg(b"not an svg"))


class DrawingTest(unittest.TestCase):
    SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 570"></svg>'

    class FakeGitHub:
        def __init__(self, files):
            self.files = files

        def raw(self, owner, repo, ref, path):
            return self.files.get(path)

    def resolve(self, files, **entry):
        gh = self.FakeGitHub(files)
        return bc.resolve_drawing(gh, "Fliega", {"slug": "moodle-local_a", "repo_url": "https://github.com/Fliega/moodle-local_a", **entry})

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.object(bc, "DRAWING_DIR", Path(folder.name) / "drawings")
        patch.start()
        self.addCleanup(patch.stop)

    def test_pair_is_copied_with_its_size(self):
        pair = {f"docs/images/hero-{t}.svg": self.SVG for t in ("light", "dark")}
        self.assertEqual(self.resolve(pair), {"light": "assets/drawings/moodle-local_a-light.svg",
                                              "dark": "assets/drawings/moodle-local_a-dark.svg", "width": 1000, "height": 570})

    def test_incomplete_or_unsafe_pair_is_left_out_and_removed(self):
        pair = {f"docs/images/hero-{t}.svg": self.SVG for t in ("light", "dark")}
        self.resolve(pair)
        bad = {**pair, "docs/images/hero-dark.svg": self.SVG.replace(b"></svg>", b"><script/></svg>")}
        self.assertIsNone(self.resolve(bad))
        self.assertEqual(list(bc.DRAWING_DIR.glob("*")), [])
        self.assertIsNone(self.resolve({"docs/images/hero-light.svg": self.SVG}))

    def test_plugin_of_a_suite_uses_the_drawing_of_the_suite(self):
        pair = {f"docs/images/hero-{t}.svg": self.SVG for t in ("light", "dark")}
        self.assertIsNotNone(self.resolve(pair, path="a"))


class SelectionTest(unittest.TestCase):
    def repo(self, name, **kw):
        base = {"name": name, "private": False, "visibility": "public", "fork": False, "archived": False}
        base.update(kw)
        return base

    def test_select_repos(self):
        repos = [
            self.repo("moodle-qtype_a"),
            self.repo("moodle-local_private", private=True, visibility="private"),
            self.repo("moodle-project-state"),
            self.repo("moodle-block_fork", fork=True),
            self.repo("moodle-tool_old", archived=True),
            self.repo("MMSS"),
            self.repo("examguard-releases"),
            self.repo("moodle-format_hidden"),
        ]
        overrides = {"examguard-releases": {"include": True}, "moodle-format_hidden": {"exclude": True}}
        names = [r["name"] for r in bc.select_repos(repos, overrides)]
        self.assertEqual(names, ["moodle-qtype_a", "examguard-releases"])

    def test_apply_overrides_validates_category(self):
        entry = {"slug": "moodle-qtype_a", "category": "Assessment & Question Types", "title": "A"}
        out = bc.apply_overrides(dict(entry), {"title": "B"})
        self.assertEqual(out["title"], "B")
        with self.assertRaises(ValueError):
            bc.apply_overrides(dict(entry), {"category": "Nope"})


class SuiteTest(unittest.TestCase):
    """A repository with several plugins, each in a folder."""

    class FakeGitHub:
        files = {
            "alpha/version.php": VERSION_PHP.replace("qtype_confidence", "local_alpha"),
            "alpha/lang/en/local_alpha.php": "$string['pluginname'] = 'AlphaPlugin';",
            "alpha/README.md": README,
            "README.md": "A text about the whole suite, not about one plugin.",
        }

        def raw(self, owner, repo, ref, path):
            text = self.files.get(path)
            return text.encode() if text else None

        def latest_release(self, owner, repo):
            return "v9.9.9"

    REPO = {"name": "Suite", "html_url": "https://github.com/Fliega/Suite", "description": "The suite"}

    def test_entry_of_a_folder(self):
        e = bc.build_entry(self.FakeGitHub(), "Fliega", self.REPO, "alpha")
        self.assertEqual(e["slug"], "moodle-local_alpha")
        self.assertEqual(e["title"], "AlphaPlugin")
        self.assertEqual(e["release"], "v1.0.0")
        self.assertEqual(e["repo_url"], "https://github.com/Fliega/Suite")
        self.assertEqual(e["source_url"], "https://github.com/Fliega/Suite/tree/main/alpha")
        self.assertIsNone(e["releases_url"])
        self.assertTrue(e["summary"].startswith("Does one thing"))

    def test_missing_folder_is_an_error(self):
        with self.assertRaises(RuntimeError):
            bc.build_entry(self.FakeGitHub(), "Fliega", self.REPO, "gone")

    def test_suite_paths(self):
        self.assertEqual(bc.suite_paths({"name": "Suite"}, {"Suite": ["a", "b"]}), ["a", "b"])
        self.assertEqual(bc.suite_paths({"name": "moodle-local_x"}, {"Suite": ["a"]}), [""])


class DataFilesTest(unittest.TestCase):
    def test_catalog_is_consistent(self):
        catalog = json.loads((ROOT / "data" / "plugins.json").read_text(encoding="utf-8"))
        self.assertEqual(catalog["categories"], bc.CATEGORIES)
        slugs = set()
        for p in catalog["plugins"]:
            self.assertNotIn(p["slug"], slugs)
            slugs.add(p["slug"])
            self.assertIn(p["category"], bc.CATEGORIES)
            self.assertTrue(p["title"])
            self.assertTrue(p["summary"], p["slug"])
            self.assertTrue((ROOT / p["icon"]).is_file(), p["icon"])
            self.assertTrue(p["repo_url"].startswith("https://github.com/"))
        self.assertNotIn("moodle-project-state", slugs)

    def test_overrides_reference_known_categories(self):
        overrides = json.loads((ROOT / "data" / "overrides.json").read_text(encoding="utf-8"))
        for slug, ov in overrides["plugins"].items():
            if "category" in ov:
                self.assertIn(ov["category"], bc.CATEGORIES, slug)

    def test_icon_tile_flag_matches_icon_file(self):
        catalog = json.loads((ROOT / "data" / "plugins.json").read_text(encoding="utf-8"))
        for p in catalog["plugins"]:
            self.assertEqual(p.get("icon_tile"), bc.icon_is_tile(p["icon"]), p["slug"])

    def test_featured_override_is_applied(self):
        entry = {"slug": "s", "title": "A", "category": bc.CATEGORIES[0]}
        self.assertTrue(bc.apply_overrides(dict(entry), {"featured": True})["featured"])

    def test_drawings_exist_and_are_safe(self):
        catalog = json.loads((ROOT / "data" / "plugins.json").read_text(encoding="utf-8"))
        for p in catalog["plugins"]:
            for theme in ("light", "dark") if p.get("drawing") else ():
                path = ROOT / p["drawing"][theme]
                self.assertTrue(path.is_file() and bc.is_safe_svg(path.read_bytes()), path.name)

    def test_icons_are_safe(self):
        for icon in (ROOT / "assets" / "icons").glob("*.svg"):
            self.assertTrue(bc.is_safe_svg(icon.read_bytes()), icon.name)


if __name__ == "__main__":
    unittest.main()
