# Fliega Moodle plugins

Source of the static showcase for Fliega's open-source Moodle plugins, served with GitHub Pages.

## Layout

| Path | Purpose |
| --- | --- |
| `index.html`, `assets/styles.css`, `assets/app.js` | The site: plain HTML, CSS and ES modules, no build step. |
| `data/plugins.json` | Generated catalog: one entry per public plugin repository. |
| `data/overrides.json` | Hand-maintained corrections (title, category, summary, features, featured, include/exclude). |
| `assets/icons/` | Plugin icons, copied from each repository's `pix/icon.svg` or `pix/icon.png`, or generated. |
| `assets/drawings/` | Header drawings for the cards and the detail view, copied from `docs/images/hero-light.svg` and `hero-dark.svg` of each repository. |
| `scripts/build_catalog.py` | Rebuilds the catalog, icons and drawings from the GitHub API. |
| `tests/` | Unit tests for the catalog builder, static checks for the page, and tests of the page in Node.js without packages. |
| `.github/workflows/sync-catalog.yml` | Rebuilds the catalog daily, on demand, and when a plugin is published. |

## Quality

| What | How much |
| --- | --- |
| Catalog builder and page | 33 tests in Python |
| Search, sorting, install command | 6 tests in Node.js |
| Visitors using the whole page: search, categories, links from other sites, panel, keyboard, copy, theme, drawings, visit counts, a server that refuses or hangs | 19 tests in Node.js, on a simulated page without layout |
| Links in the catalog | 80 requested, none broken (26 December 2026) |

No automatic test runs in a real browser. The [test plan](docs/TEST_PLAN.md) lists what to try by hand.

## Rebuilding the catalog

The builder uses only the Python standard library (3.9+). A token is optional but avoids API rate limits.

```bash
GH_TOKEN=$(gh auth token) python3 scripts/build_catalog.py
```

Only public, non-archived, non-fork repositories named `moodle-<component>` are listed. Other public
repositories can be added with `"include": true` in `data/overrides.json`, and any repository can be
hidden with `"exclude": true`.

A repository with several plugins is named under `suites` in `data/overrides.json`, with the folder of
each plugin. Every folder becomes an entry of its own (`moodle-<component>`), and its version comes from
`version.php`:

```json
"suites": { "MMSS": ["courseforge", "gradeflow", "pulseboard"] }
```

Categories follow the frankenstyle prefix of the component (`qtype_` is Assessment & Question Types,
`quizaccess_` is Exam Security & Proctoring, and so on); `data/overrides.json` wins where a plugin fits
a different category.

To preview an overrides change without touching the network:

```bash
python3 scripts/build_catalog.py --offline
```

Set `"featured": true` on a plugin to rank it first under the Featured sort.

## Automatic sync

`sync-catalog.yml` runs every day, from the Actions tab, and on a `plugin-published` dispatch, which
a plugin's release process can send right after the repository goes public:

```bash
gh api repos/Fliega/Fliega.github.io/dispatches -f event_type=plugin-published
```

The workflow commits only when the catalog or a picture actually changed.

## Local preview

The page loads `data/plugins.json` with `fetch`, so open it through a web server rather than as a file:

```bash
python3 -m http.server 8000
```

Filters live in the query string (`?category=security&q=examguard&sort=updated`) and an open plugin in
the hash (`#plugin=moodle-qtype_timeline`), so any view can be linked.

## Visit counts

[GoatCounter](https://www.goatcounter.com) counts visits, and each opened plugin as the event `plugin/<component>`.
Nothing is counted on `localhost`. To leave out your own visits, open `https://fliega.com/#toggle-goatcounter` once in
each browser.

## Tests

```bash
python3 -m unittest discover -s tests
```

```bash
node --test tests/*.test.mjs
```
