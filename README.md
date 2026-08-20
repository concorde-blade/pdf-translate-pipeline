# pdf-translate-pipeline

In-place **PDF → Chinese** translation pipeline. It takes an English PDF
(e.g. a textbook) and produces a Chinese PDF **in the original layout** —
text is redacted and re-inserted into the same boxes, so all figures,
tables, 2-D math (fractions), page breaks and geometry are preserved.

This is the tooling used to translate a 7-chapter electronics textbook
(*Analog Fundamentals*, Floyd/Buchla) into Chinese (397 pages, ~4400 text
blocks). Nothing here contains the book's content — only the reusable
**engine** (the "agent") and the **translation contract** (the "skill").

> Note: no custom Claude sub-agents or skills were involved. Everything is
> plain Python + a documented translation methodology.

---

## What's in the repo

| File | Role |
|---|---|
| `pipeline.py` | **The engine.** Two modes: `extract` (PDF → text blocks) and `build` (source PDF + blocks + translations → Chinese PDF). |
| `INSTRUCTIONS.md` | **The skill.** The full translation contract: 13 rules, structure-word glossary, electronics terminology table, and a pre-delivery QA checklist. |
| `extract2.py` | Phase-2 structural extraction (reading order + structural roles) for a higher-fidelity pass. |
| `fix_blocks.py` | Post-process blocks: recompute dominant font size, reclassify equation-label blocks to *keep*. |
| `clean_trans.py` | Normalize translations: CJK↔Latin spacing, ideographic-space collapse. Idempotent. |
| `merge.py` | Merge per-slice translation batch files into one `chN_translations.jsonl`; verify id coverage. |
| `qa_render.py` | Render specific PDF pages to PNG for visual QA. |
| `scripts/rebuild_driver.py` | Batch-rebuild all chapters in one command (loops the `build` mode). |
| `qa/*.py` | The audit suite: missed-English, small-untranslated-table, image-count, text-on-image, and a final consolidated QA scan. `qa/qaenv.py` centralizes path config (env vars). |

---

## How it works (the agent)

Three stages:

```
┌──────────┐   extract    ┌──────────────┐
│ source   │ ────────────▶│ chN_blocks   │  every text block: id, page, bbox,
│ PDF      │              │ .json        │  lines, size, color, kind
└──────────┘              └──────┬───────┘
                                 │  (translate the blocks → chN_translations.jsonl)
                                 ▼
┌──────────┐  build    ┌──────────────────┐
│ source   │ ─────────▶│ Chinese PDF      │  redact each block, re-insert the
│ PDF      │ + blocks  │                  │  translation into the same box
│ + trans  │ + trans   └──────────────────┘
└──────────┘
```

`build` is the interesting part. For every translatable block it:

1. **Redacts** the original text region (images left intact).
2. **Re-inserts** the Chinese translation, sized to fit the original box,
   using a series of fitting passes so the font size and line spacing stay
   uniform (see *Key techniques* below).
3. **Keeps** non-translatable content (formulas, symbols, code, product
   names) exactly as-is — a translation with no CJK characters triggers the
   *keep* path, so the original is preserved, not redacted.

### Commands

```bash
# 1. Extract text blocks from a chapter PDF
python3 pipeline.py extract  <source.pdf> <blocks.json> [--start N --end M]

# 2. Translate the blocks → write chN_translations.jsonl
#    (one JSON object per line: {"id":"b0000","text":"中文译文"})

# 3. Build the Chinese PDF
python3 pipeline.py build <source.pdf> <out.pdf> \
    --blocks <blocks.json> --trans <translations.jsonl> [--report report.json]
```

Build output you must check: `translated / missing / overflow / kept-asciionly /
merged-groups`. **`missing` must be 0** (every block has a translation) and
**`overflow` must be 0** (no translation spills past its box).

---

## Setup

**Python dependency:**

```bash
pip install PyMuPDF
```

**CJK fonts:** `pipeline.py` looks for two fonts next to itself:

```
fonts/SongtiSC-Regular.otf
fonts/SongtiSC-Bold.otf
```

Drop any two CJK `.otf`/`.ttf` files there (regular + a bold weight), or edit
`FONT_REG` / `FONT_BOLD` at the top of `pipeline.py` to point at your own.
`BOLD_MIN` (default `12.0`) is the size threshold above which the bold weight
is used (sub-headings, section bars, titles).

> Do not commit fonts to the repo — most system CJK fonts (e.g. Apple's
> Songti SC) are not freely redistributable.

---

## The skill (translation contract)

`INSTRUCTIONS.md` is the reusable methodology. The load-bearing rules:

1. Keep **names / places / software** in English.
2. Convert imperial → metric; keep **SI units** unchanged (V, mA, kΩ, pF, Hz, dB).
3. Dates → `年-月-日`.
4. **Do not redraw figures/tables**; do not alter **formulas / symbols / code**.
5. Localize cross-references: `Figure 1–1`→`图1–1`, `Equation (1–2)`→`式(1–2)`,
   `Chapter 3`→`第3章`.
6. Multi-variable "where…" equations: translate line-by-line, keep symbols
   (`y = 因变量`).
7. Formal academic register, electronics-industry terminology (full glossary in
   the doc), 机械工业出版社 style where no fixed term exists.
8. Keep paragraph length ≤ ~75% of the original character count to avoid
   overflow.

---

## Key techniques (hard-won, baked into `pipeline.py`)

- **Word-aware pre-wrap + line-start/line-end prohibitions** — never break an
  English word mid-word, and never start/end a line on a prohibited punctuation
  mark. This is what kills "random line break at every number/English word".
- **Lineheight ladder instead of font shrinking** (`insert_fitting`) — on dense
  pages, PyMuPDF's *default* leading is looser than `lineheight=1.0`, so full
  9pt text fails by ~1pt and a naive fitter shrinks it to 6.7pt (reads as a
  mixed-size page). The fix tries the full size with a tightening lineheight
  ladder (1.0 → 0.85) *before* shrinking. Cut anomalous small-font spans by
  ~94% (387 → 23 across the whole book).
- **Column-aware stop margin** (`_stop_y_for`) — a block must not grow into the
  next column or over an image; the stop line is derived from the real page
  lines/images, not a fixed margin.
- **2-D fraction preservation** — when a block sits next to a fraction, re-aim
  the block's bbox to cover *only* the translatable words, so the redaction
  never erases the numerator/denominator/bar.
- **Safe cross-column merge** (`_merge_safe`) — merge same-line fragments only
  when they don't straddle a column or an image.

---

## QA suite (`qa/`)

Run these after a build, before delivery:

| Script | Catches |
|---|---|
| `qa/final_qa.py` | consolidated: small-font count, leftover placeholders, mid-word splits, page counts, image counts |
| `qa/missed_english_scan.py` | blocks whose translation has no CJK but whose source has a 3+ word English phrase (possible missed translation) |
| `qa/small_table_scan.py` | small (< 7.2pt) untranslated blocks (dense tables that got skipped) |
| `qa/img_count.py` | per-page image count, source vs output (lost figures) |
| `qa/img_missing.py` | which specific image bboxes are missing |
| `qa/img_audit.py` | CJK text drawn *over* images (placement issues) |

Independent-engine render validation (not in the repo, part of delivery):
`gs -dNODISPLAY -dBATCH -sDEVICE=nullpage <out.pdf>` for well-formedness, and
`pdftoppm` / `fitz` to render and eyeball.

---

## Delivery criteria (what "done" means)

- `missing: 0` and `overflow: 0` on every chapter build.
- Anomalous small-font (< 7.2pt) CJK spans ~ 0.
- No leftover placeholder artifacts.
- Image count source == output (ignoring 1px hairlines / 0×0 placeholders).
- `gs` validates clean; two render engines agree.
