# Code-Drawn Hand-Craft SVG Illustration Guide (No Image-Gen Fallback)

Use this guide **ONLY as a fallback** when the active AI Agent genuinely **does not have an image generation model/tool** (or when the user explicitly requests SVG/code-drawn artwork). Whenever an image generation model is available, **always use the image generation model first**—do not substitute code-drawn SVG merely for easier decomposition.

The goal is **warm, authentic children's hand-drawn / paper-cut craft art**—NEVER sterile flat corporate rectangles or raw geometric clip art.

---

## 1. Canvas & Physical Coordinate Convention

Set the SVG `viewBox` directly in **millimeters** (or `10× mm` for clean integer coordinates) matching the target homework paper!
Example for **A3 Landscape (`420 × 297 mm`)**:

```html
<svg xmlns="http://www.w3.org/2000/svg"
     width="420mm" height="297mm"
     viewBox="0 0 420 297">
```

Working directly in `mm` coordinates guarantees **zero rounding drift** when decomposing parts for 1:1 physical printing.

---

## 2. Reusable Hand-Drawn Filters & Textures (`<defs>`)

Include these lightweight SVG filters to transform crisp paths into charming hand-drawn crayon/watercolor/paper-cut artwork:

```xml
<defs>
  <!-- 1. Gentle hand-drawn crayon/pencil wobble on strokes and shapes -->
  <filter id="hand-drawn" x="-5%" y="-5%" width="110%" height="110%">
    <feTurbulence type="fractalNoise" baseFrequency="0.04" numOctaves="3" seed="7" result="noise"/>
    <feDisplacementMap in="SourceGraphic" in2="noise" scale="1.2" xChannelSelector="R" yChannelSelector="G"/>
  </filter>

  <!-- 2. Soft cut-paper elevation shadow (gives layered collage depth on master preview) -->
  <filter id="paper-shadow" x="-10%" y="-10%" width="125%" height="125%">
    <feDropShadow dx="1.2" dy="1.8" stdDeviation="1.5" flood-color="#5A4A3A" flood-opacity="0.18"/>
  </filter>

  <!-- 3. Warm watercolor wash gradient example -->
  <linearGradient id="sky-wash" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#DDF2FD"/>
    <stop offset="100%" stop-color="#FFFDF7"/>
  </linearGradient>

  <!-- 4. Subtle cream drawing-paper background texture -->
  <filter id="paper-grain" x="0%" y="0%" width="100%" height="100%">
    <feTurbulence type="fractalNoise" baseFrequency="0.65" numOctaves="2" result="grain"/>
    <feColorMatrix type="matrix"
      values="0 0 0 0 0.96
              0 0 0 0 0.94
              0 0 0 0 0.89
              0 0 0 0.06 0" result="tinted"/>
    <feBlend in="SourceGraphic" in2="tinted" mode="multiply"/>
  </filter>
</defs>
```

---

## 3. Mandatory Layered Group Structure (For Lossless Decomposition)

Structure every visual object inside an explicit `<g>` layer with semantic `data-*` attributes:

```xml
<!-- Background (reference canvas, typically NOT printed as a full solid sheet unless requested) -->
<g id="layer-bg" data-category="bg">
  <rect x="0" y="0" width="420" height="297" fill="#FFFDF7"/>
</g>

<!-- Cut-and-paste decorative element #1 -->
<g id="part-01-sun" data-part-id="1" data-label="微笑太阳" data-category="decor"
   data-bbox="22,18,64,64" filter="url(#paper-shadow)">
  <!-- Optional white sticker backing for cut-paper aesthetic -->
  <g filter="url(#hand-drawn)">
    <!-- Rich multi-path illustration: rays, cheeks, smile, highlights -->
  </g>
</g>

<!-- Framed writing box #2 (frame is printable; inner text can be toggled off cleanly!) -->
<g id="part-02-box-left" data-part-id="2" data-label="左侧内容框" data-category="frame"
   data-bbox="26,95,168,175">
  <!-- Decorative hand-drawn border + optional faint writing guide lines -->
  <g data-category="writing-lines" stroke="#D8D2C5" stroke-width="0.45" stroke-dasharray="2,1.5">
    <!-- Horizontal handwriting guide lines spaced 10-12mm apart -->
  </g>
  <g data-category="text" data-text-zone="true">
    <!-- Sample/printed text: hide this group completely when user chooses "不打印文字" -->
  </g>
</g>
```

### Why This Structure Is Powerful
1. **Text Blanking (`不打印文字`)**: Simply hide every `[data-category="text"]` group while keeping `[data-category="frame"]` and `[data-category="writing-lines"]` intact!
2. **Tracing Line Art (`浅灰细线临摹线稿版`)**: Hide `[data-category="text"]` by default (leave text areas blank), strip `filter="url(#paper-shadow)"`, change all filled shapes to `fill="#FFFFFF"` with ultra-thin light-gray stroke `stroke="#BCBCBC"` and `stroke-width="0.28"` (in `mm` units) for a clean, easy-to-trace outline sheet.
3. **Zero-Loss Print Decomposition**: Export each `<g data-part-id="...">` into its own standalone SVG (setting its `viewBox` to the element's tight bounding box + `3mm` padding, stripping `#paper-shadow` so shadows don't look muddy when cut out). Because the coordinates are already in `mm`, the exact print dimensions `(w_mm, h_mm)` and assembly coordinates `(x_mm, y_mm)` are known with **0.0 mm error**.

---

## 4. Vibrant Child-Friendly Color Palettes (High-Vitality Marker & Crayon Colors)

Use **crisp pure white paper (`#FFFFFF`)** as the base and pick bright, clean, high-vitality children's marker/crayon colors—NEVER dingy beige, muddy gray, or muted adult Morandi palettes:

- **Kindergarten Candy / Rainbow (幼儿园通用/校园/节日)**: Pure White `#FFFFFF`, Sunny Yellow `#FFD43B`, Strawberry Pink `#FF6B9D`, Sky Cyan `#38BDF8`, Apple Green `#4ADE80`, Tangerine `#FF8C42`, Cherry Red `#FF5252`, Lavender `#A78BFA`, Crisp Marker Outline `#222222`.
- **Spring / Nature / Poetry (春日/踏青/古诗配画/环保)**: Pure White `#FFFFFF`, Lotus Pink `#FF70A6`, Bright Lime `#84CC16`, Emerald Leaf `#22C55E`, Clear Pond Cyan `#38BDF8`, Koi Vermilion `#FF5722`, Golden Yellow `#FACC15`, Crisp Outline `#1F2937`.
- **Space / Sci-Fi / Ocean (太空/未来/海洋/科普)**: Pure White `#FFFFFF` (or Deep Starry Blue `#1D4ED8` for night scenes), Glowing Gold `#FFD43B`, Rocket Red `#EF4444`, Electric Cyan `#06B6D4`, Neon Mint `#34D399`, Candy Pink `#F472B6`, Rainbow Purple `#8B5CF6`, Crisp Outline `#111827`.
- **Four Seasons / Reading / Harvest (四季/读书/校园手抄报)**: Pure White `#FFFFFF`, Cherry Blossom `#FF85B3`, Maple Orange `#FB923C`, Harvest Gold `#FACC15`, Pine Green `#16A34A`, Snow Sky `#60A5FA`, Berry Red `#F43F5E`, Crisp Outline `#1F2937`.

---

## 5. Cuteness & Craft Polish Checklist (Before Showing Draft to User)

- **Pure White Paper Base**: Keep `<g id="layer-bg">` crisp `#FFFFFF` (avoid heavy beige paper-grain overlays that make prints look dull).
- **Bold Friendly Marker Outlines**: Use crisp dark charcoal/black (`#222222`) with `stroke-linecap="round"` and `stroke-linejoin="round"` (`stroke-width="1.2"` to `"1.8"` in mm units for colorful master drafts); switch to ultra-thin light gray (`#BCBCBC`, `stroke-width="0.28"` mm) with blanked text areas for the tracing line-art version.
- **Built-in Cuteness Details**:
  - Give characters, animals, suns, clouds, and trees rounded silhouettes, cute dot eyes (`<circle r="1.4" fill="#222"/>`), curved smiles, and **rosy pink cheek ovals** (`fill="#FF8FAB" opacity="0.65"`).
  - For kindergarten & lower-grade headers, style titles as **rainbow bubble letters** (alternate bright candy fills per character with a bold `#222222` stroke and `paint-order: stroke fill`), or place a soft sunny yellow marker glow behind bold hand-lettered titles.
  - Frame posters with playful **wavy/scalloped borders**, **colorful triangular bunting flags**, small confetti dots, stars, and hearts—avoid plain unstyled sharp `<rect>` boxes.
- Pair clean system CJK-friendly rounded font fallbacks in SVG `<text>`:
  `font-family="'Yuanti SC', 'PingFang SC', 'Hiragino Maru Gothic ProN', 'Microsoft YaHei', 'Noto Sans CJK SC', sans-serif"`.
- Render the SVG to PNG (via headless Chrome, Pillow/cairosvg, or Playwright) or inspect visually before showing the user to verify bright vibrancy, adorable proportions, and zero text overflow or clipped elements.
