---
name: kids-craft-homework
version: 1.0.0
display_name: 亲子手绘作业助手
display_name_en: Kids Craft Homework Assistant
description_zh: "协助幼儿园及小学生家长完成绘画、剪贴画、手抄报与亲子手工作业：自动解读老师通知，生成亮彩可爱手绘设计稿与浅灰细线临摹线稿（文字默认留空），支持按 A3/8K/4K/A4 等目标纸张 1:1 拆解分层剪贴素材、自动排布到家用打印纸并经拼合尺寸校验后导出可打印 PDF。"
description_en: "Help parents of kindergarten and elementary kids create vibrant age-appropriate hand-drawn art, optional light-gray tracing line art (blank text by default), and exact 1:1 cut-and-paste printable PDFs packed for home printers with assembly verification."
description: >-
  亲子手绘作业助手：协助幼儿园及小学生家长完成绘画、剪贴画、手抄报、主题海报与亲子手工作业。当用户提供儿童手工/美术作业主题、文字要求或老师通知截图，需要生成符合孩子年龄段的亮彩可爱手绘设计稿、浅灰细线临摹线稿（文字默认留空），或按目标纸张尺寸（如 A3、8K、4K、A4）严格 1:1 拆解分层剪贴素材、自动排布到家用打印纸（如 A4）并经拼合尺寸校验后导出 PDF 时触发（支持中英文请求）。严禁用于成人/商业平面设计（营销海报、UI、Logo、PPT）、非美术类纯学科作业（数学、作文、英语练习）、通用 AI 生图/照片修图，或普通办公文档转 PDF。
---

# 亲子手绘作业助手（Kids Craft & Art Homework Assistant）

协助幼儿园及小学阶段家长与孩子高效完成绘画、手抄报与剪贴手工作业——从自动解读老师要求、多轮打磨亮彩可爱总设计稿，到可选生成浅灰细线临摹线稿（文字默认留空），再到按 1:1 真实物理尺寸拆解排版、拼合还原校验并导出可打印 PDF。

## Workflow Overview

Follow these 6 stages in order. Never skip confirmation gates (Steps 2, 4, and 5).

```text
[1. 需求解析] → [2. 彩色总稿打磨] → [3. 交付形态选择(线稿/打印)]
                                          ↓ (需要打印)
[6. 精确尺寸PDF交付] ← [5. 拼合还原校验] ← [4. 确认文字/打印纸 + 分层拆件排版]
```

---

## Step 1: Intake & Requirement Extraction

1. Accept either text descriptions or images/screenshots of the teacher's homework notice. If the user uploads an image, read/inspect it first and extract every requirement automatically.
2. Identify these four core inputs:
   - **Theme & Must-Haves**: topic, craft type (drawing, cut-and-paste collage, 手抄报, greeting card, themed poster, etc.), required title/headings, required elements, and whether child name/class space is needed.
   - **Child Age Tier**: kindergarten (小班/中班/大班) or elementary school (低段 1–2 年级 / 中高段 3–6 年级). If unknown, ask briefly or infer from context and state your assumption.
   - **Target Paper Size & Orientation**: final artwork canvas size (e.g., A4, A3, 8K, 4K, or custom mm/cm) and orientation (横版 Landscape / 竖版 Portrait). Consult [paper-and-age-specs.md](./references/paper-and-age-specs.md) for standard dimensions (especially 8K/4K variants).
3. **Never re-ask information already provided** in Step 1 (for example, if the user already stated A3 landscape, confirm it concisely rather than asking again). Ask only for missing essentials in one short message.

---

## Step 2: Age-Appropriate Master Design & Iteration

Before generating the design, review the age-tier rules in [paper-and-age-specs.md](./references/paper-and-age-specs.md).

### Core Design Rules
- **Authentic Vibrant Kids' Art Aesthetic**: Match real kindergarten & elementary school art-class charm—**pure white paper ground (`#FFFFFF`), crisp black marker/fineliner outlines, bright high-saturation candy/rainbow colors, and super-cute rounded kawaii/chibi forms** (rosy cheeks, dot eyes, smiling personified suns/clouds/elements, wavy borders, bunting flags, rainbow bubble titles). **NEVER** generate desaturated/muted Morandi tones, dingy beige vintage paper, gloomy lighting, or stiff adult editorial/corporate posters.
- **Design for Decomposability (from Draft 1)**: Even before the user chooses to print, structure the composition into distinct visual layers—clean white background/border + well-separated standalone elements + dedicated text/title zones.
- **Avoid Oversized Single Parts When Possible**: If the target canvas is larger than A4 (e.g., A3 or 8K), prefer composing large headers or borders from 2–3 harmonious smaller pieces (each fitting within `190×277mm`) so parents need minimal taping. If a single large element is artistically essential, it will be split cleanly with overlap tabs in Step 4.

### Dual-Engine Rendering (Strict Priority: Image-Gen First)
> **MANDATORY PRIORITY**: Always check first whether the active Agent has any image generation capability (e.g., `image-generator` subagent, built-in image tool, or MCP image model). **If an image generation model is available, you MUST use Mode A (Image-Gen) by default** for both the colorful master design and the tracing line-art edition—**NEVER** bypass image generation merely because SVG is easier to decompose. Fall back to Mode B (Code-Drawn SVG) **ONLY** when no image generation model/tool is available (or when the user explicitly asks for code/SVG drawing).

- **Mode A — Image Generation Model (Primary Default Whenever Available)**:
  - **Use the age-matched Prompt Blueprint** in [paper-and-age-specs.md](./references/paper-and-age-specs.md) (Kindergarten vs. Elementary style keywords + anti-dullness negative constraints) so colors stay vivid/cheerful and characters stay genuinely cute.
  - Always prompt for a **flat 2D full-bleed digital scan/artwork directly on pure white paper**—explicitly forbid desk/table backgrounds, hands holding the paper, physical pens/markers in frame, tilted perspective, or watermarks.
  - Match the target paper's aspect ratio (e.g., `1:1.414` for A-series; pick closest ratio like `3:4` or `4:3` and align precisely to the target canvas). If the image model struggles with Chinese characters, render clean blank banners/frames and overlay crisp Chinese typography programmatically, or regenerate cleanly.
- **Mode B — Code-Drawn Hand-Craft Illustration (Fallback ONLY When No Image-Gen Exists)**:
  - Use ONLY if the current Agent genuinely has no image generation model/tool (or the user explicitly requests SVG/code art).
  - Follow [hand-drawn-svg-guide.md](./references/hand-drawn-svg-guide.md) to draw a bright, joyful, hand-drawn SVG/HTML illustration using vibrant marker/crayon palettes, crisp playful outlines, cute kawaii faces with rosy cheeks, scalloped frames, and subtle hand-drawn texture—never muted corporate graphics or plain geometric boxes.
  - Tag every element in its own named `<g id="part-XX-..." data-part-id="XX" data-category="decor|frame|text|bg">` group so later decomposition, text blanking, and line-art conversion are 100% lossless and exact.
  - Render a high-resolution preview PNG (or openable HTML preview) for the user to inspect.

### Mandatory Approval Gate
- Show the colorful master design to the user and invite feedback (colors, layout, elements, complexity for the child's age, text wording).
- Iterate until the user explicitly approves the master design. Do NOT move to print decomposition before approval.

---

## Step 3: Post-Approval Options (Line-Art & Print Decision)

Once the master design is approved, ask the user two lightweight questions together:
1. **是否需要额外生成一张「浅灰细线临摹线稿版」**（极细浅灰线条、文字区默认留空，方便孩子打印后直接描线涂色或对照临摹）？
2. **是否需要制作「可打印剪贴的分层素材 PDF」**（按目标纸张真实比例拆件排布到打印纸上）？

- If the user wants the **tracing line-art edition**, generate it cleanly following [paper-and-age-specs.md](./references/paper-and-age-specs.md): **ultra-thin, very light-gray outlines (`#B5B5B5`–`#C8C8C8`, ~`0.25–0.35 mm` / `0.5–0.8 pt`)**, pure white background and fills, zero gray shading, and **text areas left blank by default** (unless the user explicitly asks for faint trace-over text). Visually verify that the lines are genuinely thin and light gray (if an image model produces dark/thick lines, lighten and thin them before delivery).
- If the user wants **BOTH the tracing line-art edition AND printable cut-and-paste materials**, also decompose the tracing line-art into matching 1:1 cut-out parts in Step 4 and append the line-art cut-out sheets into the **same final `print_pack.pdf`** (so parents get one unified PDF containing Assembly Guide + Color Cut-Outs + Light-Gray Line-Art Cut-Outs).
- If the user does **not** need printable cut-and-paste materials, deliver the high-resolution colorful master design (plus the tracing line-art version if requested and brief step-by-step drawing tips for parents) and conclude.

---

## Step 4: Print Specs Confirmation & Layer Decomposition

When the user wants printable cut-and-paste materials, **confirm these two mandatory questions** (skip any already answered):
1. **设计图里的文字是否要打印？**
   - **打印文字**：标题/标注正常作为可剪贴元素或含字底板输出。
   - **不打印文字（留空手写）**：移除所有需要孩子手写的文字内容，保留空白标题牌/装饰边框/可选浅灰辅助书写线，并在组装指南图上明确标出文字留空区域及尺寸。
2. **家用打印纸尺寸是多大？**
   - 默认 **A4（210×297mm，安全边距每边 10mm，实际可打印区 190×277mm）**；若用户使用 A3、Letter 或其他尺寸，按实际尺寸计算。

### Decomposition & Exact-Scale Packing Rules
Read [print-and-verify-spec.md](./references/print-and-verify-spec.md) for the complete specification. Key invariants:
1. **1:1 Real-World Millimeter Scaling**: Every part's print size is computed strictly from its bounding box on the **target artwork paper** (e.g., A3 `420×297mm`), NEVER scaled down to fit the print paper.
2. **Occlusion-Aware Clean Cut-Out Extraction (NEVER Straight-Line Slice Overlapping Parts!)**:
   - **HARD RULE FOR OVERLAPPING ELEMENTS & CURVED BANNERS**: In a flattened raster master image, overlapping objects (e.g., sun behind clouds, tower behind kids holding flags) and curved banners with text inside **CANNOT** be extracted cleanly by rectangular `crop_from_master` or by slapping a white rectangle over text/neighbors—that slices off limbs/rays/flags, leaves severed neighbor pieces stuck to edges, and bites straight flat chunks into curved borders.
   - **In Image-gen mode (Primary — Reference-Guided Sticker-Sheet Extraction)**:
     1. First plan the **layer stacking order (`z_index` from back to front)**: e.g., background borders (`z=10`) → rear objects like sun/tower/buildings (`z=20`) → foreground overlays like clouds/kids/flags/title banner (`z=30`) → floating small stickers like stars/hearts (`z=40`).
     2. For **all overlapping elements and any curved banner/frame that needs text blanked**, pass the approved master design as a visual reference to the image-gen/image-edit model and generate **1–3 clean "Isolated Cut-Out Sticker Sheets"** on pure solid `#FFFFFF` white with wide empty white gaps between elements so NO two items touch—explicitly instructing the model to **complete every occluded/hidden contour cleanly** (whole sun rays, whole tower without the kid's hand, whole kids with intact flags, completely empty curved title banner with intact inner wavy border and NO text).
     3. Run `python3 <skill_dir>/scripts/craft_layout.py split-sheet --sheet <sticker_sheet.png> --out <parts_dir>` to extract every item along its **true organic contour** onto a transparent RGBA PNG (automatically removing exterior white while preserving interior white clouds/eyes/banners!).
     4. Only for parts that ALREADY sit completely isolated on pure white paper in the master with zero overlap (e.g., an isolated name/class box), you may crop loosely and run `craft_layout.py clean-part` to strip outer white and edge debris. **NEVER** group scattered small decorations (like stars across half the page) into one giant sparse rectangle—extract them as individual clean stickers.
     5. If the user also requested the tracing line-art edition, generate/extract the matching ultra-thin light-gray (`#BCBCBC`, text blanked) sticker sheet and pass `lineart_file` per part with `"include_lineart_parts": true`.
   - **In Code/SVG mode (Fallback Only)**: export each `<g data-part-id="...">` layer directly with transparent background and exact target `mm` coordinates `(x_mm, y_mm, w_mm, h_mm)` and `z_index`. If tracing line-art was requested, export the matching ultra-thin light-gray (`#BCBCBC`, `0.28 mm`, text blanked) twin SVG/PNG (`lineart_file`).
3. **Curved Contour Cut Guides & Labeling**: Transparent RGBA cut-out parts automatically receive a **smooth contour-following dashed cut line** `3 mm` outside their true organic silhouette (no blunt rectangular boxes around organic shapes!), plus a clear part tag (`#1`, `#2`, ...). Mark genuinely straight page-edge border strips with `"allow_flat_edge": true`.
4. **Oversized Elements (`> printable area`)**: If any single element still exceeds the print paper's printable area (e.g., an A3 banner > 190mm wide on A4), automatically slice it into tiles with a **10mm glue overlap tab (粘贴重叠区)** and matching alignment markers (`#3-A ↔ #3-B`).
5. **Layout Engine Selection (Graceful Environment Adaptation)**:
   - First check environment capabilities:
     `python3 <skill_dir>/scripts/craft_layout.py check-env`
   - **Tier 1 / Tier 2 (Python 3 available)**: Run `python3 <skill_dir>/scripts/craft_layout.py pack --manifest <manifest.json> --out <output_dir>`. It uses Python standard library only to compute optimal 2D packing, split oversized tiles with 10mm overlap, generate exact-mm `print_pack.html` and `verify_reconstruction.html`, and automatically export `verify_compare.png` / `print_pack.pdf` when Pillow or Chrome/Edge headless is available.
   - **Tier 3 (No Python installed)**: Follow the zero-Python exact-mm HTML `@page` workflow in [print-and-verify-spec.md](./references/print-and-verify-spec.md) directly to produce the exact same self-contained `print_pack.html` and `verify_reconstruction.html`, then convert via Chrome/Edge headless if present or guide one-click browser PDF export.

---

## Step 5: Mandatory Reconstruction & Cut-Sheet Visual Gate

**Never deliver the final PDF without completing BOTH the reconstruction check AND a page-by-page inspection of the cut-out sheets.**

1. Reconstruct the virtual target artwork canvas (e.g., A3 `420×297mm`) using **ONLY the actual transparent print-ready part files and their exact final print `mm` dimensions** layered in `z_index` order at their assembly coordinates.
2. Inspect **BOTH**:
   - `verify_compare.png` (and `layout_plan.json` → `verification.issues` & `verification.edge_warnings`), AND
   - **Every cut-out page of `print_pack.pdf` (Pages 2..N)** via `read_file` (or rendered screenshots).
3. Verify every item on this hard checklist:
   - [ ] **Zero Straight-Line Edge Truncation / Severed Details**: Inspect every cut-out shape individually—confirm ZERO chopped arms/flags/rays/stars, ZERO stray chunks of neighboring objects stuck to a part, ZERO straight white-rectangle bites into curved banners/clouds, and ZERO `verification.edge_warnings` left unexplained.
   - [ ] **Proper Z-Order Layering & Occlusion Completion**: In the transparent reconstruction (`verify_compare.png`), foreground parts sit cleanly over rear parts (e.g., clouds over sun, kids over tower) with intact contours when separated.
   - [ ] **Scale, Aspect & Completeness**: Every part matches its original proportion on the master canvas (scale error `< 2%`, zero aspect stretching, zero nearly-empty junk pieces, intact 10mm overlap tabs on oversized tiles). If tracing line-art was also requested, confirm every line-art cut-out twin matches 1:1 with clean ultra-thin light-gray lines and blanked text.
   - [ ] **Printable Safe Margin & Text Blanking Fidelity**: Every packed piece stays strictly inside safe margins (default 10mm), and when "do not print text" is chosen, zero printed text remains inside handwriting zones while keeping banner curves 100% intact.
4. If ANY edge truncation, stray neighbor pixel, white-box bite, or distortion is found, fix the offending part (re-extract via isolated sticker sheet / `clean-part`) and re-run verification before Step 6.

---

## Step 6: Exact-Scale PDF Delivery

Deliver the final print package as a **multi-page PDF** (or provide the print-ready PDF plus the self-contained HTML backup if the host environment has neither Pillow nor headless browser):

1. **Page 1 — Assembly Guide (组装对照指南)**:
   - Thumbnail of the approved master design with numbered part overlays (`#1`, `#2`, ...) showing exact placement (with cm edge-distance hints for key pieces) and the parts table listing both colorful sheet page numbers and (if included) line-art sheet page numbers.
   - Highlighted dashed boxes for any blanked handwriting zones (when text is not printed).
   - Clear parent printing tips: **「打印时请务必选择『实际大小 / 100% 缩放』，关闭『适应页面』」**.
2. **Pages 2..M — Colorful Cut-and-Paste Sheets (彩色 1:1 真实尺寸剪贴页)**:
   - Each sheet matches exact physical print paper dimensions (`210×297mm` for A4), includes a **`10cm` (100mm) calibration ruler**, page number, part numbers, light dashed cut lines, and overlap assembly labels where needed.
3. **Pages M+1..N — Tracing Line-Art Cut-and-Paste Sheets (浅灰细线线稿 1:1 剪贴页，仅当用户同时选择了线稿版时附加)**:
   - Appended seamlessly inside the **same PDF** with clear headers (`浅灰细线线稿 1:1 剪贴素材页 · 可临摹/涂色`), identical 1:1 physical dimensions and overlap tabs, blanked text areas by default, and the same `10cm` calibration ruler.
4. Summarize the delivered files clearly for the user: total sheet count (specifying color page range and line-art page range if included), which parts are on which page, whether any oversized piece needs overlap gluing, and how to print at 100% scale.
