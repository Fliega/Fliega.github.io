# Test plan

Tester: ______  Date: ______  Commit: ______  Browser: ______  Device: ______

The showcase at <https://fliega.com/> is a static page. Two things can go wrong: the catalog holds wrong or
incomplete data, or the page shows it badly.

## Setup

- Python 3.9 or later, Node.js 22, no packages to install
- A GitHub token for rebuilding the catalog, else the API stops after a few requests

```bash
python3 -m http.server 8000
```

Then open <http://localhost:8000/>. Opening `index.html` as a file does not work, because the scripts are modules.

## Test data

| Data | Where |
|---|---|
| Catalog with all public plugins | `data/plugins.json`, made by `scripts/build_catalog.py` |
| Corrections by hand | `data/overrides.json` |
| Suite with three plugins in one repository | `MMSS`: `local_courseforge`, `local_gradeflow`, `local_pulseboard` |
| Plugin that starts at Moodle 5.1 | `moodle-qtype_multistage` |

## Automatic tests

| What | Command | Passed when |
|---|---|---|
| Catalog builder and page | `python3 -m unittest discover -s tests` | the last line is `OK` |
| One test | `python3 -m unittest tests.test_build_catalog.ParsingTest.test_readme_features` | `OK` |
| Search, sorting, install command, and the whole page with the real catalog | `node --test tests/*.test.mjs` | `fail 0` |
| One of them | `node --test --test-name-pattern="theme" tests/page.test.mjs` | `fail 0` |
| Catalog fits the overrides | `python3 scripts/build_catalog.py --offline`, then `git diff --exit-code -- data` | no difference |

## Short round

- [ ] TP-01 The page opens without an error in the browser console.
- [ ] TP-02 The number beside the logo, the figure above "Plugins", the tab "All" and the line above the cards agree.
- [ ] TP-03 Search for `quiz exam`: only cards with both words stay. Search for `zzzz`: no card, and a message says so.
- [ ] TP-04 Each category tab shows as many cards as its number says.
- [ ] TP-05 Sort alphabetically: Academic Survey comes first, and AIBridge stands before AlgebraPro.
- [ ] TP-06 "Details" of AlgebraPro opens the panel. Escape closes it.
- [ ] TP-07 "GitHub" on a card opens the repository of that plugin.
- [ ] TP-08 The button for the dark theme changes the whole page, and the choice is kept after a reload.
- [ ] TP-09 On a phone (390 pixels) nothing has to be scrolled sideways.
- [ ] TP-37 Every card starts with the drawing of its plugin, the same one as in its panel, and no text in it is cut off.
  The titles of a row stand at one height. After a change of the theme all drawings have the new colours, also those of
  cards that a search had hidden. The colours are quieter than in the panel, and full while the mouse is on the card.
- [ ] TP-38 Type a word letter by letter: the drawings of the cards that stay do not disappear and draw themselves again.

## Catalog

- [ ] TP-10 Rebuild with `GH_TOKEN=$(gh auth token) python3 scripts/build_catalog.py`. Every public repository named
  `moodle-<component>` is listed, private and archived ones are not.
- [ ] TP-11 The version of each plugin is the one of its newest release, or of `version.php` where there is no release.
- [ ] TP-12 No highlight ends in the middle of a sentence. READMEs wrap their lines at about 120 characters, and the text
  has to go on after the line break. (Covered by `test_readme_features_wrapped_lines`.)
- [ ] TP-13 A highlight of more than 300 characters is cut after a whole sentence.
- [ ] TP-14 Nested bullets of a README do not appear as highlights.
- [ ] TP-15 The three plugins of MMSS have a card each, with their own version.
- [ ] TP-16 Change the title of a plugin in `data/overrides.json` and run the builder with `--offline`: the card has the
  new title. A misspelled category stops the builder or the tests.
- [ ] TP-17 Run the builder twice: the second run changes nothing.
- [ ] TP-18 Run it without network or with a wrong token: it ends with an error and leaves `data/plugins.json` as it was.

## Page

- [ ] TP-20 Search by component (`qtype_unichem`), by title (`Chemistry`) and with upper case and several spaces.
- [ ] TP-21 Search for `<img src=x onerror=alert(1)>`: no card, no alert.
- [ ] TP-22 Search and a category together: the count belongs to both.
- [ ] TP-23 Choose a category and an order, then reload: both are kept in the address.
- [ ] TP-24 Open `#plugin=moodle-local_gradeflow`: the panel of GradeFlow opens. Listings elsewhere link to addresses of
  this form, so they must go on working.
- [ ] TP-25 Open `#plugin=moodle-does_not_exist`: the page shows the catalog and no error.
- [ ] TP-26 The install command of a normal plugin clones into the right folder. The one of a suite plugin copies only its
  own folder.
- [ ] TP-27 "Copy" puts the whole command on the clipboard.
- [ ] TP-28 Forbid the clipboard for the page, then press "Copy": the button says "Selected", the command is marked, and
  Command C or Control C copies it.
- [ ] TP-29 Open `#plugin=moodle%`, a link that was cut in a mail: the catalog appears, and the next good link works
  without a reload.
- [ ] TP-35 Block `data/plugins.json` in the network tab: a message asks to reload, and typing into the search field
  does not replace it with "0 plugins".
- [ ] TP-36 Throttle the network to "slow 3G" and type a word while "Loading the catalog" stands there: when the cards
  arrive, only those that fit the word are shown.
- [ ] TP-39 On <https://fliega.com/>, with the network tab open: loading the page sends one request to
  `fliega.goatcounter.com/count` with `p=/`, also when the address has a search in it. Opening Timeline sends one more with
  `p=plugin/qtype_timeline`. Both appear in the GoatCounter dashboard. On `localhost` nothing is counted.
- [ ] TP-40 Open `#plugin=moodle-local_gradeflow` in a new tab: the visit and `plugin/local_gradeflow` are both counted.
- [ ] TP-41 Block `gc.zgo.at`, then block all site data in the browser: the page and the panels work as usual.

## Keyboard and screen reader

- [ ] TP-30 Tab from the top: "Skip to plugins" appears first and jumps to the catalog.
- [ ] TP-31 Command K or Control K puts the cursor into the search field.
- [ ] TP-32 The arrow keys move between the category tabs.
- [ ] TP-33 After the panel is closed, the focus is back on the button that opened it.
- [ ] TP-34 With "reduce motion" switched on in the system, the cards do not fade in.

## Real test

1. Rebuild the catalog from GitHub.
2. Request every address in `data/plugins.json`. Each one has to answer with 200.
3. Compare the release of every plugin with its `version.php`.
4. Look at the page at 390, 768, 1366 and 1920 pixels, light and dark, with the panel open and closed.
5. After the merge, compare <https://fliega.com/data/plugins.json> with the file on `main`. GitHub Pages needs a
   minute or two.

| Figure | Value | Limit |
|---|---|---|
| Plugins in the catalog, 26 December 2026 | 41 | all public ones |
| Different links in the catalog | 80 | none broken |

## Tracing a bug

- Wrong text on a card: look into `data/overrides.json` first, it wins over the README and the description on GitHub.
- Old version on a card: see the last run of `sync-catalog.yml` in the Actions tab.
- Empty page: the browser console names the script or the file that did not load.
- A report needs the address with everything after `?` and `#`, the browser, and the width of the window.
