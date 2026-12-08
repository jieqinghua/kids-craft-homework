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
- **Image-Gen Mode (Primary — Bitmap Master)**:
  - **Option A — Clean Segmentation/Extraction**: When elements sit on a light uniform background with clear gaps, compute each element's normalized bounding box `(nx, ny, nw, nh)` relative to the master image, map directly to target paper millimeters (`x_mm = nx * target_w_mm`, etc.), crop with `3–4 mm` buffer, remove background to pure white/transparent, and verify clean edges.
  - **Option B — Isolated Consistent Stickers Scaled to Master BBoxes**: When elements overlap tightly in the master bitmap, measure each part's exact bounding box on the master design in `mm`, generate/render each part cleanly on a pure white background matching the master's art style, trim tightly, and scale strictly to `(w_mm, h_mm)` from the master bounding box.
  - **Text Blanking on Bitmaps**: If text sits inside a banner/frame, cleanly erase/fill the interior of the banner/frame with pure white (and optional faint light-gray handwriting lines) before packing, OR omit the text part and mark the blank writing box on the Assembly Guide.
- **Code/SVG Mode (Fallback Only — When No Image-Gen Model Exists)**:
  - Export each `<g data-part-id="...">` as its own SVG or 300 DPI PNG using its exact `mm` bounding box.
  - Remove outer drop shadows (`#paper-shadow`) from printable cut-outs so printed shapes cut cleanly.
  - When `text_mode == "blank"`, hide `[data-category="text"]` groups inside frames/banners and omit purely text parts (`is_text: true`).

---

## 3. Packing, Trim Buffers & Oversized Tile Splitting

1. **Trim Margin & Cut Line**: Add `3 mm` white buffer around each part and draw a thin light-gray dashed outline (`#999999`, `0.35 mm` stroke) around the trim boundary, plus a small label (`#1 太阳 65×65mm`) just outside the cut line.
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

## 5. Mandatory Reconstruction Verification Criteria

Before delivering `print_pack.pdf`, inspect `layout_plan.json` (`verification` section) AND visually check `verify_compare.png` (or a screenshot of `verify_reconstruction.html`):

1. **Zero Out-of-Bounds Errors**: `verification.all_within_print_margins == true`.
2. **Exact Scale Fidelity**: `verification.max_scale_error_pct < 2.0` (target `0.0%`). Every reconstructed part sits at the exact position and aspect ratio seen on the approved master design.
3. **Oversized Seams Intact**: Any tiled part displays its `10 mm` overlap tab clearly, and overlapping tiles reassemble to the exact full `w_mm × h_mm`.
4. **Text Blanking Verified**: When `text_mode == "blank"`, verify zero printed text leaks into handwriting areas and the Assembly Guide highlights each blank text zone cleanly.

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
