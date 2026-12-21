# ClearTerm 3

ClearTerm sits on top of the green work terminal and shows the same screen again, tidied up:
white (or warm "easy on the eyes") background, clear black Arial text in normal lower case, proper
tables, rounded boxes for pop-ups and little key caps for the F-key hints. You keep typing into the
terminal as normal: ClearTerm never takes the keyboard and clicks go straight through it.

The overlay and order training run locally. Settings, a diagnostic log and learned character
shapes are stored on this computer. **Save a snapshot** separately saves two pictures in
`Documents\ClearTerm`. These can contain sensitive details. The updater contacts GitHub only
when you request an update.

## Order training

**Try it first.** Open **Order training → Try example → Rehearse PO**. The sample shows a
product code followed by Tab and a quantity followed by Enter. Three fictional products generate
six proposed steps. Change the sample, then press **Preview steps**. This release never types a
value into another window, submits an order or checks a product against your catalogue.

### Record one test line

1. Use an approved test session with invented data. Sign in first and navigate to the empty
   order line. Avoid passwords and personal information. For a practice recording, open
   `TradeCounter-Test-Terminal.exe` and press Enter to change its screens.
2. In the main ClearTerm panel press **Refresh** and choose the right window. If two windows
   have the same title, check the position shown. Choose **Order training → Record window**.
   The overlay can be on or off.
3. Read the warning. The default replay uses a coarse grid of occupied blocks. **Keep readable
   pictures** is an optional setting for test data only. Those pictures can contain everything
   visible in the terminal. Press **Start recording**. Click the selected window if needed.
   Wait for the red recording bar.
4. Enter one example product and quantity as usual. Allow a short pause before pressing
   each navigation key. Stop **before** confirming or posting an order. The recorder marks
   Tab, Shift+Tab, Enter, Esc, arrows, Home, End, Page Up, Page Down and F1–F12. It never
   registers character keys or reads the clipboard. Window changes pause capture. Click
   **Resume** to continue. A dialog drawn inside the same window stays in the replay.
5. Click **Stop & review**. Select a key on the left. Label the field you were in just before
   pressing it. Use **Before**, **After** or the slider to check the picture. Amber marks
   a change and blue marks a proposed field. Readable pictures open in high contrast.
   Select **Original colours** to compare them against the green screen. Drag over the field to adjust its box, or
   clear the box. Add a missed step at the slider position or remove an extra one.
6. Give exactly one **Product code** and one **Quantity** step the **Each line** setting.
   Keep any navigation between them in the same group. Use **Before lines** and
   **After lines** for one-off actions. Mark redundant steps **Ignore**.
7. **Save workflow** writes a JSON file of field types, navigation choices, repeat groups
   and optional box coordinates. It excludes ignored steps, pictures, values, timings and
   window titles. Reopen it with **Open workflow**. Use **Clear** to discard the in-memory
   replay. The workflow describes your demonstration. There is no automatic input or model training.

### Rehearse a purchase order

Open **Rehearse PO** and use **Open PO** or paste two columns, code first. Use UTF-8
CSV, TSV or TXT, the first sheet of an XLSX file, or a simple PDF with selectable text.
Use a header such as `Product code` and `Qty` in a multi-column table. The importer expects
positive quantities with a decimal point if needed. Use text cells for codes with leading
zeros. It skips formula cells and some numeric formats. The limit is 12 MB, 30 PDF pages,
500 order lines and 5,000 proposed steps. No macros are run. Use trusted local documents.

Compare **every line** to the original, including units, leading zeros, duplicates and missed
lines. The number of skipped rows can include unrelated text. Scans and complex layouts
may produce missing or incorrect suggestions. Edit the draft and press **Preview steps**.
The PO window has no connection to the terminal. Closing it discards the draft.

### Recording limits

The recorder samples the selected client window up to about six times per second and keeps
changed frames in memory. It pauses if Windows cannot provide the window picture. There is
no desktop capture fallback for training. A recording ends after 10 minutes including pauses,
300 keys, 2,400 changed pictures or 64 MiB of compressed pictures, whichever comes first.
Fast presses, repeated held keys and small visual changes may be missed. The masked view
hides detail but may still reveal layout. Native password controls and some sign-in titles
block capture. A password prompt drawn inside a terminal cannot be detected reliably.
Stop before handling sensitive data. Use a local, non-synchronised folder for workflows.

## Using it

1. Run `ClearTerm.exe` (no install, no admin rights). The ClearTerm panel opens.
2. Open the terminal, press **Refresh**, pick the terminal in the list and press **Use this window**.
3. Click the terminal. The tidy version appears over it after a moment (a second or two the very
   first time, while ClearTerm works out the terminal's font). While it works that out, a small
   "ClearTerm is getting ready" card with a progress bar sits on the terminal, and the panel says
   what it is trying.
4. **`** (the key left of 1) shows or hides the overlay while the terminal is the window in front.
   It only does that there, so ` still types normally in every other program (untick "` key ... does it
   too" on the panel if the terminal ever needs a `). **Ctrl + Alt + F8** works at any time, and so
   does the button on the panel.

The panel also has: colours (Easy on the eyes, White, Blue grey, High contrast), font (Arial,
Segoe UI, Verdana, Tahoma, Calibri), text size and how often to check for changes. Your choices are
remembered (`%APPDATA%\ClearTerm\settings.json`).

The bottom of the panel is a log of what ClearTerm is doing (which layouts and fonts it tried,
what it chose, and any errors). **Copy log** copies it, to paste into a message when something goes
wrong. It never holds the terminal's text. It is also saved to `%APPDATA%\ClearTerm\log.txt`,
started afresh each time ClearTerm opens.

## Updating

Under the log, choose **Check for updates**. When there is a newer version the line turns
green. Press **Update now** to download and verify the new executable. ClearTerm closes,
replaces its own executable and reopens. Check the version in the title bar.

If the download fails or doesn't match (no internet, or the work network blocks GitHub), the old
ClearTerm is left exactly as it was and the panel says why. ClearTerm has to be able to write to its own
folder to update: if it can't, move `ClearTerm.exe` to your Desktop or Documents. This only works from
version 2.3 on: an older ClearTerm has to be downloaded once by hand.

How it works (for whoever changes it): the release workflow puts `ClearTerm-version.json` (version,
commit, size and SHA-256 of the exe) beside `ClearTerm.exe` on the `clearterm` release, and the build
writes the commit into `clearterm/build_info.py`. `clearterm/update.py` compares the published SHA-256
with the running exe's own, downloads to `ClearTerm-update.exe`, and starts that with
`--finish-update`; it copies itself over `ClearTerm.exe` once the old one has closed and starts it with
`--updated`. Tests: `tests/test_update.py`.

The overlay only shows while the terminal is the window in front, and it follows the terminal when
you move or resize it.

## What it changes and what it never changes

- Headings, labels, menu items and descriptions go into sentence case: `CONCRETE LINTEL` becomes
  "Concrete lintel", `STOCK ENQUIRY / BIN AVAILABILITY` becomes "Stock enquiry / Bin availability".
- Anything with a digit in it stays exactly as the terminal shows it: codes, prices, quantities,
  dates, sizes (`IV-0O01`, `£18.40`, `-001`, `110MM`, `SN8`). So do abbreviations (VAT, PVC, BSP).
  Codes are shown in a typewriter font where 0 and O look different.
- If ClearTerm isn't sure of a character, it does not guess: it shows the terminal's own pixels
  for that word on a pale amber patch.
- The terminal's block cursor (where you are typing) is shown as a small coloured bar in the same
  place on the tidy page, and moves as soon as the terminal's does.
- If it can't read a screen at all (a font it doesn't know, or text too tiny), it shows the
  terminal's own picture in the new colours with a note at the top.

## How it works (for whoever works on it next)

| File | What it does |
| --- | --- |
| `clearterm/studio.py` | Order training, visible recording controls and local review screens. |
| `clearterm/recorder.py`, `win/training_source.py` | Selected-window checks, navigation markers and PrintWindow only. |
| `clearterm/training.py` | Replay, workflow validation, save and load, rehearsal expansion. |
| `clearterm/purchase.py` | Local purchase order table extraction and review checks. |
| `clearterm/grid.py` | Finds the character grid (cell size and position) from the gaps between letters. |
| `clearterm/ocr.py` | Reads each cell by comparing it with every character of the likely fonts, drawn by Windows itself (`win/gdiglyphs.py`). Picks the font that fits, trusts a character only when it is clearly nearer one shape than any other, and remembers cells it has read before. |
| (speed) | `ocr.Reader.read` only reads the cells that changed since the last screenshot (and their neighbours), unless a reverse-video bar is nearby, the colours changed or many cells changed; the result is checked to be identical to a full read (`tests/test_speed.py`). `app.py` looks again within 10 ms of a key press (`GetLastInputInfo`, which says when, never which key) and every 30 ms for 1.5 s after it, so typing shows straight away; the refresh setting only applies while nothing happens. `render.py` keeps the rounded shapes and text widths it has made. |
| `clearterm/learn.py`, `win/winocr.py` | Learns a terminal font ClearTerm doesn't have (the work terminal is wIntegrate, whose old sessions use its own blocky raster font, "IBSfont", which can't be downloaded). Windows' own text reader (Windows.Media.Ocr: built in, offline) reads the screen; its words are matched to the cells; cells that look alike are grouped and each group is named by vote (at least 2 readings, 80% agreeing; look-alikes like O/0, l/1, S/5 need more). Line pieces and underscores are known by shape alone. A name that doesn't suit the shape (a small o called O) or clashes with another group's is dropped, so a misreading never shows: an unknown cell keeps its original pixels. The learned letter pictures (never any screen text) are kept in `%APPDATA%\ClearTerm\learned` and used straight away next time. Underlines are taken off the letters and drawn as a line. `tools/work_pages.py OUTDIR 2` runs made-up copies of the 8 real work screens (drawn in a blocky stand-in font) through it; `tests/test_learn.py` does the same with pretend readers. Only the app (and those) learn: a plain `Pipeline()` never does. |
| `clearterm/layout.py` | Turns the characters into a page: titles, pop-up boxes (and what's behind them, from memory), tables (even ragged ones), label/value fields, totals, menus, key hints, warnings. Menus with a short code in front of each option (`EPOS.  1. SALES ORDER PROCESSING`) or picked by a code (`CPW.. Change your Password`) become one list with the code in a tag (a shaky option number is kept as pixels inside the list); text in two columns is shown side by side; dashes or `=` round a heading are taken off. |
| `clearterm/casing.py` | The lower-case rules. |
| `clearterm/render.py`, `theme.py` | Draws the tidy page. Add a colour theme in `theme.py`. |
| `clearterm/win/` | Windows parts: capture (`PrintWindow`, so the overlay never sees itself), the overlay window, Windows API declarations. |
| `clearterm/app.py` | The control panel and the loop that keeps the overlay up to date. |
| `clearterm/synth.py` | A copy of the Trade Counter Test Terminal's 8 screens drawn with Pillow, for tests on any computer. |
| `clearterm/stress.py` | Made-up terminal pages of every sort from a seed (menus, forms, tables, 132-column reports, pop-ups, reverse-video bars, every style of key bar, green / amber / white / cyan / blue screens), for stress tests. |

Tests: `python -m unittest discover -s tests` (about a minute). `python tools/preview.py OUTDIR`
saves before/after pictures of the 8 test screens. `python tools/stress.py OUTDIR 150` runs 150 made-up
pages through one overlay, one after another, and reports every misread; `tools/win_pages.py` does the same on
Windows with the pages drawn by Windows itself (plain, smoothed and ClearType text), and `tools/why.py SEED`
lists every grid tried on a page that wasn't read. 24 of the made-up pages (`TERMINAL_SEEDS` in stress.py) are
also screens 9 to 32 of the Test Terminal: after changing stress.py, run `python3 tools/make_terminal_pages.py`
to rewrite `desktop/test-terminal/pages.h` (a test fails until you do). `python run_clearterm.py --selftest OUTDIR` does
the same from the .exe.

The GitHub workflow `.github/workflows/clearterm.yml` builds `ClearTerm.exe` on Windows and gives it
a quick check: it runs the .exe over the test terminal with real key presses and clicks
(`tools/win_live.py`, a few minutes). When that passes, `clearterm-release.yml` puts it on the
download straight away. The thorough checks (the tests on Windows, every test terminal screen read
in Windows' own fonts with `tools/win_check.py`, and lots of made-up pages) are in
`clearterm-checks.yml` ("ClearTerm full test"), which only runs when started by hand (when
detailedfoil asks for a full test) and never holds up the download.

To build the .exe yourself on Windows: install Python 3.12, then in this folder
`pip install -r requirements.txt pyinstaller` and
`pyinstaller --onefile --windowed --name ClearTerm run_clearterm.py`. It appears in `dist\`.

## Still to check on a work PC

- Test one order line using authorised dummy data in wIntegrate. Check capture and field
  positions, focus pauses, keyboard timing and PO formats before using the workflow.

- The real terminal's font: ClearTerm knows Consolas, Lucida Console, Courier New, Cascadia Mono,
  Terminal, Fixedsys and a few more, and learns any other with Windows' own text reader (since 2.4).
  Photos of the real screens (10 Dec 2026) show a blocky raster font with tall cells, bold bright text,
  underlined headings and lines, a box with its title in the top line and a `| Finish | Next |` key bar.
  A real screenshot (not a photo) is still needed to confirm the learning works on it.
- Display scaling of 125% or 150%, and two monitors.
- Work PCs can block unsigned programs; IT may need to allow it.
- Remote desktop or Citrix windows may not hand their picture over; ClearTerm then copies the screen
  instead (it keeps the overlay out of that copy on Windows 10 2004 and later).
