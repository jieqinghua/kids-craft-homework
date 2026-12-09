# Exact-Scale Decomposition, Print Layout, Verification & Zero-Python Fallback

This guide specifies how to turn an approved master design into **1:1 millimeter-accurate cut-and-paste print sheets**, verify them via reconstruction before delivery, and guarantee reliable PDF output across **any user computer** (with or without Python).

---

## 1. Two-Step Confirmation Before Decomposition

Always confirm these two items with the user (skip either if already stated):
1. **Text Handling (`text_mode`)**:
   - `print`: Keep titles/labels printed on their banners/boxes.
   - `blank`: **Do NOT print text**—remove text inside handwriting areas, preserve decorative frames/banners, optionally keep faint dashed handwriting guide lines (`10–12 mm` spacing for lower grades, `8–10 mm` for upper grades), and mark every blanked text zone on the Assembly Guide.
2. **Home Print Paper (`print_paper`)**:
   - Default **A4 (`210 × 297 mm`)** with **`10 mm`** safe margin on all four sides (printable area: **`190 × 277 mm`** portrait or **`277 × 190 mm`** landscape).

---

## 2. Decomposing the Master Design into Cut-Out Parts

Every cut-out part must carry:
- `id`: sequential integer (`1, 2, 3, ...`)
- `label`: short Chinese name (e.g., `"太阳"`, `"标题横幅"`, `"左下花朵边框"`)
- `file`: path to isolated PNG (transparent or pure white background) or standalone SVG
- `x_mm`, `y_mm`, `w_mm`, `h_mm`: exact placement and physical dimensions on the **target artwork canvas** (e.g., A3 `420 × 297 mm`)
- `is_text`: boolean (`true` if this part is purely printed text to be omitted when `text_mode == "blank"`, and omitted by default on line-art sheets)
- `lineart_file` *(optional)*: path to the matching ultra-thin light-gray tracing line-art PNG/SVG for this part when the user requested **both** tracing line-art and cut-and-paste printing.

### Strategy by Rendering Mode

#### 1. Image-Gen Mode (Primary — Bitmap Master)
> **CRITICAL ANTI-TRUNCATION RULE**: **NEVER** slice overlapping elements (e.g., Sun behind Clouds, Kids in front of Tower) out of the flattened master with straight rectangular `crop_from_master`, and **NEVER** erase text inside a curved rainbow/cloud banner by pasting an opaque white rectangle over it! Both destroy organic edges and produce unusable print cut-outs.

- **Method A (Mandatory for Overlapping Elements & Curved Blanked Banners) — Reference-Guided Isolated Sticker Sheets + `split-sheet`**:
  1. Map every part's stacking order (`z_index`: lower = pasted onto the paper first, higher = pasted on top) and measure its target bounding box `(x_mm, y_mm, w_mm, h_mm)` on the approved master canvas.
  2. Feed the approved master design as visual reference to the image-gen / image-edit model and generate **1–3 clean "Isolated Cut-Out Sticker Sheets"** on a **pure solid `#FFFFFF` white background** with wide empty white gaps between parts so **NO two parts touch**:
     - Prompt blueprint: *"Using the attached artwork as strict style/color/proportion reference, draw ONLY these separated individual cut-out elements arranged neatly on a pure solid `#FFFFFF` white background with generous blank white space between every item so nothing touches or overlaps: [list items]. **Complete any parts that were hidden behind foreground objects in the reference** (e.g., complete full sun rays, complete building/tower without hands covering it, complete characters holding full intact flags). For the title banner/frame, draw its curved decorative border completely intact and **leave the interior 100% pure white with NO text inside**. Flat 2D scan, crisp black outlines, vibrant matching colors, NO drop shadows, NO boxes, NO borders, NO labels."*
     - When tracing line-art is also requested, generate the matching ultra-thin light-gray (`#BCBCBC`, text blanked) isolated sticker sheet(s) in the exact same way (and run `lighten-lineart` if the model outputs dark lines).
  3. Split each sticker sheet cleanly along every item's **true organic contour** with zero neighbor bleed:
     ```bash
     python3 <skill_dir>/scripts/craft_layout.py split-sheet \
       --sheet sticker_sheet_01.png \
       --out ./parts_color
     ```
     Inspect `parts_color/sheet_preview.png` via `read_file` to map `item_01.png`, `item_02.png`, ... to their exact part IDs. Each output PNG automatically has transparent exterior alpha (preserving interior white clouds/eyes/banners!) and tight contour trim.
  4. **Preserve Natural Aspect Ratio**: When entering each extracted PNG into `manifest.json`, match `w_mm / h_mm` to the trimmed PNG's natural aspect ratio (within `< 8%`) so nothing stretches!
- **Method B (Allowed ONLY for Completely Non-Overlapping Isolated Parts on Pure White) — `clean-part`**:
  - If an element in the master image already floats on pure white paper with clear white margin all around (zero touching neighbors), crop loosely around it and clean it into a transparent contour-trimmed PNG:
    ```bash
    python3 <skill_dir>/scripts/craft_layout.py clean-part \
      --input raw_crop.png \
      --out parts/part_08.png
    ```
  - **Scattered Small Decorations Rule**: Never wrap widely scattered stars/hearts across half the page into one giant mostly-empty rectangle. Either extract each small sticker cleanly via `split-sheet` or cluster tight groups cleanly.
  - **Flat Page-Edge Borders**: If a part is intentionally a flat straight border strip flush with the edge of the paper (e.g., bottom grass/wave strip), set `"allow_flat_edge": true` in `manifest.json` so the truncation detector knows the flat edge is intentional.

#### 2. Code/SVG Mode (Fallback Only — When No Image-Gen Model Exists)
- Export each `<g data-part-id="...">` as its own SVG or transparent 300 DPI PNG using its exact `mm` bounding box and `z_index`.
- Remove outer drop shadows (`#paper-shadow`) from printable cut-outs so printed shapes cut cleanly.
- When `text_mode == "blank"`, hide `[data-category="text"]` groups inside frames/banners and omit purely text parts (`is_text: true`).

---

## 3. Packing, Trim Buffers & Oversized Tile Splitting

1. **Curved Contour Cut Line & Trim Buffer**: For every non-tiled transparent RGBA PNG part (produced by `split-sheet` or `clean-part`), `craft_layout.py` automatically generates a **smooth contour-following light-gray dashed cut outline** `3 mm` outside the true organic silhouette (hugging curved rays, clouds, characters, and banners instead of blunt straight boxes!), plus a clear label (`#1 太阳 6.5×6.5cm`) just outside the part. Tiled oversized parts and opaque/SVG parts use a `3 mm` white buffer with a neat light-gray dashed outline (`#9CA3AF`).
2. **2D Bin Packing**: Pack parts onto the minimum number of print pages using exact `mm` dimensions. Parts may be rotated `90°` on the print sheet to save paper (never change their physical `w_mm × h_mm` aspect ratio!).
3. **Oversized Parts (`> printable area`)**:
   - First try fitting the part rotated `90°` on the print sheet.
   - If a single part STILL exceeds the printable area (for example, a `340 × 70 mm` A3 top title banner on A4 printable width `190 mm` / height `277 mm`), automatically split it into tiles along the overflowing axis(es):
     - Add a **`10 mm` glue overlap tab (粘贴重叠区)** along every internal seam.
     - Draw a dashed seam line, subtle cross-hatch or light tint inside the `10 mm` overlap zone, and matching alignment labels (e.g., `#2-A ↔ #2-B 粘贴重叠区 10mm`).
     - In reconstruction verification, overlap-join the tiles by `10 mm` to prove the glued piece matches the original full part size!

---

## 4. Using the Bundled Layout & Verification Script (`scripts/craft_layout.py`)

### Step A: Check Host Environment First
```bash
python3 <skill_dir>/scripts/craft_layout.py check-env
```
The script returns JSON describing:
- `python_ok`: always `true` if the command runs
- `pillow_ok`: whether Pillow (`PIL`) is installed for raster cropping, PNG verification diff, and native 300 DPI PDF export
- `browser_bin`: auto-detected Chrome / Chromium / Edge binary for crisp zero-Pillow HTML-to-PDF conversion
- `recommended_mode`: `"chrome-pdf"`, `"pillow-pdf"`, or `"html-print"`

### Step B: Prepare `manifest.json`
```json
{
  "title": "春日踏青手抄报",
  "age_tier": "小学低段 (1-2年级)",
  "target_canvas": {
    "name": "A3 横版",
    "width_mm": 420,
    "height_mm": 297
  },
  "print_paper": {
    "name": "A4 竖版",
    "width_mm": 210,
    "height_mm": 297,
    "margin_mm": 10
  },
  "text_mode": "blank",
  "include_lineart_parts": true,
  "master_image": "master_design.png",
  "lineart_image": "tracing_lineart.png",
  "parts": [
    {
      "id": 1,
      "label": "标题横幅",
      "file": "parts/part_01_banner.svg",
      "lineart_file": "parts/part_01_banner_lineart.svg",
      "x_mm": 45,
      "y_mm": 18,
      "w_mm": 330,
      "h_mm": 52,
      "is_text": false,
      "z_index": 10
    },
    {
      "id": 2,
      "label": "主标题手写文字区",
      "x_mm": 90,
      "y_mm": 26,
      "w_mm": 240,
      "h_mm": 36,
      "is_text": true,
      "blank_hint": "请孩子手写标题：春日踏青"
    }
  ]
}
```
*(Optional fields: set `"crop_from_master": true` with Pillow to crop color parts from `master_image` AND matching line-art parts from `lineart_image` automatically using identical `x_mm, y_mm, w_mm, h_mm` ratios. When `"include_lineart_parts": true`—or whenever `lineart_image` / any `lineart_file` is provided—the script decomposes the line-art parts at identical 1:1 scale, leaves `is_text: true` parts blank by default unless `"lineart_include_text": true` is explicitly set, verifies them in `verify_reconstruction.html`, and appends the line-art cut-out sheets directly inside `print_pack.pdf` right after the colorful sheets.)*

### Step C: Run Packing, Verification & Export
```bash
python3 <skill_dir>/scripts/craft_layout.py pack \
  --manifest manifest.json \
  --out ./output_pack
```
Outputs inside `./output_pack/`:
- `layout_plan.json` — exact page placements, tile splits, and automated scale/bounds audit report
- `verify_reconstruction.html` — Side-by-Side visual comparison (Approved Master vs. Reconstructed Print Parts at exact `mm` scale + overlay toggle + metrics table)
- `verify_compare.png` — auto-rendered comparison PNG (generated via Chrome headless or Pillow whenever available) so the Agent can inspect visually with `read_file`
- `print_pack.html` — self-contained exact-mm print sheets (Page 1 Assembly Guide + Pages 2..N cut-out sheets + `10 cm` calibration ruler)
- `print_pack.pdf` — final exact-scale multi-page PDF (auto-generated via Chrome/Edge headless or Pillow 300 DPI)

---

## 5. Mandatory Reconstruction & Cut-Sheet Verification Criteria

Before delivering `print_pack.pdf`, inspect `layout_plan.json` (`verification.issues` and `verification.edge_warnings`), visually check `verify_compare.png`, **AND visually inspect every cut-out page of `print_pack.pdf` (Pages 2..N)**:

1. **Zero Edge Truncation or Severed Details**: Confirm `verification.edge_warnings` has zero unexplained flat-cut warnings, and visually confirm on Pages 2..N that NO part has chopped limbs/flags/rays/stars, NO stray chunk of a neighboring element is attached, and NO curved banner has straight white-rectangle bites.
2. **Proper Z-Order Stacking**: Transparent parts layer cleanly from back (`z_index` low) to front (`z_index` high) in `verify_compare.png`, matching the approved master design.
3. **Zero Out-of-Bounds, Empty Junk, or Aspect Distortion**: `verification.passed == true`, `all_within_print_margins == true`, `max_scale_error_pct < 2.0`, zero nearly-empty parts (`< 2.5%` content), and zero aspect-ratio mismatches (`> 12%`).
4. **Oversized Seams Intact**: Any tiled part displays its `10 mm` overlap tab clearly, and overlapping tiles reassemble to the exact full `w_mm × h_mm`.
5. **Text Blanking Verified**: When `text_mode == "blank"`, verify zero printed text leaks into handwriting areas and curved banner inner borders remain completely intact.

---

## 6. Zero-Python / Cross-Platform Fallback (When Target Machine Has No Python)

Because this skill may be shared with parents or run on computers without Python installed, **the Agent must NEVER fail just because `python3` is missing**.

If `python3` is unavailable:
1. Perform the exact same millimeter calculations directly:
   - Printable area: `usable_w = print_w_mm - 20`, `usable_h = print_h_mm - 20` (for A4 portrait: `190 × 277 mm`).
   - Shelf-pack parts row by row in `mm`, leaving `6 mm` gap between parts (`3 mm` trim buffer each). Rotate a part `90°` if it fits better.
   - If any part's `w_mm + 6 > usable_w` and `h_mm + 6 > usable_w` (even rotated), slice it into tiles of width `usable_w - 10` (with `10 mm` overlap tab) using CSS `overflow: hidden` + negative `left/top` offsets inside clipped containers!
2. Write a **single self-contained `print_pack.html`** embedding all SVGs or Base64 PNGs with exact physical CSS units:
   ```css
   @page { size: 210mm 297mm; margin: 0; }
   @media print {
     body { margin: 0; background: #fff; }
     .no-print { display: none !important; }
     .sheet { box-shadow: none; margin: 0; page-break-after: always; break-after: page; }
   }
   .sheet {
     width: 210mm;
     height: 297mm;
     position: relative;
     box-sizing: border-box;
     overflow: hidden;
     background: #ffffff;
   }
   ```
   Include:
   - A prominent `.no-print` toolbar at the top with a **"打印 / 保存为 PDF"** button (`window.print()`) and exact print settings tip (`选择「无边距」+「缩放：100% / 实际大小」+ 勾选「背景图形」`).
   - **Page 1**: Assembly Guide (master design scaled proportionally + numbered `#1, #2` overlays + blank text zones + page numbers for color sheets and optional line-art sheets).
   - **Pages 2..M**: Colorful cut-out sheets with exact `mm` positioned parts, dashed cut lines, part labels, overlap tabs, and a `width: 100mm` **10cm 校准标尺** in the footer margin.
   - **Pages M+1..N (if user also requested tracing line-art)**: Decomposed light-gray thin line-art cut-out sheets appended in the exact same HTML/PDF with identical `mm` dimensions, overlap tabs, blanked text areas, and `10cm` calibration ruler.
3. Write a companion **`verify_reconstruction.html`** placing every print piece at its exact `(x_mm, y_mm, w_mm, h_mm)` onto a scaled target canvas right next to the master design, verify visually before delivering, and if Chrome/Edge is available on the OS, run:
   - macOS: `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --disable-gpu --no-pdf-header-footer --print-to-pdf=print_pack.pdf print_pack.html`
   - Windows: `msedge.exe --headless --disable-gpu --no-pdf-header-footer --print-to-pdf=print_pack.pdf print_pack.html`
   - Otherwise deliver `print_pack.html` with the 1-click **"另存为 PDF"** guidance so any parent can produce an exact 1:1 PDF in 5 seconds on any computer.
