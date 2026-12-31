#!/usr/bin/env python3
"""Build data/plugins.json and assets/icons/ from Fliega's public GitHub repositories.

Only the standard library is used so the script runs unchanged on a laptop and in
GitHub Actions. A token is optional but recommended to avoid API rate limits; it is
read from GITHUB_TOKEN or GH_TOKEN.

Usage:
    python3 scripts/build_catalog.py [--owner Fliega] [--offline]

--offline rebuilds plugins.json from the existing catalog plus overrides without any
network access (useful for editing overrides.json and previewing the result).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ICON_DIR = ROOT / "assets" / "icons"
DRAWING_DIR = ROOT / "assets" / "drawings"
CATALOG_PATH = DATA_DIR / "plugins.json"
OVERRIDES_PATH = DATA_DIR / "overrides.json"

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
USER_AGENT = "fliega-catalog-builder"

# Repositories that are never listed, regardless of visibility.
EXCLUDED_REPOS = {"moodle-project-state"}

CATEGORIES = [
    "Assessment & Question Types",
    "Exam Security & Proctoring",
    "AI & Study Tools",
    "Course Formats & Blocks",
    "Admin & Dev Utilities",
]

# Frankenstyle prefix -> category. Per-repo overrides take precedence.
PREFIX_CATEGORY = {
    "qtype": "Assessment & Question Types",
    "quizaccess": "Exam Security & Proctoring",
    "quiz": "Exam Security & Proctoring",
    "format": "Course Formats & Blocks",
    "block": "Course Formats & Blocks",
    "local": "AI & Study Tools",
    "assignfeedback": "AI & Study Tools",
    "mod": "AI & Study Tools",
    "tool": "Admin & Dev Utilities",
    "qbank": "Admin & Dev Utilities",
}
DEFAULT_CATEGORY = "Admin & Dev Utilities"

# Two-colour gradient per category, used for generated icons.
CATEGORY_COLOURS = {
    "Assessment & Question Types": ("#4f46e5", "#7c3aed"),
    "Exam Security & Proctoring": ("#be123c", "#ea580c"),
    "AI & Study Tools": ("#0891b2", "#0d9488"),
    "Course Formats & Blocks": ("#16a34a", "#65a30d"),
    "Admin & Dev Utilities": ("#475569", "#0f172a"),
}

MOODLE_BRANCHES = {
    405: "4.5", 500: "5.0", 501: "5.1", 502: "5.2", 503: "5.3", 600: "6.0",
}


# --------------------------------------------------------------------------- HTTP

class GitHub:
    """Minimal GitHub REST/raw client."""

    def __init__(self, token: str | None) -> None:
        self.token = token

    def _request(self, url: str, accept: str = "application/vnd.github+json") -> bytes | None:
        headers = {"User-Agent": USER_AGENT, "Accept": accept}
        if self.token and url.startswith(API):
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise RuntimeError(f"GET {url} failed: HTTP {exc.code}") from exc

    def json(self, path: str) -> Any:
        body = self._request(f"{API}{path}")
        return None if body is None else json.loads(body)

    def raw(self, owner: str, repo: str, ref: str, path: str) -> bytes | None:
        return self._request(f"{RAW}/{owner}/{repo}/{ref}/{path}", accept="*/*")

    def public_repos(self, owner: str) -> list[dict]:
        repos: list[dict] = []
        page = 1
        while True:
            batch = self.json(f"/users/{owner}/repos?type=owner&per_page=100&page={page}")
            if not batch:
                break
            repos.extend(batch)
            if len(batch) < 100:
                break
            page += 1
        return repos

    def latest_release(self, owner: str, repo: str) -> str | None:
        rel = self.json(f"/repos/{owner}/{repo}/releases/latest")
        if rel and rel.get("tag_name"):
            return rel["tag_name"]
        tags = self.json(f"/repos/{owner}/{repo}/tags?per_page=1")
        return tags[0]["name"] if tags else None


# ----------------------------------------------------------------------- Parsing

def component_from_repo(name: str) -> str | None:
    """moodle-qtype_confidence -> qtype_confidence."""
    m = re.fullmatch(r"moodle-([a-z]+_[a-z0-9_]+)", name)
    return m.group(1) if m else None


def parse_version_php(text: str) -> dict:
    """Extract component, release, maturity, requires and supported from version.php."""
    out: dict[str, Any] = {}
    for key in ("component", "release"):
        m = re.search(rf"\$plugin->{key}\s*=\s*['\"]([^'\"]+)['\"]", text)
        if m:
            out[key] = m.group(1)
    m = re.search(r"\$plugin->maturity\s*=\s*MATURITY_([A-Z]+)", text)
    if m:
        out["maturity"] = m.group(1).lower()
    m = re.search(r"\$plugin->requires\s*=\s*(\d{10})", text)
    if m:
        out["requires"] = int(m.group(1))
    m = re.search(r"\$plugin->supported\s*=\s*\[\s*(\d+)\s*,\s*(\d+)\s*\]", text)
    if m:
        out["supported"] = [int(m.group(1)), int(m.group(2))]
    return out


def branch_label(branch: int) -> str:
    if branch in MOODLE_BRANCHES:
        return MOODLE_BRANCHES[branch]
    return f"{branch // 100}.{branch % 100}"


def requires_to_branch(requires: int) -> int | None:
    """Map a Moodle version number to its branch (only the releases we target)."""
    table = [
        (2025100600, 501), (2025041400, 500), (2024100700, 405),
    ]
    for threshold, branch in table:
        if requires >= threshold:
            return branch
    return None


def moodle_range(meta: dict) -> str:
    sup = meta.get("supported")
    if sup:
        lo, hi = branch_label(sup[0]), branch_label(sup[1])
        return lo if lo == hi else f"{lo}–{hi}"
    req = meta.get("requires")
    branch = requires_to_branch(req) if req else None
    return f"{branch_label(branch)}+" if branch else "4.5–5.3"


def parse_pluginname(text: str) -> str | None:
    m = re.search(r"\$string\[['\"]pluginname['\"]\]\s*=\s*(['\"])(.*?)(?<!\\)\1\s*;", text)
    return m.group(2).replace("\\'", "'") if m else None


def _strip_md(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", text)
    text = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


_SKIP_PREFIXES = ("[!", "![", "<", "|", "```", "- ", "* ", "+ ", ">", "[![")
_SKIP_MARKERS = ("Author:", "©", "(c)")

# Section headings whose bullets describe what a plugin offers, in preference order.
FEATURE_HEADINGS = (
    r"(key\s+)?features", r"highlights", r"what you get", r"what it does",
    r"what learners get", r"capabilities at a glance",
)


def readme_summary(text: str) -> str | None:
    """First prose paragraph after the title, ignoring badges, headings and bylines."""
    for block in re.split(r"\n\s*\n", text):
        lines = [ln for ln in block.strip().splitlines() if not ln.lstrip().startswith("#")]
        block = "\n".join(lines).strip()
        if not block or block.startswith(_SKIP_PREFIXES):
            continue
        if any(marker in block for marker in _SKIP_MARKERS):
            continue
        plain = _strip_md(block)
        if len(plain) >= 30:
            return plain
    return None


def readme_features(text: str, limit: int = 5) -> list[str]:
    """Bullets from the first recognised features section of a README."""
    m = None
    for heading in FEATURE_HEADINGS:
        m = re.search(rf"^##+\s*{heading}\b.*$", text, re.IGNORECASE | re.MULTILINE)
        if m:
            break
    if not m:
        return []
    section = text[m.end():]
    nxt = re.search(r"^##\s", section, re.MULTILINE)
    if nxt:
        section = section[:nxt.start()]
    bullets = []
    collecting = False
    for line in section.splitlines():
        bm = re.match(r"^[-*+]\s+(.+)$", line)
        if bm:
            bullets.append(bm.group(1))
            collecting = True
        elif collecting and re.match(r"^\s+(?![-*+]\s|\d+[.)]\s)\S", line):
            # READMEs wrap long bullets: an indented line without a marker continues the one before.
            bullets[-1] += " " + line.strip()
        else:
            collecting = False
    items = [feature_text(_strip_md(bullet)) for bullet in bullets]
    return [item for item in items if item][:limit]


def feature_text(text: str, limit: int = 300) -> str:
    """A bullet as it is shown on the page: whole, or its first sentences when it is very long."""
    return two_line_summary(text, limit).rstrip(".")


def two_line_summary(text: str, limit: int = 160) -> str:
    """Trim to the first sentence(s) fitting within roughly two card lines."""
    text = text.strip()
    if len(text) <= limit:
        return text
    sentences = re.split(r"(?<=[.!?])\s+", text)
    out = ""
    for s in sentences:
        if len(out) + len(s) + 1 > limit:
            break
        out = f"{out} {s}".strip()
    if out:
        return out
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return f"{cut}…"


def clean_tag(tag: str | None) -> str | None:
    """Keep only the version token of a tag or release name ("v0.4.1 (notes)" -> "v0.4.1")."""
    if not tag:
        return None
    m = re.match(r"\s*(v?\d+(?:\.\d+)*(?:[-+][0-9A-Za-z.-]+)?)", tag)
    return m.group(1) if m else tag.strip()


def humanize(component: str) -> str:
    name = component.split("_", 1)[1] if "_" in component else component
    return name.replace("_", " ").title()


def category_for(component: str | None) -> str:
    if not component:
        return DEFAULT_CATEGORY
    return PREFIX_CATEGORY.get(component.split("_", 1)[0], DEFAULT_CATEGORY)


# ------------------------------------------------------------------------- Icons

def generate_icon(title: str, category: str, slug: str) -> str:
    """Deterministic gradient tile with the plugin's initials."""
    c1, c2 = CATEGORY_COLOURS.get(category, CATEGORY_COLOURS[DEFAULT_CATEGORY])
    words = [w for w in re.split(r"[^A-Za-z0-9]+", title) if w]
    if len(words) >= 2:
        initials = (words[0][0] + words[1][0]).upper()
    elif words:
        initials = words[0][:2].capitalize()
    else:
        initials = "?"
    # Small per-slug rotation so tiles in the same category are not identical.
    angle = int(hashlib.sha1(slug.encode()).hexdigest()[:4], 16) % 90
    gid = "g-" + re.sub(r"[^a-z0-9]", "", slug.lower())
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64" '
        f'role="img" aria-label="{html.escape(title)}">\n'
        f'  <defs><linearGradient id="{gid}" gradientTransform="rotate({angle} .5 .5)">'
        f'<stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/>'
        "</linearGradient></defs>\n"
        f'  <rect width="64" height="64" rx="14" fill="url(#{gid})"/>\n'
        '  <text x="32" y="41" text-anchor="middle" font-family="system-ui,-apple-system,'
        'Segoe UI,Roboto,sans-serif" font-size="24" font-weight="700" fill="#fff">'
        f"{html.escape(initials)}</text>\n"
        "</svg>\n"
    )


def is_safe_svg(data: bytes) -> bool:
    """Reject SVGs carrying scripts or event handlers before publishing them."""
    text = data.decode("utf-8", errors="replace").lower()
    if "<svg" not in text:
        return False
    return not re.search(r"<script|\bon[a-z]+\s*=|javascript:|<foreignobject", text)


def write_icon(slug: str, data: bytes, ext: str) -> str:
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    for stale in ICON_DIR.glob(f"{slug}.*"):
        if stale.suffix != f".{ext}":
            stale.unlink()
    path = ICON_DIR / f"{slug}.{ext}"
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)
    return f"assets/icons/{slug}.{ext}"


# ----------------------------------------------------------------------- Catalog

def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def apply_overrides(entry: dict, override: dict) -> dict:
    for key in ("title", "category", "summary", "features", "moodle", "release", "tags", "featured"):
        if key in override:
            entry[key] = override[key]
    if entry["category"] not in CATEGORIES:
        raise ValueError(f"{entry['slug']}: unknown category {entry['category']!r}")
    return entry


def build_entry(gh: GitHub, owner: str, repo: dict, path: str = "") -> dict:
    """Catalog entry of a repository, or of the plugin in the folder path of a suite repository."""
    name = repo["name"]
    ref = repo.get("default_branch") or "main"
    component = component_from_repo(name)
    base = f"{path}/" if path else ""

    meta: dict = {}
    version_php = gh.raw(owner, name, ref, f"{base}version.php")
    if version_php:
        meta = parse_version_php(version_php.decode("utf-8", errors="replace"))
        component = meta.get("component", component)
    if path and not component:
        raise RuntimeError(f"{name}/{path}: no plugin found")

    title = None
    if component:
        lang = gh.raw(owner, name, ref, f"{base}lang/en/{component}.php")
        if lang:
            title = parse_pluginname(lang.decode("utf-8", errors="replace"))
    title = title or (humanize(component) if component else name)

    readme_raw = gh.raw(owner, name, ref, f"{base}README.md")
    readme = readme_raw.decode("utf-8", errors="replace") if readme_raw else ""
    description = "" if path else (repo.get("description") or "").strip()
    summary = description or readme_summary(readme) or ""

    # Tags of a suite repository do not belong to a single plugin.
    release = None if path else clean_tag(gh.latest_release(owner, name))
    if not release and meta.get("release"):
        release = clean_tag(f"v{meta['release'].lstrip('v')}")

    category = category_for(component)
    entry = {
        "slug": f"moodle-{component}" if path else name,
        "component": component,
        "title": title,
        "category": category,
        "summary": two_line_summary(summary) if summary else "",
        "features": readme_features(readme),
        "release": release,
        "maturity": meta.get("maturity"),
        "moodle": moodle_range(meta),
        "repo_url": repo["html_url"],
        "releases_url": f"{repo['html_url']}/releases",
        "topics": repo.get("topics", []),
        "updated": (repo.get("pushed_at") or "")[:10],
        "_ref": ref,
    }
    if path:
        entry["path"] = path
        entry["source_url"] = f"{repo['html_url']}/tree/{ref}/{path}"
        entry["releases_url"] = None
    return entry


def resolve_icon(gh: GitHub | None, owner: str, entry: dict) -> str:
    slug = entry["slug"]
    if gh is not None:
        ref = entry.get("_ref", "main")
        repo = entry["repo_url"].rsplit("/", 1)[-1]
        base = f"{entry['path']}/" if entry.get("path") else ""
        svg = gh.raw(owner, repo, ref, f"{base}pix/icon.svg")
        if svg and is_safe_svg(svg):
            return write_icon(slug, svg, "svg")
        png = gh.raw(owner, repo, ref, f"{base}pix/icon.png")
        if png and png.startswith(b"\x89PNG"):
            return write_icon(slug, png, "png")
    existing = sorted(ICON_DIR.glob(f"{slug}.*"))
    if existing and gh is None:
        return f"assets/icons/{existing[0].name}"
    svg = generate_icon(entry["title"], entry["category"], slug).encode()
    return write_icon(slug, svg, "svg")


def icon_is_tile(icon: str) -> bool:
    """True when the icon is a generated gradient tile (drawn edge to edge, no padding)."""
    path = ROOT / icon
    return path.suffix == ".svg" and path.exists() and b'<linearGradient id="g-' in path.read_bytes()


def drawing_files(slug: str) -> dict[str, Path]:
    return {theme: DRAWING_DIR / f"{slug}-{theme}.svg" for theme in ("light", "dark")}


def resolve_drawing(gh: GitHub | None, owner: str, entry: dict) -> dict | None:
    """The header drawing of the README, one file for each theme. None when the repository has no complete pair."""
    files = drawing_files(entry["slug"])
    if gh is not None:
        repo = entry["repo_url"].rsplit("/", 1)[-1]
        # A plugin of a suite without a drawing of its own shows the one of the suite.
        for base in dict.fromkeys((f"{entry['path']}/" if entry.get("path") else "", "")):
            data = {t: gh.raw(owner, repo, entry.get("_ref", "main"), f"{base}docs/images/hero-{t}.svg") for t in files}
            if all(d and is_safe_svg(d) for d in data.values()):
                DRAWING_DIR.mkdir(parents=True, exist_ok=True)
                for theme, path in files.items():
                    if not path.exists() or path.read_bytes() != data[theme]:
                        path.write_bytes(data[theme])
                break
        else:
            for path in files.values():
                path.unlink(missing_ok=True)
    if not all(path.is_file() for path in files.values()):
        return None
    box = re.search(r'viewBox="0 0 (\d+) (\d+)"', files["light"].read_text(encoding="utf-8"))
    if not box:
        return None
    return {**{t: f"assets/drawings/{p.name}" for t, p in files.items()}, "width": int(box[1]), "height": int(box[2])}


def suite_paths(repo: dict, suites: dict) -> list[str]:
    """Plugin folders of a repository; a repository with a single plugin has the empty path."""
    return suites.get(repo["name"]) or [""]


def select_repos(repos: list[dict], overrides: dict) -> list[dict]:
    chosen = []
    for repo in repos:
        name = repo["name"]
        ov = overrides.get(name, {})
        if repo.get("private") or repo.get("visibility", "public") != "public":
            continue
        if name in EXCLUDED_REPOS or ov.get("exclude"):
            continue
        if repo.get("fork") or repo.get("archived"):
            continue
        if not (component_from_repo(name) or ov.get("include")):
            continue
        chosen.append(repo)
    return chosen


def sort_key(entry: dict) -> tuple:
    return (CATEGORIES.index(entry["category"]), entry["title"].lower())


def build(owner: str, offline: bool) -> dict:
    overrides_doc = load_json(OVERRIDES_PATH, {"plugins": {}})
    overrides = overrides_doc.get("plugins", {})

    if offline:
        current = load_json(CATALOG_PATH, {"plugins": []})
        entries = []
        for e in current["plugins"]:
            e = apply_overrides(dict(e), overrides.get(e["slug"], {}))
            e["icon"] = resolve_icon(None, owner, e)
            e["icon_tile"] = icon_is_tile(e["icon"])
            e.pop("drawing", None)
            if drawing := resolve_drawing(None, owner, e):
                e["drawing"] = drawing
            entries.append(e)
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        gh = GitHub(token)
        suites = overrides_doc.get("suites", {})
        listed = {**overrides, **{name: {"include": True, **overrides.get(name, {})} for name in suites}}
        repos = select_repos(gh.public_repos(owner), listed)
        entries = []
        for repo in repos:
            for path in suite_paths(repo, suites):
                print(f"  {repo['name']}/{path}".rstrip("/"), file=sys.stderr)
                e = build_entry(gh, owner, repo, path)
                e = apply_overrides(e, overrides.get(e["slug"], {}))
                e["icon"] = resolve_icon(gh, owner, e)
                e["icon_tile"] = icon_is_tile(e["icon"])
                if drawing := resolve_drawing(gh, owner, e):
                    e["drawing"] = drawing
                e.pop("_ref", None)
                entries.append(e)
        # Drop pictures of repos that are no longer public.
        keep = {e["slug"] for e in entries}
        for icon in ICON_DIR.glob("*.*"):
            if icon.stem not in keep:
                icon.unlink()
        for drawing in DRAWING_DIR.glob("*.svg"):
            if drawing.stem.rsplit("-", 1)[0] not in keep:
                drawing.unlink()

    entries.sort(key=sort_key)
    return {
        "owner": owner,
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "categories": CATEGORIES,
        "plugins": entries,
    }


def write_catalog(catalog: dict) -> bool:
    """Write plugins.json; skip the write when only the timestamp would change."""
    old = load_json(CATALOG_PATH, None)
    if old is not None:
        a = {k: v for k, v in old.items() if k != "generated"}
        b = {k: v for k, v in catalog.items() if k != "generated"}
        if a == b:
            return False
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CATALOG_PATH.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--owner", default="Fliega")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)

    catalog = build(args.owner, args.offline)
    changed = write_catalog(catalog)
    state = "updated" if changed else "unchanged"
    print(f"{len(catalog['plugins'])} plugins, catalog {state}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
