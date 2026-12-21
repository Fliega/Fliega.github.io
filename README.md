# Fliega Moodle plugins

Source of the static showcase for Fliega's open-source Moodle plugins, served with GitHub Pages.

## Layout

| Path | Purpose |
| --- | --- |
| `data/plugins.json` | Generated catalog: one entry per public plugin repository. |
| `data/overrides.json` | Hand-maintained corrections (title, category, summary, features, include/exclude). |
| `assets/icons/` | Plugin icons, copied from each repository's `pix/icon.svg` or `pix/icon.png`, or generated. |
| `scripts/build_catalog.py` | Rebuilds the catalog and icons from the GitHub API. |
| `tests/` | Unit tests for the catalog builder. |

## Rebuilding the catalog

The builder uses only the Python standard library (3.9+). A token is optional but avoids API rate limits.

```bash
GH_TOKEN=$(gh auth token) python3 scripts/build_catalog.py
```

Only public, non-archived, non-fork repositories named `moodle-<component>` are listed. Other public
repositories can be added with `"include": true` in `data/overrides.json`, and any repository can be
hidden with `"exclude": true`.

Categories follow the frankenstyle prefix of the component (`qtype_` is Assessment & Question Types,
`quizaccess_` is Exam Security & Proctoring, and so on); `data/overrides.json` wins where a plugin fits
a different category.

To preview an overrides change without touching the network:

```bash
python3 scripts/build_catalog.py --offline
```

## Tests

```bash
python3 -m unittest discover -s tests
```
