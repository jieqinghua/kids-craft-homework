#!/usr/bin/env python3
"""
Exact-scale millimeter packing, oversized tile splitting (with 10mm overlap tabs),
reconstruction verification, and print-ready HTML/PDF export for kids-craft-homework.

Design goals:
- Zero mandatory third-party dependencies (Python 3 stdlib works everywhere).
- Auto-detects Chrome/Chromium/Edge headless for crisp vector+image PDF & PNG export.
- Optional Pillow support for raster master-image cropping and fallback 300 DPI PDF/PNG.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import math
import mimetypes
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter  # type: ignore

    PIL_AVAILABLE = True
except Exception:
    PIL_AVAILABLE = False

MM_PER_INCH = 25.4
DEFAULT_MARGIN_MM = 10.0
HEADER_H_MM = 8.0
FOOTER_H_MM = 14.0
TRIM_MM = 3.0
LABEL_H_MM = 5.5
GAP_MM = 3.0
OVERLAP_MM = 10.0


def find_browser_binary() -> Optional[str]:
    """Locate a local Chrome, Chromium, or Edge binary for headless PDF/screenshot."""
    candidates: List[str] = []
    system = platform.system()
    if system == "Darwin":
        candidates.extend(
            [
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                "/Applications/Chromium.app/Contents/MacOS/Chromium",
                "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            ]
        )
    elif system == "Windows":
        for root in (
            os.environ.get("PROGRAMFILES", ""),
            os.environ.get("PROGRAMFILES(X86)", ""),
            os.environ.get("LOCALAPPDATA", ""),
        ):
            if not root:
                continue
            candidates.extend(
                [
                    os.path.join(root, "Google", "Chrome", "Application", "chrome.exe"),
                    os.path.join(root, "Microsoft", "Edge", "Application", "msedge.exe"),
                ]
            )
    for name in (
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
        "microsoft-edge",
        "msedge",
        "chrome",
    ):
        found = shutil.which(name)
        if found:
            candidates.append(found)

    for path in candidates:
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def cmd_check_env() -> Dict[str, Any]:
    browser = find_browser_binary()
    if browser:
        mode = "chrome-pdf"
    elif PIL_AVAILABLE:
        mode = "pillow-pdf"
    else:
        mode = "html-print"
    return {
        "python_ok": True,
        "python_version": platform.python_version(),
        "os": platform.system(),
        "pillow_ok": PIL_AVAILABLE,
        "browser_bin": browser,
        "recommended_mode": mode,
    }


def file_to_data_uri(path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(path))
    if path.suffix.lower() == ".svg":
        mime = "image/svg+xml"
    if not mime:
        mime = "application/octet-stream"
    raw = path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


# ---------------------------------------------------------------------------
# Contour-aware background removal, sticker-sheet splitting, curved die-cut
# outlines, and straight-edge truncation auditing (Pillow-only, zero OpenCV)
# ---------------------------------------------------------------------------


def _remove_outer_white_bg(
    im: Any,
    white_thresh: int = 236,
    sat_thresh: int = 28,
) -> Any:
    """
    Remove ONLY the exterior white/near-white background reachable from the image
    border using C-accelerated flood-fill, preserving all interior white fills
    (clouds, eyes, white banner interiors enclosed by outlines).
    """
    rgba = im.convert("RGBA")
    w, h = rgba.size
    pad = 2
    padded = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (255, 255, 255, 255))
    padded.paste(rgba, (pad, pad), rgba)

    r, g, b, a = padded.split()
    min_c = ImageChops.darker(ImageChops.darker(r, g), b)
    max_c = ImageChops.lighter(ImageChops.lighter(r, g), b)
    sat = ImageChops.subtract(max_c, min_c)

    is_bright = min_c.point(lambda v: 255 if v >= white_thresh else 0)
    is_low_sat = sat.point(lambda v: 255 if v <= sat_thresh else 0)
    is_white_bg = ImageChops.darker(is_bright, is_low_sat)
    is_trans = a.point(lambda v: 255 if v < 30 else 0)
    bg_cand = ImageChops.lighter(is_white_bg, is_trans)

    # Native-C flood-fill from outer border (0, 0) marks ONLY exterior background as 128
    ImageDraw.floodfill(bg_cand, (0, 0), 128, thresh=0)

    fg_alpha = bg_cand.point(lambda v: 0 if v == 128 else 255)
    # Keep original alpha softness inside foreground
    final_alpha = ImageChops.darker(fg_alpha, a)
    padded.putalpha(final_alpha)
    return padded.crop((pad, pad, pad + w, pad + h))


def _find_alpha_components(
    alpha_im: Any,
    work_max_dim: int = 420,
    merge_gap_px: int = 0,
) -> Tuple[int, int, List[Dict[str, Any]], bytearray]:
    """
    Find 4-connected foreground components on a downscaled working mask.
    Returns (ww, wh, components_list, label_grid_bytes_or_int_list_proxy).
    """
    ow, oh = alpha_im.size
    scale = min(1.0, work_max_dim / float(max(ow, oh, 1)))
    ww = max(1, int(round(ow * scale)))
    wh = max(1, int(round(oh * scale)))

    small = alpha_im.resize((ww, wh), Image.Resampling.BILINEAR)
    # Optional dilation bridges tiny detached accents (e.g., floating sparkles/eyes)
    dil_px = int(round(merge_gap_px * scale))
    if dil_px > 0:
        steps = max(1, (dil_px + 1) // 2)
        for _ in range(steps):
            small = small.filter(ImageFilter.MaxFilter(3))

    raw = small.tobytes()
    visited = bytearray(ww * wh)
    labels = [0] * (ww * wh)
    comps: List[Dict[str, Any]] = []
    cid = 0

    for idx in range(ww * wh):
        if raw[idx] <= 20 or visited[idx]:
            continue
        cid += 1
        q = deque([idx])
        visited[idx] = 1
        labels[idx] = cid
        min_x = ww
        min_y = wh
        max_x = 0
        max_y = 0
        area = 0
        touches_border = False
        while q:
            cur = q.popleft()
            y, x = divmod(cur, ww)
            area += 1
            if x < min_x:
                min_x = x
            if x > max_x:
                max_x = x
            if y < min_y:
                min_y = y
            if y > max_y:
                max_y = y
            if x == 0 or y == 0 or x == ww - 1 or y == wh - 1:
                touches_border = True
            # 4-neighbors
            if x > 0:
                ni = cur - 1
                if not visited[ni] and raw[ni] > 20:
                    visited[ni] = 1
                    labels[ni] = cid
                    q.append(ni)
            if x + 1 < ww:
                ni = cur + 1
                if not visited[ni] and raw[ni] > 20:
                    visited[ni] = 1
                    labels[ni] = cid
                    q.append(ni)
            if y > 0:
                ni = cur - ww
                if not visited[ni] and raw[ni] > 20:
                    visited[ni] = 1
                    labels[ni] = cid
                    q.append(ni)
            if y + 1 < wh:
                ni = cur + ww
                if not visited[ni] and raw[ni] > 20:
                    visited[ni] = 1
                    labels[ni] = cid
                    q.append(ni)

        comps.append(
            {
                "cid": cid,
                "area": area,
                "work_bbox": (min_x, min_y, max_x + 1, max_y + 1),
                "orig_bbox": (
                    max(0, int(math.floor(min_x / scale)) - 2),
                    max(0, int(math.floor(min_y / scale)) - 2),
                    min(ow, int(math.ceil((max_x + 1) / scale)) + 2),
                    min(oh, int(math.ceil((max_y + 1) / scale)) + 2),
                ),
                "touches_border": touches_border,
            }
        )

    return ww, wh, comps, labels  # type: ignore[return-value]


def clean_part_image(
    im: Any,
    white_thresh: int = 236,
    sat_thresh: int = 28,
    drop_border_debris: bool = True,
) -> Any:
    """
    Isolate a single cut-out part on transparent alpha:
    1) Edge-seeded flood-fill removes exterior white background (keeping interior whites).
    2) Removes tiny disconnected stray specks and disconnected neighbor corners on borders.
    3) Tightly trims to the true foreground silhouette (+2px pad).
    """
    rgba = _remove_outer_white_bg(im, white_thresh=white_thresh, sat_thresh=sat_thresh)
    alpha = rgba.getchannel("A")
    ow, oh = rgba.size
    ww, wh, comps, labels = _find_alpha_components(alpha, work_max_dim=420, merge_gap_px=2)
    if not comps:
        return rgba

    main_area = max(c["area"] for c in comps)
    keep_ids = set()
    for c in comps:
        ratio = c["area"] / float(max(main_area, 1))
        if ratio < 0.008:
            continue
        if drop_border_debris and c["touches_border"] and ratio < 0.12:
            continue
        keep_ids.add(c["cid"])
    if not keep_ids:
        keep_ids.add(max(comps, key=lambda c: c["area"])["cid"])

    if len(keep_ids) < len(comps):
        keep_bytes = bytes(255 if lbl in keep_ids else 0 for lbl in labels)
        keep_small = Image.frombytes("L", (ww, wh), keep_bytes)
        keep_small = keep_small.filter(ImageFilter.MaxFilter(3))
        keep_full = keep_small.resize((ow, oh), Image.Resampling.BILINEAR)
        keep_full = keep_full.point(lambda v: 255 if v >= 80 else 0)
        new_alpha = ImageChops.darker(alpha, keep_full)
        rgba.putalpha(new_alpha)

    bbox = rgba.getchannel("A").getbbox()
    if not bbox:
        return rgba
    x0, y0, x1, y1 = bbox
    pad = 2
    cropped = rgba.crop((max(0, x0 - pad), max(0, y0 - pad), min(ow, x1 + pad), min(oh, y1 + pad)))
    return cropped


def cmd_clean_part(
    input_path: Path,
    out_path: Path,
    white_thresh: int = 236,
    sat_thresh: int = 28,
) -> Dict[str, Any]:
    if not PIL_AVAILABLE:
        raise RuntimeError("Pillow (PIL) is required for 'clean-part'.")
    im = Image.open(input_path)
    cleaned = clean_part_image(im, white_thresh=white_thresh, sat_thresh=sat_thresh)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cleaned.save(str(out_path))
    return {
        "input": str(input_path),
        "output": str(out_path),
        "size_px": list(cleaned.size),
        "aspect_ratio": round(cleaned.size[0] / max(cleaned.size[1], 1), 4),
        "ok": True,
    }


def cmd_split_sheet(
    sheet_path: Path,
    out_dir: Path,
    white_thresh: int = 236,
    sat_thresh: int = 28,
    min_area_pct: float = 0.25,
    merge_gap_px: int = 6,
) -> Dict[str, Any]:
    """
    Split a white-background isolated sticker sheet into individual transparent RGBA
    PNG parts along their true organic contours (zero straight-line neighbor overlap).
    """
    if not PIL_AVAILABLE:
        raise RuntimeError("Pillow (PIL) is required for 'split-sheet'.")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_im = Image.open(sheet_path)
    rgba = _remove_outer_white_bg(raw_im, white_thresh=white_thresh, sat_thresh=sat_thresh)
    alpha = rgba.getchannel("A")
    ow, oh = rgba.size
    ww, wh, comps, labels = _find_alpha_components(alpha, work_max_dim=480, merge_gap_px=merge_gap_px)
    min_work_area = max(12, int(round(ww * wh * (min_area_pct / 100.0))))
    valid = [c for c in comps if c["area"] >= min_work_area]
    # Reading order: top-to-bottom bands, then left-to-right
    band_h = max(1, wh // 6)
    valid.sort(key=lambda c: (c["work_bbox"][1] // band_h, c["work_bbox"][0]))

    preview = raw_im.convert("RGB")
    pdraw = ImageDraw.Draw(preview)

    items: List[Dict[str, Any]] = []
    for idx, comp in enumerate(valid, start=1):
        cid = comp["cid"]
        mask_bytes = bytes(255 if lbl == cid else 0 for lbl in labels)
        mask_small = Image.frombytes("L", (ww, wh), mask_bytes).filter(ImageFilter.MaxFilter(3))
        mask_full = mask_small.resize((ow, oh), Image.Resampling.BILINEAR).point(
            lambda v: 255 if v >= 80 else 0
        )
        part_alpha = ImageChops.darker(alpha, mask_full)
        x0, y0, x1, y1 = comp["orig_bbox"]
        sub = rgba.crop((x0, y0, x1, y1))
        sub.putalpha(part_alpha.crop((x0, y0, x1, y1)))
        tight = sub.getchannel("A").getbbox()
        if not tight:
            continue
        tx0, ty0, tx1, ty1 = tight
        pad = 2
        final = sub.crop(
            (max(0, tx0 - pad), max(0, ty0 - pad), min(sub.size[0], tx1 + pad), min(sub.size[1], ty1 + pad))
        )
        out_file = out_dir / f"item_{idx:02d}.png"
        final.save(str(out_file))

        # Draw preview box
        bx0, by0, bx1, by1 = x0 + tx0, y0 + ty0, x0 + tx1, y0 + ty1
        pdraw.rectangle([bx0, by0, bx1, by1], outline=(37, 99, 235), width=3)
        pdraw.rectangle([bx0, by0, bx0 + 46, by0 + 24], fill=(37, 99, 235))
        pdraw.text((bx0 + 6, by0 + 5), f"#{idx}", fill=(255, 255, 255))

        items.append(
            {
                "index": idx,
                "file": str(out_file),
                "size_px": list(final.size),
                "aspect_ratio": round(final.size[0] / max(final.size[1], 1), 4),
                "sheet_bbox_px": [bx0, by0, bx1, by1],
            }
        )

    preview_path = out_dir / "sheet_preview.png"
    preview.save(str(preview_path))
    return {
        "sheet": str(sheet_path),
        "preview": str(preview_path),
        "count": len(items),
        "items": items,
    }


def _make_contour_diecut_png(
    src_path: Path,
    part_w_mm: float,
    part_h_mm: float,
    trim_mm: float,
    out_path: Path,
) -> Optional[Path]:
    """
    For a transparent RGBA PNG part, bake a smooth curved sticker-style dashed
    cut outline hugging the true outer silhouette at `trim_mm` distance.
    Returns out_path if successful, or None if the image has no real transparency.
    """
    if not PIL_AVAILABLE or src_path.suffix.lower() not in {".png", ".webp"}:
        return None
    try:
        im = Image.open(src_path).convert("RGBA")
    except Exception:
        return None
    alpha = im.getchannel("A")
    lo_a, hi_a = alpha.getextrema()
    if lo_a >= 20 or hi_a <= 20:
        # Fully opaque rectangle or fully transparent — keep standard dashed box
        return None

    # Work at ~160 DPI (~6.3 px/mm) capped cleanly for crispness + speed
    target_px_per_mm = 6.3
    art_w_px = max(24, int(round(part_w_mm * target_px_per_mm)))
    art_h_px = max(24, int(round(part_h_mm * target_px_per_mm)))
    # Preserve source crispness if higher-res up to 1400px
    src_w, src_h = im.size
    if max(src_w, src_h) > max(art_w_px, art_h_px) and max(src_w, src_h) <= 1400:
        scale_up = min(1400.0 / max(src_w, src_h), max(src_w / max(art_w_px, 1), src_h / max(art_h_px, 1)))
        art_w_px = max(24, int(round(art_w_px * scale_up)))
        art_h_px = max(24, int(round(art_h_px * scale_up)))
        target_px_per_mm = art_w_px / max(part_w_mm, 0.1)

    trim_px = max(4, int(round(trim_mm * target_px_per_mm)))
    art_resized = im.resize((art_w_px, art_h_px), Image.Resampling.LANCZOS)

    total_w = art_w_px + 2 * trim_px
    total_h = art_h_px + 2 * trim_px
    canvas_a = Image.new("L", (total_w, total_h), 0)
    canvas_a.paste(art_resized.getchannel("A"), (trim_px, trim_px))
    binary_a = canvas_a.point(lambda v: 255 if v >= 32 else 0)

    # Smooth circular-ish dilation to trim_px using MaxFilter(5) steps
    halo = binary_a
    dilate_radius = max(2, trim_px - 2)
    steps = max(1, int(round(dilate_radius / 2.0)))
    for _ in range(steps):
        halo = halo.filter(ImageFilter.MaxFilter(5))
    # Smooth jagged corners gently
    halo = halo.filter(ImageFilter.GaussianBlur(radius=1.2)).point(lambda v: 255 if v >= 120 else 0)

    outer = halo.filter(ImageFilter.MaxFilter(5))
    ring = ImageChops.subtract(outer, halo)

    # Create diagonal dashed pattern mask (native-C tile)
    dash_px = max(6, int(round(2.4 * target_px_per_mm)))
    period = dash_px * 2
    tile = Image.new("L", (period, period), 0)
    tdraw = ImageDraw.Draw(tile)
    for y in range(period):
        for x in range(period):
            if ((x + y) % period) < dash_px:
                tdraw.point((x, y), fill=255)
    dash_mask = Image.new("L", (total_w, total_h), 0)
    for ty in range(0, total_h, period):
        for tx in range(0, total_w, period):
            dash_mask.paste(tile, (tx, ty))

    dashed_ring = ImageChops.darker(ring, dash_mask)

    out_im = Image.new("RGBA", (total_w, total_h), (255, 255, 255, 255))
    cut_layer = Image.new("RGBA", (total_w, total_h), (140, 148, 160, 255))
    out_im.paste(cut_layer, (0, 0), dashed_ring)
    out_im.paste(art_resized, (trim_px, trim_px), art_resized)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_im.save(str(out_path))
    return out_path


def audit_part_image(
    part: Dict[str, Any],
    file_path: Optional[Path],
) -> Tuple[List[str], List[str]]:
    """
    Inspect a raster cut-out part for common slicing failures:
    - Nearly empty junk part (< 2.5% non-white/non-transparent content)
    - Severe aspect-ratio distortion (> 12% mismatch vs manifest mm dimensions)
    - Straight-edge truncation (opaque colored/dark content pressed flush along a long edge)
    Returns (hard_errors, edge_warnings).
    """
    errors: List[str] = []
    warnings: List[str] = []
    if not PIL_AVAILABLE or not file_path or not file_path.is_file():
        return errors, warnings
    if file_path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        return errors, warnings

    pid = int(part["id"])
    label = str(part.get("label", ""))
    exp_w = float(part["w_mm"])
    exp_h = float(part["h_mm"])
    allow_flat = bool(part.get("allow_flat_edge", False))

    try:
        im = Image.open(file_path).convert("RGBA")
    except Exception:
        return errors, warnings

    iw, ih = im.size
    # 1. Aspect ratio check
    if iw > 0 and ih > 0 and exp_w > 0 and exp_h > 0:
        img_ar = iw / float(ih)
        man_ar = exp_w / float(exp_h)
        ar_diff = abs(img_ar - man_ar) / max(man_ar, 1e-4) * 100.0
        if ar_diff > 12.0:
            errors.append(
                f"Part #{pid} ({label}) aspect mismatch: image {iw}x{ih} (AR {img_ar:.2f}) vs "
                f"manifest {exp_w:.1f}x{exp_h:.1f}mm (AR {man_ar:.2f}, diff {ar_diff:.1f}%)."
            )

    # Downscale to ~240px for fast content & flush-edge inspection
    scale = min(1.0, 240.0 / float(max(iw, ih, 1)))
    sw = max(8, int(round(iw * scale)))
    sh = max(8, int(round(ih * scale)))
    small = im.resize((sw, sh), Image.Resampling.BILINEAR)
    px = small.tobytes()

    # Build foreground mask: opaque AND non-white
    fg = bytearray(sw * sh)
    fg_count = 0
    for i in range(sw * sh):
        o = i * 4
        r, g, b, a = px[o], px[o + 1], px[o + 2], px[o + 3]
        if a > 40 and (r < 242 or g < 242 or b < 242):
            fg[i] = 1
            fg_count += 1

    content_ratio = fg_count / float(sw * sh)
    if content_ratio < 0.025:
        errors.append(
            f"Part #{pid} ({label}) is nearly empty (only {content_ratio * 100:.1f}% non-white content) — "
            f"likely a mis-cropped or empty junk piece."
        )

    # 2. Straight-edge truncation check (unless explicitly allowed, e.g. page borders)
    if not allow_flat:
        def max_run(vals: List[int]) -> int:
            best = cur = 0
            for v in vals:
                if v:
                    cur += 1
                    if cur > best:
                        best = cur
                else:
                    cur = 0
            return best

        top_strip = [1 if (fg[x] or fg[sw + x]) else 0 for x in range(sw)]
        bot_strip = [1 if (fg[(sh - 1) * sw + x] or fg[(sh - 2) * sw + x]) else 0 for x in range(sw)]
        left_strip = [1 if (fg[y * sw] or fg[y * sw + 1]) else 0 for y in range(sh)]
        right_strip = [1 if (fg[y * sw + sw - 1] or fg[y * sw + sw - 2]) else 0 for y in range(sh)]

        edge_checks = [
            ("top", max_run(top_strip) / float(sw)),
            ("bottom", max_run(bot_strip) / float(sw)),
            ("left", max_run(left_strip) / float(sh)),
            ("right", max_run(right_strip) / float(sh)),
        ]
        clipped = [f"{name} ({pct * 100:.0f}%)" for name, pct in edge_checks if pct >= 0.24]
        if clipped:
            warnings.append(
                f"Part #{pid} ({label}) has flush straight-edge contact on {', '.join(clipped)} — "
                f"inspect for accidental straight-line crop truncation (use reference-guided split-sheet for overlapping elements, or set allow_flat_edge: true if genuinely flat)."
            )

    return errors, warnings


@dataclass
class TileSpec:
    part_id: int
    tile_code: str
    label: str
    file_path: Optional[Path]
    part_w_mm: float
    part_h_mm: float
    part_x_mm: float
    part_y_mm: float
    # Sub-region of the original part covered by this tile (in part's own mm coords)
    src_x_mm: float
    src_y_mm: float
    tile_w_mm: float
    tile_h_mm: float
    is_tiled: bool
    overlap_left_mm: float = 0.0
    overlap_right_mm: float = 0.0
    overlap_top_mm: float = 0.0
    overlap_bottom_mm: float = 0.0
    seam_notes: List[str] = field(default_factory=list)
    z_index: int = 1


@dataclass
class Placement:
    tile: TileSpec
    page_index: int  # 0-based index among cut-out sheets (printed as Page 2..N)
    box_x_mm: float  # outer packed box top-left X on print sheet
    box_y_mm: float  # outer packed box top-left Y on print sheet
    box_w_mm: float  # includes 2*trim
    box_h_mm: float  # includes label + 2*trim
    rotated: bool    # 90 degrees clockwise rotation of the tile artwork


@dataclass
class FreeRect:
    x: float
    y: float
    w: float
    h: float


def compute_axis_slices(total_mm: float, max_tile_mm: float, overlap_mm: float) -> List[Tuple[float, float]]:
    """
    Partition [0, total_mm] into overlapping intervals of length <= max_tile_mm,
    with adjacent intervals overlapping by exactly overlap_mm.
    """
    if total_mm <= max_tile_mm + 1e-6:
        return [(0.0, total_mm)]
    if max_tile_mm <= overlap_mm + 5.0:
        raise ValueError(
            f"Printable dimension ({max_tile_mm:.1f}mm) is too small for {overlap_mm:.1f}mm overlap."
        )
    step = max_tile_mm - overlap_mm
    count = math.ceil((total_mm - overlap_mm) / step)
    # Balance tile sizes evenly so no tiny sliver remains on the last tile
    balanced_tile = (total_mm + (count - 1) * overlap_mm) / count
    slices: List[Tuple[float, float]] = []
    for i in range(count):
        start = i * (balanced_tile - overlap_mm)
        end = total_mm if i == count - 1 else start + balanced_tile
        slices.append((round(start, 3), round(end, 3)))
    return slices


def build_tiles_for_part(
    part: Dict[str, Any],
    file_path: Optional[Path],
    usable_w: float,
    usable_h: float,
) -> List[TileSpec]:
    pid = int(part["id"])
    label = str(part.get("label", f"部件{pid}"))
    pw = float(part["w_mm"])
    ph = float(part["h_mm"])
    px = float(part["x_mm"])
    py = float(part["y_mm"])
    z_index = int(part.get("z_index", pid))

    max_content_w = usable_w - 2 * TRIM_MM
    max_content_h = usable_h - 2 * TRIM_MM - LABEL_H_MM

    # Fits without tiling either unrotated or rotated 90 degrees
    fits_normal = (pw <= max_content_w + 1e-6) and (ph <= max_content_h + 1e-6)
    fits_rot = (ph <= max_content_w + 1e-6) and (pw <= max_content_h + 1e-6)
    if fits_normal or fits_rot:
        return [
            TileSpec(
                part_id=pid,
                tile_code=f"#{pid}",
                label=label,
                file_path=file_path,
                part_w_mm=pw,
                part_h_mm=ph,
                part_x_mm=px,
                part_y_mm=py,
                src_x_mm=0.0,
                src_y_mm=0.0,
                tile_w_mm=pw,
                tile_h_mm=ph,
                is_tiled=False,
                z_index=z_index,
            )
        ]

    # Oversized: test tiling limits assuming either normal or rotated page fit
    # Note: tiles themselves may be rotated by the packer, so use the larger limit along
    # the longer dimension when deciding optimal grid cuts.
    opt_a_x = compute_axis_slices(pw, max_content_w, OVERLAP_MM)
    opt_a_y = compute_axis_slices(ph, max_content_h, OVERLAP_MM)
    opt_b_x = compute_axis_slices(pw, max_content_h, OVERLAP_MM)
    opt_b_y = compute_axis_slices(ph, max_content_w, OVERLAP_MM)

    if len(opt_b_x) * len(opt_b_y) < len(opt_a_x) * len(opt_a_y):
        xs, ys = opt_b_x, opt_b_y
    else:
        xs, ys = opt_a_x, opt_a_y

    tiles: List[TileSpec] = []
    idx = 0
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    total_cols = len(xs)
    total_rows = len(ys)

    def code_at(r: int, c: int) -> str:
        n = r * total_cols + c
        suffix = letters[n] if n < len(letters) else str(n + 1)
        return f"#{pid}-{suffix}"

    for r, (y0, y1) in enumerate(ys):
        for c, (x0, x1) in enumerate(xs):
            code = code_at(r, c)
            ov_l = OVERLAP_MM if c > 0 else 0.0
            ov_r = OVERLAP_MM if c < total_cols - 1 else 0.0
            ov_t = OVERLAP_MM if r > 0 else 0.0
            ov_b = OVERLAP_MM if r < total_rows - 1 else 0.0
            notes: List[str] = []
            if ov_r > 0:
                notes.append(f"右重叠10mm接{code_at(r, c + 1)}")
            if ov_l > 0:
                notes.append(f"左重叠10mm接{code_at(r, c - 1)}")
            if ov_b > 0:
                notes.append(f"下重叠10mm接{code_at(r + 1, c)}")
            if ov_t > 0:
                notes.append(f"上重叠10mm接{code_at(r - 1, c)}")
            tiles.append(
                TileSpec(
                    part_id=pid,
                    tile_code=code,
                    label=label,
                    file_path=file_path,
                    part_w_mm=pw,
                    part_h_mm=ph,
                    part_x_mm=px,
                    part_y_mm=py,
                    src_x_mm=x0,
                    src_y_mm=y0,
                    tile_w_mm=round(x1 - x0, 3),
                    tile_h_mm=round(y1 - y0, 3),
                    is_tiled=True,
                    overlap_left_mm=ov_l,
                    overlap_right_mm=ov_r,
                    overlap_top_mm=ov_t,
                    overlap_bottom_mm=ov_b,
                    seam_notes=notes,
                    z_index=z_index,
                )
            )
            idx += 1
    return tiles


def pack_tiles_guillotine(
    tiles: List[TileSpec],
    origin_x: float,
    origin_y: float,
    usable_w: float,
    usable_h: float,
) -> List[Placement]:
    """Pack tiles into minimum print pages using Guillotine Best-Short-Side-Fit."""
    # Sort largest first for tighter packing
    ordered = sorted(
        tiles,
        key=lambda t: (max(t.tile_w_mm, t.tile_h_mm), t.tile_w_mm * t.tile_h_mm),
        reverse=True,
    )

    pages_free: List[List[FreeRect]] = []
    placements: List[Placement] = []

    def try_place_on_page(page_idx: int, tile: TileSpec) -> Optional[Placement]:
        free_list = pages_free[page_idx]
        best_choice = None  # (score_short, score_long, free_idx, bw, bh, rotated)
        # Candidate 0: normal
        w0 = tile.tile_w_mm + 2 * TRIM_MM
        h0 = tile.tile_h_mm + 2 * TRIM_MM + LABEL_H_MM
        # Candidate 1: rotated 90 deg
        w1 = tile.tile_h_mm + 2 * TRIM_MM
        h1 = tile.tile_w_mm + 2 * TRIM_MM + LABEL_H_MM

        candidates = [(w0, h0, False)]
        if abs(tile.tile_w_mm - tile.tile_h_mm) > 0.5:
            candidates.append((w1, h1, True))

        for fi, fr in enumerate(free_list):
            for bw, bh, rot in candidates:
                if bw <= fr.w + 1e-6 and bh <= fr.h + 1e-6:
                    rem_w = fr.w - bw
                    rem_h = fr.h - bh
                    short_side = min(rem_w, rem_h)
                    long_side = max(rem_w, rem_h)
                    score = (short_side, long_side)
                    if best_choice is None or score < best_choice[0]:
                        best_choice = (score, fi, bw, bh, rot)

        if best_choice is None:
            return None

        _, fi, bw, bh, rot = best_choice
        fr = free_list.pop(fi)
        pl = Placement(
            tile=tile,
            page_index=page_idx,
            box_x_mm=round(fr.x, 3),
            box_y_mm=round(fr.y, 3),
            box_w_mm=round(bw, 3),
            box_h_mm=round(bh, 3),
            rotated=rot,
        )

        # Guillotine split remaining space with GAP_MM padding
        rem_right = fr.w - bw - GAP_MM
        rem_bottom = fr.h - bh - GAP_MM
        if rem_right > 0.5 and rem_bottom > 0.5:
            # Split along the axis that leaves the larger single rectangle
            if rem_right * fr.h >= fr.w * rem_bottom:
                free_list.append(FreeRect(fr.x + bw + GAP_MM, fr.y, rem_right, fr.h))
                free_list.append(FreeRect(fr.x, fr.y + bh + GAP_MM, bw, rem_bottom))
            else:
                free_list.append(FreeRect(fr.x + bw + GAP_MM, fr.y, rem_right, bh))
                free_list.append(FreeRect(fr.x, fr.y + bh + GAP_MM, fr.w, rem_bottom))
        elif rem_right > 0.5:
            free_list.append(FreeRect(fr.x + bw + GAP_MM, fr.y, rem_right, fr.h))
        elif rem_bottom > 0.5:
            free_list.append(FreeRect(fr.x, fr.y + bh + GAP_MM, fr.w, rem_bottom))

        return pl

    for tile in ordered:
        placed: Optional[Placement] = None
        for pi in range(len(pages_free)):
            placed = try_place_on_page(pi, tile)
            if placed is not None:
                break
        if placed is None:
            pages_free.append([FreeRect(origin_x, origin_y, usable_w, usable_h)])
            placed = try_place_on_page(len(pages_free) - 1, tile)
        if placed is None:
            raise RuntimeError(
                f"Failed to place tile {tile.tile_code} ({tile.tile_w_mm}x{tile.tile_h_mm}mm) "
                f"inside usable area ({usable_w}x{usable_h}mm)."
            )
        placements.append(placed)

    return placements


def verify_layout(
    placements: List[Placement],
    printable_parts: List[Dict[str, Any]],
    blank_zones: List[Dict[str, Any]],
    origin_x: float,
    origin_y: float,
    usable_w: float,
    usable_h: float,
) -> Dict[str, Any]:
    """Audit bounds, non-overlap on every sheet, and exact 1:1 reconstruction scale."""
    issues: List[str] = []
    all_within_margins = True
    no_sheet_overlaps = True

    # 1. Check print margins & pairwise collisions per page
    by_page: Dict[int, List[Placement]] = {}
    for pl in placements:
        by_page.setdefault(pl.page_index, []).append(pl)
        if (
            pl.box_x_mm < origin_x - 0.1
            or pl.box_y_mm < origin_y - 0.1
            or pl.box_x_mm + pl.box_w_mm > origin_x + usable_w + 0.1
            or pl.box_y_mm + pl.box_h_mm > origin_y + usable_h + 0.1
        ):
            all_within_margins = False
            issues.append(
                f"{pl.tile.tile_code} on sheet {pl.page_index + 1} exceeds print safe margins."
            )

    for pi, pls in by_page.items():
        for i in range(len(pls)):
            a = pls[i]
            for j in range(i + 1, len(pls)):
                b = pls[j]
                overlap_x = min(a.box_x_mm + a.box_w_mm, b.box_x_mm + b.box_w_mm) - max(
                    a.box_x_mm, b.box_x_mm
                )
                overlap_y = min(a.box_y_mm + a.box_h_mm, b.box_y_mm + b.box_h_mm) - max(
                    a.box_y_mm, b.box_y_mm
                )
                if overlap_x > 0.2 and overlap_y > 0.2:
                    no_sheet_overlaps = False
                    issues.append(
                        f"Sheet {pi + 1}: {a.tile.tile_code} overlaps {b.tile.tile_code}."
                    )

    # 2. Check reconstruction dimensions for every printable part
    by_part: Dict[int, List[Placement]] = {}
    for pl in placements:
        by_part.setdefault(pl.tile.part_id, []).append(pl)

    part_reports: List[Dict[str, Any]] = []
    edge_warnings: List[str] = []
    max_err_pct = 0.0
    for p in printable_parts:
        pid = int(p["id"])
        expected_w = float(p["w_mm"])
        expected_h = float(p["h_mm"])
        pls = by_part.get(pid, [])
        if not pls:
            issues.append(f"Part #{pid} ({p.get('label', '')}) is missing from print sheets!")
            part_reports.append(
                {
                    "id": pid,
                    "label": p.get("label", ""),
                    "expected_mm": [expected_w, expected_h],
                    "reconstructed_mm": [0.0, 0.0],
                    "scale_error_pct": 100.0,
                    "tile_count": 0,
                    "sheets": [],
                    "status": "FAIL",
                }
            )
            max_err_pct = 100.0
            continue

        min_x = min(pl.tile.src_x_mm for pl in pls)
        min_y = min(pl.tile.src_y_mm for pl in pls)
        max_x = max(pl.tile.src_x_mm + pl.tile.tile_w_mm for pl in pls)
        max_y = max(pl.tile.src_y_mm + pl.tile.tile_h_mm for pl in pls)
        rec_w = round(max_x - min_x, 3)
        rec_h = round(max_y - min_y, 3)

        err_w = abs(rec_w - expected_w) / max(expected_w, 0.001) * 100.0
        err_h = abs(rec_h - expected_h) / max(expected_h, 0.001) * 100.0
        err = round(max(err_w, err_h), 4)
        max_err_pct = max(max_err_pct, err)

        img_errs, img_warns = audit_part_image(p, pls[0].tile.file_path)
        issues.extend(img_errs)
        edge_warnings.extend(img_warns)

        status = "PASS" if (err < 2.0 and not img_errs) else "FAIL"
        if err >= 2.0:
            issues.append(
                f"Part #{pid} scale mismatch: expected {expected_w}x{expected_h}mm, "
                f"reconstructed {rec_w}x{rec_h}mm ({err:.2f}%)."
            )

        part_reports.append(
            {
                "id": pid,
                "label": p.get("label", ""),
                "expected_mm": [round(expected_w, 2), round(expected_h, 2)],
                "reconstructed_mm": [round(rec_w, 2), round(rec_h, 2)],
                "scale_error_pct": err,
                "tile_count": len(pls),
                "sheets": sorted({pl.page_index + 2 for pl in pls}),  # PDF page numbers (Page 1 = guide)
                "edge_warnings": img_warns,
                "status": status,
            }
        )

    passed = (
        all_within_margins
        and no_sheet_overlaps
        and max_err_pct < 2.0
        and len(issues) == 0
    )
    return {
        "passed": passed,
        "all_within_print_margins": all_within_margins,
        "no_sheet_overlaps": no_sheet_overlaps,
        "max_scale_error_pct": round(max_err_pct, 4),
        "blank_text_zones_count": len(blank_zones),
        "issues": issues,
        "edge_warnings": edge_warnings,
        "parts": part_reports,
    }


def render_calibration_ruler_svg() -> str:
    """Exact 100mm (10cm) vector ruler so parents can verify 100% print scale."""
    ticks: List[str] = []
    for mm in range(0, 101):
        if mm % 10 == 0:
            h = 5.0
            cm = mm // 10
            ticks.append(
                f'<line x1="{mm}" y1="0" x2="{mm}" y2="{h}" stroke="#333" stroke-width="0.35"/>'
            )
            ticks.append(
                f'<text x="{mm}" y="8.2" font-size="2.5" text-anchor="middle" fill="#333">{cm}</text>'
            )
        elif mm % 5 == 0:
            ticks.append(
                f'<line x1="{mm}" y1="0" x2="{mm}" y2="3.5" stroke="#555" stroke-width="0.25"/>'
            )
        else:
            ticks.append(
                f'<line x1="{mm}" y1="0" x2="{mm}" y2="2.0" stroke="#888" stroke-width="0.18"/>'
            )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="112mm" height="10mm" '
        'viewBox="-3 0 112 10" style="display:block;">'
        '<rect x="0" y="0" width="100" height="5" fill="none" stroke="#333" stroke-width="0.25"/>'
        + "".join(ticks)
        + '<text x="102.5" y="4.5" font-size="2.5" fill="#333">cm</text>'
        + "</svg>"
    )


def render_tile_visual_html(tile: TileSpec, data_uris: Dict[Path, str], rotated: bool) -> str:
    """Render exact-mm clipped artwork for a tile, with 10mm overlap shading if tiled."""
    uri = data_uris.get(tile.file_path) if tile.file_path else None
    tw = tile.tile_w_mm
    th = tile.tile_h_mm

    if uri:
        inner_img = (
            f'<img src="{uri}" style="position:absolute;'
            f'left:{-tile.src_x_mm:.3f}mm;top:{-tile.src_y_mm:.3f}mm;'
            f'width:{tile.part_w_mm:.3f}mm;height:{tile.part_h_mm:.3f}mm;'
            f'max-width:none;max-height:none;display:block;pointer-events:none;"/>'
        )
    else:
        inner_img = (
            f'<div style="width:{tw:.3f}mm;height:{th:.3f}mm;background:#f5f0e6;'
            f'display:flex;align-items:center;justify-content:center;font-size:3.2mm;color:#666;">'
            f'{html.escape(tile.tile_code)} {html.escape(tile.label)}</div>'
        )

    # Overlap seam visual guides (10mm tabs)
    seams: List[str] = []
    seam_bg = (
        "repeating-linear-gradient(45deg, rgba(255,152,0,0.12), "
        "rgba(255,152,0,0.12) 1.5mm, rgba(255,255,255,0.0) 1.5mm, rgba(255,255,255,0.0) 3mm)"
    )
    if tile.overlap_right_mm > 0:
        seams.append(
            f'<div style="position:absolute;top:0;right:0;width:{tile.overlap_right_mm:.2f}mm;height:100%;'
            f'background:{seam_bg};border-left:0.35mm dashed #E67E22;box-sizing:border-box;">'
            f'<span style="position:absolute;top:50%;left:50%;transform:translate(-50%,-50%) rotate(-90deg);'
            f'white-space:nowrap;font-size:2.2mm;color:#B95A00;font-weight:600;">粘贴重叠区 10mm</span></div>'
        )
    if tile.overlap_left_mm > 0:
        seams.append(
            f'<div style="position:absolute;top:0;left:0;width:{tile.overlap_left_mm:.2f}mm;height:100%;'
            f'background:{seam_bg};border-right:0.35mm dashed #E67E22;box-sizing:border-box;">'
            f'<span style="position:absolute;top:50%;left:50%;transform:translate(-50%,-50%) rotate(-90deg);'
            f'white-space:nowrap;font-size:2.2mm;color:#B95A00;font-weight:600;">粘贴重叠区 10mm</span></div>'
        )
    if tile.overlap_bottom_mm > 0:
        seams.append(
            f'<div style="position:absolute;left:0;bottom:0;width:100%;height:{tile.overlap_bottom_mm:.2f}mm;'
            f'background:{seam_bg};border-top:0.35mm dashed #E67E22;box-sizing:border-box;'
            f'display:flex;align-items:center;justify-content:center;">'
            f'<span style="font-size:2.2mm;color:#B95A00;font-weight:600;">粘贴重叠区 10mm</span></div>'
        )
    if tile.overlap_top_mm > 0:
        seams.append(
            f'<div style="position:absolute;left:0;top:0;width:100%;height:{tile.overlap_top_mm:.2f}mm;'
            f'background:{seam_bg};border-bottom:0.35mm dashed #E67E22;box-sizing:border-box;'
            f'display:flex;align-items:center;justify-content:center;">'
            f'<span style="font-size:2.2mm;color:#B95A00;font-weight:600;">粘贴重叠区 10mm</span></div>'
        )

    tile_inner = (
        f'<div style="position:relative;width:{tw:.3f}mm;height:{th:.3f}mm;overflow:hidden;">'
        f'{inner_img}{"".join(seams)}</div>'
    )

    if not rotated:
        return tile_inner

    # Rotate 90 degrees clockwise inside a wrapper of size (th x tw)
    return (
        f'<div style="position:relative;width:{th:.3f}mm;height:{tw:.3f}mm;overflow:hidden;">'
        f'<div style="position:absolute;top:0;left:{th:.3f}mm;transform-origin:0 0;transform:rotate(90deg);">'
        f'{tile_inner}</div></div>'
    )


def render_cut_sheets_html(
    placements: List[Placement],
    num_pages: int,
    page_num_start: int,
    total_pages: int,
    title: str,
    section_subtitle: str,
    margin_mm: float,
    ruler_svg: str,
    data_uris: Dict[Path, str],
    diecut_uris: Optional[Dict[Path, str]] = None,
) -> List[str]:
    diecut_uris = diecut_uris or {}
    by_page: Dict[int, List[Placement]] = {}
    for pl in placements:
        by_page.setdefault(pl.page_index, []).append(pl)

    cut_pages_html: List[str] = []
    for pi in range(num_pages):
        pls = by_page.get(pi, [])
        codes_summary = "、".join(pl.tile.tile_code for pl in pls)
        items_html: List[str] = []
        for pl in pls:
            t = pl.tile
            art_w = t.tile_h_mm if pl.rotated else t.tile_w_mm
            art_h = t.tile_w_mm if pl.rotated else t.tile_h_mm
            rot_tag = " [已旋转90°省纸]" if pl.rotated else ""
            seam_str = f" · {' / '.join(t.seam_notes)}" if t.seam_notes else ""
            label_text = (
                f"{t.tile_code} {t.label} ({t.tile_w_mm/10:.1f}×{t.tile_h_mm/10:.1f}cm)"
                f"{rot_tag}{seam_str}"
            )
            dc_uri = (
                diecut_uris.get(t.file_path)
                if (not t.is_tiled and t.file_path and t.file_path in diecut_uris)
                else None
            )
            if dc_uri:
                # Curved contour-following die-cut PNG already includes TRIM_MM halo & dashed outline
                full_w = t.tile_w_mm + 2 * TRIM_MM
                full_h = t.tile_h_mm + 2 * TRIM_MM
                img_tag = (
                    f'<img src="{dc_uri}" style="width:{full_w:.3f}mm;height:{full_h:.3f}mm;'
                    f'max-width:none;display:block;pointer-events:none;"/>'
                )
                if pl.rotated:
                    body_html = (
                        f'<div style="position:relative;width:{full_h:.3f}mm;height:{full_w:.3f}mm;overflow:hidden;">'
                        f'<div style="position:absolute;top:0;left:{full_h:.3f}mm;transform-origin:0 0;transform:rotate(90deg);">'
                        f'{img_tag}</div></div>'
                    )
                else:
                    body_html = img_tag
                box_inner = (
                    f'  <div style="width:{art_w + 2*TRIM_MM:.3f}mm;height:{art_h + 2*TRIM_MM:.3f}mm;'
                    f'box-sizing:border-box;background:#FFFFFF;">{body_html}</div>'
                )
            else:
                art_html = render_tile_visual_html(t, data_uris, pl.rotated)
                box_inner = (
                    f'  <div style="width:{art_w + 2*TRIM_MM:.3f}mm;height:{art_h + 2*TRIM_MM:.3f}mm;'
                    f'border:0.35mm dashed #9CA3AF;padding:{TRIM_MM:.2f}mm;box-sizing:border-box;background:#FFFFFF;">'
                    f'    {art_html}'
                    f'  </div>'
                )
            items_html.append(
                f'<div style="position:absolute;left:{pl.box_x_mm:.3f}mm;top:{pl.box_y_mm:.3f}mm;'
                f'width:{pl.box_w_mm:.3f}mm;height:{pl.box_h_mm:.3f}mm;box-sizing:border-box;">'
                f'  <div style="height:{LABEL_H_MM:.2f}mm;line-height:{LABEL_H_MM:.2f}mm;font-size:2.4mm;'
                f'color:#4B5563;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">'
                f'{html.escape(label_text)}</div>'
                f'{box_inner}'
                f'</div>'
            )

        cut_pages_html.append(
            f"""
            <section class="sheet">
              <div style="position:absolute;left:{margin_mm:.1f}mm;top:{margin_mm:.1f}mm;right:{margin_mm:.1f}mm;height:{HEADER_H_MM:.1f}mm;
                          display:flex;justify-content:space-between;align-items:center;border-bottom:0.3mm solid #E5E7EB;font-size:2.7mm;color:#4B5563;">
                <span><b>{title}</b> · {html.escape(section_subtitle)} ｜ 包含：{html.escape(codes_summary)}</span>
                <span>第 {page_num_start + pi} / {total_pages} 页</span>
              </div>
              {"".join(items_html)}
              <div style="position:absolute;left:{margin_mm:.1f}mm;right:{margin_mm:.1f}mm;bottom:{margin_mm:.1f}mm;height:{FOOTER_H_MM:.1f}mm;
                          border-top:0.3mm solid #E5E7EB;display:flex;justify-content:space-between;align-items:center;padding-top:1.5mm;box-sizing:border-box;">
                <div>{ruler_svg}</div>
                <div style="font-size:2.3mm;color:#6B7280;text-align:right;line-height:1.4;">
                  <b>10cm 校准标尺</b>：打印后请用尺子核对长度<br/>
                  务必选择「100% 实际大小」打印
                </div>
              </div>
            </section>
            """
        )
    return cut_pages_html


def generate_print_pack_html(
    manifest: Dict[str, Any],
    placements: List[Placement],
    printable_parts: List[Dict[str, Any]],
    blank_zones: List[Dict[str, Any]],
    data_uris: Dict[Path, str],
    master_uri: Optional[str],
    out_html: Path,
    lineart_placements: Optional[List[Placement]] = None,
    diecut_uris: Optional[Dict[Path, str]] = None,
) -> None:
    lineart_placements = lineart_placements or []
    title = html.escape(str(manifest.get("title", "亲子手绘作业剪贴打印包")))
    age_tier = html.escape(str(manifest.get("age_tier", "")))
    tc = manifest["target_canvas"]
    pp = manifest["print_paper"]
    tw_mm = float(tc["width_mm"])
    th_mm = float(tc["height_mm"])
    pw_mm = float(pp["width_mm"])
    ph_mm = float(pp["height_mm"])
    margin_mm = float(pp.get("margin_mm", DEFAULT_MARGIN_MM))
    text_mode = str(manifest.get("text_mode", "print"))

    num_color_pages = (max((p.page_index for p in placements), default=-1) + 1)
    num_lineart_pages = (max((p.page_index for p in lineart_placements), default=-1) + 1)
    total_pages = 1 + num_color_pages + num_lineart_pages
    has_lineart = num_lineart_pages > 0

    # --- Page 1: Assembly Guide ---
    guide_max_w = pw_mm - 2 * margin_mm
    guide_max_h = ph_mm - 2 * margin_mm - 95.0
    guide_scale = min(guide_max_w / tw_mm, guide_max_h / th_mm)
    preview_w = tw_mm * guide_scale
    preview_h = th_mm * guide_scale

    part_sheet_map: Dict[int, List[int]] = {}
    for pl in placements:
        part_sheet_map.setdefault(pl.tile.part_id, []).append(pl.page_index + 2)

    lineart_sheet_map: Dict[int, List[int]] = {}
    for pl in lineart_placements:
        lineart_sheet_map.setdefault(pl.tile.part_id, []).append(pl.page_index + 2 + num_color_pages)

    guide_overlays: List[str] = []
    for p in printable_parts:
        pid = int(p["id"])
        x = float(p["x_mm"]) * guide_scale
        y = float(p["y_mm"]) * guide_scale
        w = float(p["w_mm"]) * guide_scale
        h = float(p["h_mm"]) * guide_scale
        guide_overlays.append(
            f'<div style="position:absolute;left:{x:.2f}mm;top:{y:.2f}mm;width:{w:.2f}mm;height:{h:.2f}mm;'
            f'border:0.35mm dashed rgba(37,99,235,0.75);box-sizing:border-box;">'
            f'<span style="position:absolute;top:0.6mm;left:0.6mm;background:#2563EB;color:#fff;'
            f'font-size:2.4mm;font-weight:700;padding:0.3mm 1.1mm;border-radius:1mm;">#{pid}</span></div>'
        )
    for bz in blank_zones:
        x = float(bz["x_mm"]) * guide_scale
        y = float(bz["y_mm"]) * guide_scale
        w = float(bz["w_mm"]) * guide_scale
        h = float(bz["h_mm"]) * guide_scale
        hint = html.escape(str(bz.get("blank_hint", bz.get("label", "手写留空区"))))
        guide_overlays.append(
            f'<div style="position:absolute;left:{x:.2f}mm;top:{y:.2f}mm;width:{w:.2f}mm;height:{h:.2f}mm;'
            f'border:0.4mm dashed #D97706;background:rgba(254,243,199,0.55);box-sizing:border-box;'
            f'display:flex;align-items:center;justify-content:center;text-align:center;padding:1mm;">'
            f'<span style="font-size:2.2mm;color:#92400E;font-weight:600;">留空手写：{hint}</span></div>'
        )

    master_bg = (
        f'<img src="{master_uri}" style="width:100%;height:100%;object-fit:fill;opacity:0.88;display:block;"/>'
        if master_uri
        else '<div style="width:100%;height:100%;background:#FFFFFF;"></div>'
    )

    table_rows: List[str] = []
    for p in printable_parts:
        pid = int(p["id"])
        color_sheets = ", ".join(f"第{s}页" for s in sorted(set(part_sheet_map.get(pid, []))))
        if has_lineart:
            la_list = sorted(set(lineart_sheet_map.get(pid, [])))
            la_sheets = ", ".join(f"第{s}页" for s in la_list) if la_list else "留空"
            page_cell = f"彩: {color_sheets} ｜ 线稿: {la_sheets}"
        else:
            page_cell = color_sheets
        table_rows.append(
            f'<tr><td><b>#{pid}</b></td><td>{html.escape(str(p.get("label", "")))}</td>'
            f'<td>{float(p["w_mm"])/10:.1f} × {float(p["h_mm"])/10:.1f} cm</td>'
            f'<td>距左 {float(p["x_mm"])/10:.1f}cm / 距顶 {float(p["y_mm"])/10:.1f}cm</td>'
            f'<td>{page_cell}</td></tr>'
        )

    text_mode_label = "文字区留空（供孩子手写）" if text_mode == "blank" else "含打印文字"
    lineart_note = (
        f" ｜ 附带浅灰线稿拆件（第 {2 + num_color_pages}–{total_pages} 页）" if has_lineart else ""
    )
    page1_html = f"""
    <section class="sheet">
      <div style="padding:{margin_mm:.1f}mm;box-sizing:border-box;height:100%;display:flex;flex-direction:column;">
        <div style="display:flex;justify-content:space-between;align-items:baseline;border-bottom:0.4mm solid #E5E7EB;padding-bottom:2.5mm;margin-bottom:3mm;">
          <div>
            <h1 style="margin:0;font-size:5.2mm;color:#1F2937;">{title} · 剪贴组装指南</h1>
            <div style="font-size:2.8mm;color:#6B7280;margin-top:1mm;">
              适用阶段：{age_tier or '亲子手绘作业'} ｜ 目标纸张：{html.escape(str(tc.get('name', '')))}（{tw_mm:.0f}×{th_mm:.0f}mm）｜ 打印纸：{html.escape(str(pp.get('name', '')))} ｜ 文字模式：{text_mode_label}{lineart_note}
            </div>
          </div>
          <div style="font-size:2.8mm;color:#6B7280;white-space:nowrap;flex-shrink:0;margin-left:4mm;">第 1 / {total_pages} 页</div>
        </div>

        <div style="background:#FEF3C7;border:0.35mm solid #F59E0B;border-radius:1.8mm;padding:2.2mm 3mm;font-size:2.7mm;color:#92400E;margin-bottom:3.5mm;">
          <b>重要打印提示：</b>打印时请务必选择 <b>「实际大小 / 100% 缩放」</b> 并关闭「适应页面/缩放至纸张」。打印后可用尺子核对每页底部的 <b>10cm 校准标尺</b>，确保剪贴比例 1:1 准确！
        </div>

        <div style="display:flex;justify-content:center;align-items:center;margin-bottom:3.5mm;">
          <div style="position:relative;width:{preview_w:.2f}mm;height:{preview_h:.2f}mm;border:0.45mm solid #374151;background:#FFFFFF;overflow:hidden;">
            {master_bg}
            {"".join(guide_overlays)}
          </div>
        </div>

        <div style="font-size:2.7mm;font-weight:700;color:#374151;margin-bottom:1.5mm;">部件定位与所在打印页清单：</div>
        <table class="parts-table">
          <thead><tr><th>编号</th><th>部件名称</th><th>实际剪贴尺寸</th><th>在底纸上的粘贴位置</th><th>所在页</th></tr></thead>
          <tbody>{"".join(table_rows)}</tbody>
        </table>
      </div>
    </section>
    """

    # --- Pages 2..M: Colorful Cut-out sheets (+ Pages M+1..N: Optional Line-Art Cut-out sheets) ---
    ruler_svg = render_calibration_ruler_svg()
    color_subtitle = (
        "彩色 1:1 剪贴素材页（沿灰色虚线留白剪下）"
        if has_lineart
        else "1:1 剪贴素材页（沿灰色虚线留白剪下）"
    )
    cut_pages_html = render_cut_sheets_html(
        placements=placements,
        num_pages=num_color_pages,
        page_num_start=2,
        total_pages=total_pages,
        title=title,
        section_subtitle=color_subtitle,
        margin_mm=margin_mm,
        ruler_svg=ruler_svg,
        data_uris=data_uris,
        diecut_uris=diecut_uris,
    )
    if has_lineart:
        cut_pages_html.extend(
            render_cut_sheets_html(
                placements=lineart_placements,
                num_pages=num_lineart_pages,
                page_num_start=2 + num_color_pages,
                total_pages=total_pages,
                title=title,
                section_subtitle="浅灰细线线稿 1:1 剪贴素材页（可临摹/涂色，沿灰色虚线剪下）",
                margin_mm=margin_mm,
                ruler_svg=ruler_svg,
                data_uris=data_uris,
                diecut_uris=diecut_uris,
            )
        )

    toolbar_summary = (
        f"共 {total_pages} 页（第1页组装指南 + {num_color_pages}页彩色剪贴 + {num_lineart_pages}页浅灰线稿剪贴）"
        if has_lineart
        else f"共 {total_pages} 页（第1页组装指南 + {num_color_pages}页剪贴素材）"
    )
    doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<title>{title} - 剪贴打印材料</title>
<style>
  @page {{ size: {pw_mm:.2f}mm {ph_mm:.2f}mm; margin: 0; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 0;
    background: #E5E7EB;
    font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  .toolbar {{
    position: sticky;
    top: 0;
    z-index: 100;
    background: #111827;
    color: #F9FAFB;
    padding: 10px 18px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 13px;
  }}
  .toolbar button {{
    background: #2563EB;
    color: #fff;
    border: none;
    border-radius: 6px;
    padding: 7px 14px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }}
  .sheet {{
    width: {pw_mm:.2f}mm;
    height: {ph_mm:.2f}mm;
    background: #FFFFFF;
    position: relative;
    overflow: hidden;
    margin: 12px auto;
    box-shadow: 0 4px 18px rgba(0,0,0,0.16);
    page-break-after: always;
    break-after: page;
  }}
  .sheet:last-of-type {{
    page-break-after: auto;
    break-after: auto;
  }}
  .parts-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 2.55mm;
  }}
  .parts-table th, .parts-table td {{
    border: 0.25mm solid #D1D5DB;
    padding: 1.1mm 1.6mm;
    text-align: left;
  }}
  .parts-table th {{
    background: #F3F4F6;
    color: #374151;
  }}
  @media print {{
    body {{ background: #FFFFFF; }}
    .no-print {{ display: none !important; }}
    .sheet {{ margin: 0; box-shadow: none; }}
  }}
</style>
</head>
<body>
  <div class="toolbar no-print">
    <span>{toolbar_summary} ｜ 打印设置：无边距 + 缩放 100% 实际大小 + 勾选背景图形</span>
    <button onclick="window.print()">打印 / 另存为 PDF</button>
  </div>
  {page1_html}
  {"".join(cut_pages_html)}
</body>
</html>
"""
    out_html.write_text(doc, encoding="utf-8")


def _build_recon_items_html(
    placements: List[Placement],
    px_per_mm: float,
    data_uris: Dict[Path, str],
) -> List[str]:
    sorted_pls = sorted(
        placements,
        key=lambda p: (p.tile.z_index, p.tile.part_id, p.tile.src_x_mm, p.tile.src_y_mm),
    )
    items: List[str] = []
    for pl in sorted_pls:
        t = pl.tile
        uri = data_uris.get(t.file_path) if t.file_path else None
        left_px = (t.part_x_mm + t.src_x_mm) * px_per_mm
        top_px = (t.part_y_mm + t.src_y_mm) * px_per_mm
        w_px = t.tile_w_mm * px_per_mm
        h_px = t.tile_h_mm * px_per_mm
        img_left = -t.src_x_mm * px_per_mm
        img_top = -t.src_y_mm * px_per_mm
        full_w = t.part_w_mm * px_per_mm
        full_h = t.part_h_mm * px_per_mm
        if uri:
            inner = (
                f'<img src="{uri}" style="position:absolute;left:{img_left:.2f}px;top:{img_top:.2f}px;'
                f'width:{full_w:.2f}px;height:{full_h:.2f}px;max-width:none;display:block;"/>'
            )
        else:
            inner = f'<div style="width:100%;height:100%;background:#fde68a;font-size:11px;">{html.escape(t.tile_code)}</div>'
        seam_outline = "1px dashed rgba(230,126,34,0.75)" if t.is_tiled else "none"
        items.append(
            f'<div style="position:absolute;left:{left_px:.2f}px;top:{top_px:.2f}px;'
            f'width:{w_px:.2f}px;height:{h_px:.2f}px;overflow:hidden;outline:{seam_outline};">'
            f'{inner}</div>'
        )
    return items


def generate_verify_html(
    manifest: Dict[str, Any],
    placements: List[Placement],
    blank_zones: List[Dict[str, Any]],
    verification: Dict[str, Any],
    data_uris: Dict[Path, str],
    master_uri: Optional[str],
    out_html: Path,
    lineart_placements: Optional[List[Placement]] = None,
    lineart_verification: Optional[Dict[str, Any]] = None,
) -> None:
    """Generate Side-by-Side visual reconstruction HTML using ONLY the packed tiles."""
    lineart_placements = lineart_placements or []
    has_lineart = len(lineart_placements) > 0
    title = html.escape(str(manifest.get("title", "拼合还原校验")))
    tc = manifest["target_canvas"]
    tw_mm = float(tc["width_mm"])
    th_mm = float(tc["height_mm"])

    # Display 2 panels at ~560px each, or 3 panels at ~410px each so all fit cleanly in one screenshot
    target_panel_w = 410.0 if has_lineart else 560.0
    px_per_mm = target_panel_w / tw_mm
    cw_px = round(tw_mm * px_per_mm, 1)
    ch_px = round(th_mm * px_per_mm, 1)

    recon_items = _build_recon_items_html(placements, px_per_mm, data_uris)
    lineart_recon_items = _build_recon_items_html(lineart_placements, px_per_mm, data_uris) if has_lineart else []

    blank_items: List[str] = []
    for bz in blank_zones:
        left_px = float(bz["x_mm"]) * px_per_mm
        top_px = float(bz["y_mm"]) * px_per_mm
        w_px = float(bz["w_mm"]) * px_per_mm
        h_px = float(bz["h_mm"]) * px_per_mm
        hint = html.escape(str(bz.get("blank_hint", bz.get("label", "文字留空"))))
        blank_items.append(
            f'<div style="position:absolute;left:{left_px:.2f}px;top:{top_px:.2f}px;'
            f'width:{w_px:.2f}px;height:{h_px:.2f}px;border:2px dashed #D97706;'
            f'background:rgba(254,243,199,0.5);display:flex;align-items:center;justify-content:center;'
            f'font-size:11px;color:#92400E;font-weight:600;box-sizing:border-box;">留空手写区：{hint}</div>'
        )

    master_panel = (
        f'<img src="{master_uri}" style="width:100%;height:100%;object-fit:fill;display:block;"/>'
        if master_uri
        else '<div style="width:100%;height:100%;display:flex;align-items:center;justify-content:center;color:#9CA3AF;">未提供原稿底图</div>'
    )

    all_passed = verification["passed"] and (lineart_verification["passed"] if lineart_verification else True)
    badge_color = "#16A34A" if all_passed else "#DC2626"
    badge_text = "PASS · 尺寸与拼合校验通过" if all_passed else "FAIL · 发现偏差需修复"

    lineart_card_html = ""
    if has_lineart:
        lineart_card_html = f"""
    <div class="card">
      <h2>③ 浅灰线稿素材 1:1 拼合还原图（Line-Art）</h2>
      <div class="canvas-box" style="background:#FFFFFF;">
        {"".join(lineart_recon_items)}
        {"".join(blank_items)}
      </div>
    </div>"""

    la_map: Dict[int, Dict[str, Any]] = {}
    if lineart_verification:
        for lp in lineart_verification.get("parts", []):
            la_map[int(lp["id"])] = lp

    audit_rows = []
    for pr in verification["parts"]:
        pid = int(pr["id"])
        st_color = "#16A34A" if pr["status"] == "PASS" else "#DC2626"
        la_info = ""
        if has_lineart:
            lp = la_map.get(pid)
            if lp:
                la_info = f" / 线稿 {lp['tile_count']} 片（第 {', '.join(map(str, lp['sheets']))} 页）"
            else:
                la_info = " / 线稿留空"
        audit_rows.append(
            f'<tr><td>#{pid}</td><td>{html.escape(str(pr["label"]))}</td>'
            f'<td>{pr["expected_mm"][0]} × {pr["expected_mm"][1]} mm</td>'
            f'<td>{pr["reconstructed_mm"][0]} × {pr["reconstructed_mm"][1]} mm</td>'
            f'<td>{pr["scale_error_pct"]:.3f}%</td>'
            f'<td>彩 {pr["tile_count"]} 片（第 {", ".join(map(str, pr["sheets"]))} 页）{la_info}</td>'
            f'<td style="color:{st_color};font-weight:700;">{pr["status"]}</td></tr>'
        )

    max_err = max(
        verification["max_scale_error_pct"],
        lineart_verification["max_scale_error_pct"] if lineart_verification else 0.0,
    )
    all_issues = list(verification.get("issues", []))
    all_warns = list(verification.get("edge_warnings", []))
    alert_blocks: List[str] = []
    if all_issues:
        items_li = "".join(f"<li>{html.escape(m)}</li>" for m in all_issues)
        alert_blocks.append(
            f'<div style="background:#FEE2E2;border:1px solid #EF4444;color:#991B1B;border-radius:8px;padding:10px 14px;margin-bottom:14px;font-size:13px;">'
            f'<b>校验未通过（必须修复后再交付）：</b><ul style="margin:6px 0 0 18px;padding:0;">{items_li}</ul></div>'
        )
    if all_warns:
        items_li = "".join(f"<li>{html.escape(m)}</li>" for m in all_warns)
        alert_blocks.append(
            f'<div style="background:#FEF3C7;border:1px solid #F59E0B;color:#92400E;border-radius:8px;padding:10px 14px;margin-bottom:14px;font-size:13px;">'
            f'<b>边缘完整性警告（请检查是否发生直线强切截断）：</b><ul style="margin:6px 0 0 18px;padding:0;">{items_li}</ul></div>'
        )

    la_summary = " ｜ 含浅灰线稿拆件同步校验" if has_lineart else ""
    doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<title>{title} - 拼合还原校验</title>
<style>
  body {{ margin: 0; padding: 20px; background: #F3F4F6; font-family: "PingFang SC","Microsoft YaHei",sans-serif; color: #111827; }}
  .header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }}
  .badge {{ background: {badge_color}; color: #fff; padding: 6px 12px; border-radius: 999px; font-weight: 700; font-size: 13px; }}
  .grid {{ display: flex; gap: 16px; flex-wrap: wrap; align-items: flex-start; }}
  .card {{ background: #fff; border-radius: 10px; padding: 12px; box-shadow: 0 2px 10px rgba(0,0,0,0.08); }}
  .canvas-box {{ position: relative; width: {cw_px}px; height: {ch_px}px; border: 1.5px solid #374151; background: #FFFFFF; overflow: hidden; }}
  h2 {{ margin: 0 0 10px 0; font-size: 14px; color: #374151; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 18px; background: #fff; font-size: 13px; }}
  th, td {{ border: 1px solid #E5E7EB; padding: 7px 10px; text-align: left; }}
  th {{ background: #F9FAFB; }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <h1 style="margin:0;font-size:20px;">{title} · 拼合还原尺寸校验</h1>
      <div style="font-size:13px;color:#6B7280;margin-top:4px;">
        目标画布：{html.escape(str(tc.get('name', '')))}（{tw_mm:.0f}×{th_mm:.0f}mm）｜ 最大比例误差：{max_err:.3f}% ｜ 文字留空区：{verification['blank_text_zones_count']} 处{la_summary}
      </div>
    </div>
    <span class="badge">{badge_text}</span>
  </div>
  {"".join(alert_blocks)}

  <div class="grid">
    <div class="card">
      <h2>① 原始确认总设计稿（Master）</h2>
      <div class="canvas-box">{master_panel}</div>
    </div>
    <div class="card">
      <h2>② 彩色素材 1:1 拼合还原图（Color）</h2>
      <div class="canvas-box">
        {"".join(recon_items)}
        {"".join(blank_items)}
      </div>
    </div>{lineart_card_html}
  </div>

  <table>
    <thead>
      <tr><th>编号</th><th>部件名称</th><th>原稿物理尺寸</th><th>打印拼合还原尺寸</th><th>比例误差</th><th>切片与页码</th><th>校验结果</th></tr>
    </thead>
    <tbody>{"".join(audit_rows)}</tbody>
  </table>
</body>
</html>
"""
    out_html.write_text(doc, encoding="utf-8")


def export_with_chrome(
    browser_bin: str,
    print_html: Path,
    out_pdf: Path,
    verify_html: Path,
    out_verify_png: Path,
    wide_verify: bool = False,
) -> Dict[str, Any]:
    res: Dict[str, Any] = {"pdf_exported": False, "verify_png_exported": False, "errors": []}
    with tempfile.TemporaryDirectory(prefix="craft_chrome_") as tmp_profile:
        common = [
            browser_bin,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            f"--user-data-dir={tmp_profile}",
        ]
        # 1. Exact-size vector+raster PDF
        pdf_cmd = common + [
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_pdf.resolve()}",
            print_html.resolve().as_uri(),
        ]
        try:
            p1 = subprocess.run(pdf_cmd, capture_output=True, text=True, timeout=60)
            if p1.returncode == 0 and out_pdf.is_file() and out_pdf.stat().st_size > 0:
                res["pdf_exported"] = True
            else:
                res["errors"].append(f"Chrome PDF failed: {p1.stderr.strip()}")
        except Exception as exc:
            res["errors"].append(f"Chrome PDF exception: {exc}")

        # 2. Verification side-by-side PNG screenshot
        win_size = "1420,960" if wide_verify else "1280,960"
        shot_cmd = common + [
            f"--window-size={win_size}",
            f"--screenshot={out_verify_png.resolve()}",
            verify_html.resolve().as_uri(),
        ]
        try:
            p2 = subprocess.run(shot_cmd, capture_output=True, text=True, timeout=60)
            if p2.returncode == 0 and out_verify_png.is_file() and out_verify_png.stat().st_size > 0:
                res["verify_png_exported"] = True
            else:
                res["errors"].append(f"Chrome screenshot failed: {p2.stderr.strip()}")
        except Exception as exc:
            res["errors"].append(f"Chrome screenshot exception: {exc}")
    return res


def export_pillow_fallback(
    manifest: Dict[str, Any],
    placements: List[Placement],
    out_pdf: Path,
    out_verify_png: Path,
    dpi: int = 300,
    lineart_placements: Optional[List[Placement]] = None,
) -> Dict[str, Any]:
    """Fallback 300 DPI PDF + comparison PNG using Pillow when Chrome headless is absent."""
    res: Dict[str, Any] = {"pdf_exported": False, "verify_png_exported": False, "errors": []}
    if not PIL_AVAILABLE:
        return res

    lineart_placements = lineart_placements or []
    all_pls = list(placements) + list(lineart_placements)

    # Only raster files can be directly composited by Pillow
    raster_exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
    for pl in all_pls:
        if pl.tile.file_path and pl.tile.file_path.suffix.lower() not in raster_exts:
            res["errors"].append(
                "Pillow fallback skipped because parts contain SVG vectors (use Chrome headless or browser print)."
            )
            return res

    pp = manifest["print_paper"]
    pw_px = int(round(float(pp["width_mm"]) / MM_PER_INCH * dpi))
    ph_px = int(round(float(pp["height_mm"]) / MM_PER_INCH * dpi))
    px_per_mm = dpi / MM_PER_INCH

    def render_section_pages(section_pls: List[Placement]) -> List[Any]:
        by_page: Dict[int, List[Placement]] = {}
        for pl in section_pls:
            by_page.setdefault(pl.page_index, []).append(pl)

        sec_pages: List[Any] = []
        for pi in sorted(by_page.keys()):
            sheet = Image.new("RGB", (pw_px, ph_px), (255, 255, 255))
            draw = ImageDraw.Draw(sheet)
            for pl in by_page[pi]:
                t = pl.tile
                bx = int(round(pl.box_x_mm * px_per_mm))
                by = int(round((pl.box_y_mm + LABEL_H_MM) * px_per_mm))
                art_w_mm = t.tile_h_mm if pl.rotated else t.tile_w_mm
                art_h_mm = t.tile_w_mm if pl.rotated else t.tile_h_mm
                bw = int(round((art_w_mm + 2 * TRIM_MM) * px_per_mm))
                bh = int(round((art_h_mm + 2 * TRIM_MM) * px_per_mm))
                draw.rectangle([bx, by, bx + bw, by + bh], outline=(160, 160, 160), width=2)
                if t.file_path and t.file_path.is_file():
                    im = Image.open(t.file_path).convert("RGBA")
                    full_w_px = max(1, int(round(t.part_w_mm * px_per_mm)))
                    full_h_px = max(1, int(round(t.part_h_mm * px_per_mm)))
                    im = im.resize((full_w_px, full_h_px), Image.Resampling.LANCZOS)
                    crop_box = (
                        int(round(t.src_x_mm * px_per_mm)),
                        int(round(t.src_y_mm * px_per_mm)),
                        int(round((t.src_x_mm + t.tile_w_mm) * px_per_mm)),
                        int(round((t.src_y_mm + t.tile_h_mm) * px_per_mm)),
                    )
                    tile_im = im.crop(crop_box)
                    if pl.rotated:
                        tile_im = tile_im.rotate(-90, expand=True)
                    paste_x = bx + int(round(TRIM_MM * px_per_mm))
                    paste_y = by + int(round(TRIM_MM * px_per_mm))
                    sheet.paste(tile_im, (paste_x, paste_y), tile_im)
            # Draw 100mm calibration ruler at bottom-left
            margin_px = int(round(float(pp.get("margin_mm", DEFAULT_MARGIN_MM)) * px_per_mm))
            ry = ph_px - margin_px - int(round(8 * px_per_mm))
            ruler_w = int(round(100 * px_per_mm))
            draw.line([(margin_px, ry), (margin_px + ruler_w, ry)], fill=(40, 40, 40), width=3)
            for cm in range(11):
                tx = margin_px + int(round(cm * 10 * px_per_mm))
                draw.line([(tx, ry), (tx, ry + int(round(5 * px_per_mm)))], fill=(40, 40, 40), width=2)
            sec_pages.append(sheet)
        return sec_pages

    pages = render_section_pages(placements)
    if lineart_placements:
        pages.extend(render_section_pages(lineart_placements))

    if pages:
        pages[0].save(
            str(out_pdf),
            "PDF",
            resolution=float(dpi),
            save_all=True,
            append_images=pages[1:],
        )
        res["pdf_exported"] = True

    # Simple verification PNG at 3 px/mm
    tc = manifest["target_canvas"]
    v_scale = 3.0
    vw = int(round(float(tc["width_mm"]) * v_scale))
    vh = int(round(float(tc["height_mm"]) * v_scale))
    recon = Image.new("RGB", (vw, vh), (255, 255, 255))
    for pl in sorted(placements, key=lambda p: p.tile.z_index):
        t = pl.tile
        if t.file_path and t.file_path.is_file():
            im = Image.open(t.file_path).convert("RGBA")
            im = im.resize(
                (max(1, int(round(t.part_w_mm * v_scale))), max(1, int(round(t.part_h_mm * v_scale)))),
                Image.Resampling.LANCZOS,
            )
            crop_box = (
                int(round(t.src_x_mm * v_scale)),
                int(round(t.src_y_mm * v_scale)),
                int(round((t.src_x_mm + t.tile_w_mm) * v_scale)),
                int(round((t.src_y_mm + t.tile_h_mm) * v_scale)),
            )
            tile_im = im.crop(crop_box)
            recon.paste(
                tile_im,
                (int(round((t.part_x_mm + t.src_x_mm) * v_scale)), int(round((t.part_y_mm + t.src_y_mm) * v_scale))),
                tile_im,
            )
    recon.save(str(out_verify_png))
    res["verify_png_exported"] = True
    return res


def crop_parts_from_master_if_needed(
    manifest: Dict[str, Any],
    base_dir: Path,
    out_dir: Path,
) -> None:
    tc = manifest["target_canvas"]
    tw_mm = float(tc["width_mm"])
    th_mm = float(tc["height_mm"])

    def _crop_from(image_rel: Optional[str], field_key: str, subdir_name: str, require_flag: bool) -> None:
        if not image_rel:
            return
        img_path = (base_dir / image_rel).resolve()
        if not img_path.is_file():
            return
        targets = [
            p
            for p in manifest.get("parts", [])
            if not p.get(field_key)
            and (not require_flag or p.get("crop_from_master"))
            and not (field_key == "lineart_file" and p.get("is_text", False) and not manifest.get("lineart_include_text", False))
        ]
        if not targets:
            return
        if not PIL_AVAILABLE:
            raise RuntimeError(
                f"Manifest needs cropping '{field_key}' from '{image_rel}', which requires Pillow (PIL). "
                "Install Pillow or supply individual part SVG/PNG files."
            )
        src_im = Image.open(img_path).convert("RGBA")
        mw, mh = src_im.size
        crop_dir = out_dir / subdir_name
        crop_dir.mkdir(parents=True, exist_ok=True)
        for p in targets:
            x0 = max(0, int(round(float(p["x_mm"]) / tw_mm * mw)))
            y0 = max(0, int(round(float(p["y_mm"]) / th_mm * mh)))
            x1 = min(mw, int(round((float(p["x_mm"]) + float(p["w_mm"])) / tw_mm * mw)))
            y1 = min(mh, int(round((float(p["y_mm"]) + float(p["h_mm"])) / th_mm * mh)))
            cropped = src_im.crop((x0, y0, x1, y1))
            if not p.get("skip_clean", False):
                cropped = clean_part_image(cropped, drop_border_debris=not bool(p.get("allow_flat_edge", False)))
            dst = crop_dir / f"part_{int(p['id']):02d}.png"
            cropped.save(str(dst))
            p[field_key] = str(dst)

    _crop_from(manifest.get("master_image"), "file", "cropped_parts", require_flag=True)
    if manifest.get("lineart_image") and (
        manifest.get("include_lineart_parts", True)
        or any(p.get("crop_from_master") for p in manifest.get("parts", []))
    ):
        _crop_from(manifest.get("lineart_image"), "lineart_file", "cropped_lineart_parts", require_flag=False)


def cmd_pack(manifest_path: Path, out_dir: Path, skip_pdf: bool = False) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    base_dir = manifest_path.parent.resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    crop_parts_from_master_if_needed(manifest, base_dir, out_dir)

    pp = manifest["print_paper"]
    pw_mm = float(pp["width_mm"])
    ph_mm = float(pp["height_mm"])
    margin_mm = float(pp.get("margin_mm", DEFAULT_MARGIN_MM))
    text_mode = str(manifest.get("text_mode", "print"))
    lineart_include_text = bool(manifest.get("lineart_include_text", False))

    origin_x = margin_mm
    origin_y = margin_mm + HEADER_H_MM + 2.0
    usable_w = pw_mm - 2 * margin_mm
    usable_h = ph_mm - 2 * margin_mm - HEADER_H_MM - FOOTER_H_MM - 4.0

    printable_parts: List[Dict[str, Any]] = []
    blank_zones: List[Dict[str, Any]] = []
    for p in manifest.get("parts", []):
        if p.get("is_text", False) and text_mode == "blank":
            blank_zones.append(p)
        else:
            printable_parts.append(p)

    include_lineart = bool(
        manifest.get("include_lineart_parts", False)
        or manifest.get("lineart_image")
        or any(p.get("lineart_file") for p in printable_parts)
    )

    all_tiles: List[TileSpec] = []
    data_uris: Dict[Path, str] = {}
    for p in printable_parts:
        fp: Optional[Path] = None
        if p.get("file"):
            cand = Path(str(p["file"]))
            fp = cand if cand.is_absolute() else (base_dir / cand).resolve()
            if not fp.is_file():
                raise FileNotFoundError(f"Part #{p['id']} file not found: {fp}")
            if fp not in data_uris:
                data_uris[fp] = file_to_data_uri(fp)
        all_tiles.extend(build_tiles_for_part(p, fp, usable_w, usable_h))

    lineart_parts: List[Dict[str, Any]] = []
    lineart_tiles: List[TileSpec] = []
    if include_lineart:
        for p in printable_parts:
            if p.get("is_text", False) and not lineart_include_text:
                continue
            lineart_parts.append(p)
            lfp: Optional[Path] = None
            if p.get("lineart_file"):
                cand = Path(str(p["lineart_file"]))
                lfp = cand if cand.is_absolute() else (base_dir / cand).resolve()
                if not lfp.is_file():
                    raise FileNotFoundError(f"Part #{p['id']} lineart_file not found: {lfp}")
                if lfp not in data_uris:
                    data_uris[lfp] = file_to_data_uri(lfp)
            lineart_tiles.extend(build_tiles_for_part(p, lfp, usable_w, usable_h))

    master_uri: Optional[str] = None
    if manifest.get("master_image"):
        mp = Path(str(manifest["master_image"]))
        mp = mp if mp.is_absolute() else (base_dir / mp).resolve()
        if mp.is_file():
            master_uri = file_to_data_uri(mp)

    placements = pack_tiles_guillotine(all_tiles, origin_x, origin_y, usable_w, usable_h)
    verification = verify_layout(
        placements, printable_parts, blank_zones, origin_x, origin_y, usable_w, usable_h
    )

    color_sheet_count = max((p.page_index for p in placements), default=-1) + 1
    lineart_placements: List[Placement] = []
    lineart_verification: Optional[Dict[str, Any]] = None
    if include_lineart and lineart_tiles:
        lineart_placements = pack_tiles_guillotine(lineart_tiles, origin_x, origin_y, usable_w, usable_h)
        lineart_verification = verify_layout(
            lineart_placements, lineart_parts, blank_zones, origin_x, origin_y, usable_w, usable_h
        )
        # Shift line-art sheet page numbers so they reflect their true appended position in the PDF
        for pr in lineart_verification["parts"]:
            pr["sheets"] = [s + color_sheet_count for s in pr["sheets"]]

    lineart_sheet_count = max((p.page_index for p in lineart_placements), default=-1) + 1
    overall_passed = verification["passed"] and (
        lineart_verification["passed"] if lineart_verification is not None else True
    )
    if lineart_verification is not None:
        verification["lineart_passed"] = lineart_verification["passed"]
        verification["lineart_parts"] = lineart_verification["parts"]
        verification["passed"] = overall_passed
        if not lineart_verification["passed"]:
            verification["issues"].extend(
                f"[lineart] {msg}" for msg in lineart_verification["issues"]
            )
        if lineart_verification.get("edge_warnings"):
            verification["edge_warnings"].extend(
                f"[lineart] {msg}" for msg in lineart_verification["edge_warnings"]
            )

    # Generate curved contour-following die-cut PNGs for non-tiled transparent RGBA parts
    diecut_uris: Dict[Path, str] = {}
    if PIL_AVAILABLE and manifest.get("contour_cut_lines", True):
        diecut_dir = out_dir / "_diecut_cache"
        seen_dc: set = set()
        for idx_pl, pl in enumerate(list(placements) + list(lineart_placements)):
            t = pl.tile
            if t.is_tiled or not t.file_path or t.file_path in seen_dc:
                continue
            seen_dc.add(t.file_path)
            dc_dst = diecut_dir / f"dc_{idx_pl:03d}_{t.file_path.stem}.png"
            dc_out = _make_contour_diecut_png(t.file_path, t.tile_w_mm, t.tile_h_mm, TRIM_MM, dc_dst)
            if dc_out and dc_out.is_file():
                diecut_uris[t.file_path] = file_to_data_uri(dc_out)

    print_html = out_dir / "print_pack.html"
    verify_html = out_dir / "verify_reconstruction.html"
    out_pdf = out_dir / "print_pack.pdf"
    out_verify_png = out_dir / "verify_compare.png"
    plan_json = out_dir / "layout_plan.json"

    generate_print_pack_html(
        manifest,
        placements,
        printable_parts,
        blank_zones,
        data_uris,
        master_uri,
        print_html,
        lineart_placements=lineart_placements,
        diecut_uris=diecut_uris,
    )
    generate_verify_html(
        manifest,
        placements,
        blank_zones,
        verification,
        data_uris,
        master_uri,
        verify_html,
        lineart_placements=lineart_placements,
        lineart_verification=lineart_verification,
    )

    export_info: Dict[str, Any] = {
        "mode": "html-only",
        "pdf_path": None,
        "verify_png_path": None,
        "errors": [],
    }
    if not skip_pdf:
        browser_bin = find_browser_binary()
        if browser_bin:
            r = export_with_chrome(
                browser_bin,
                print_html,
                out_pdf,
                verify_html,
                out_verify_png,
                wide_verify=bool(lineart_placements),
            )
            export_info["errors"].extend(r["errors"])
            if r["pdf_exported"]:
                export_info["mode"] = "chrome-pdf"
                export_info["pdf_path"] = str(out_pdf)
            if r["verify_png_exported"]:
                export_info["verify_png_path"] = str(out_verify_png)

        # Automatic fallback to Pillow 300 DPI if Chrome unavailable or blocked
        if not export_info["pdf_path"] and PIL_AVAILABLE:
            r = export_pillow_fallback(
                manifest,
                placements,
                out_pdf,
                out_verify_png,
                lineart_placements=lineart_placements,
            )
            export_info["errors"].extend(r["errors"])
            if r["pdf_exported"]:
                export_info["mode"] = "pillow-pdf"
                export_info["pdf_path"] = str(out_pdf)
            if not export_info["verify_png_path"] and r["verify_png_exported"]:
                export_info["verify_png_path"] = str(out_verify_png)

        if not export_info["pdf_path"]:
            export_info["mode"] = "html-print"

    plan = {
        "title": manifest.get("title", ""),
        "target_canvas": manifest["target_canvas"],
        "print_paper": pp,
        "text_mode": text_mode,
        "include_lineart_parts": bool(lineart_placements),
        "total_pdf_pages": 1 + color_sheet_count + lineart_sheet_count,
        "cut_sheet_count": color_sheet_count,
        "lineart_sheet_count": lineart_sheet_count,
        "outputs": {
            "print_html": str(print_html),
            "verify_html": str(verify_html),
            "pdf": export_info["pdf_path"],
            "verify_png": export_info["verify_png_path"],
        },
        "export": export_info,
        "verification": verification,
        "placements": [
            {
                "variant": "color",
                "part_id": pl.tile.part_id,
                "tile_code": pl.tile.tile_code,
                "label": pl.tile.label,
                "pdf_page": pl.page_index + 2,
                "box_mm": [pl.box_x_mm, pl.box_y_mm, pl.box_w_mm, pl.box_h_mm],
                "tile_mm": [pl.tile.tile_w_mm, pl.tile.tile_h_mm],
                "rotated_90": pl.rotated,
                "is_tiled": pl.tile.is_tiled,
                "seam_notes": pl.tile.seam_notes,
            }
            for pl in placements
        ]
        + [
            {
                "variant": "lineart",
                "part_id": pl.tile.part_id,
                "tile_code": pl.tile.tile_code,
                "label": pl.tile.label,
                "pdf_page": pl.page_index + 2 + color_sheet_count,
                "box_mm": [pl.box_x_mm, pl.box_y_mm, pl.box_w_mm, pl.box_h_mm],
                "tile_mm": [pl.tile.tile_w_mm, pl.tile.tile_h_mm],
                "rotated_90": pl.rotated,
                "is_tiled": pl.tile.is_tiled,
                "seam_notes": pl.tile.seam_notes,
            }
            for pl in lineart_placements
        ],
    }
    plan_json.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return plan


def cmd_lighten_lineart(
    input_path: Path,
    out_path: Path,
    target_gray: int = 192,
    thin_passes: int = 1,
    white_cutoff: int = 235,
) -> Dict[str, Any]:
    """
    Convert heavy black/dark line-art PNGs (common from image-gen models) into
    ultra-thin, very light-gray tracing sheets on pure white background.
    """
    if not PIL_AVAILABLE:
        raise RuntimeError(
            "Pillow (PIL) is required for raster line-art post-processing. "
            "Without Pillow, apply CSS opacity (e.g., 0.25) on pure white background."
        )
    im = Image.open(input_path).convert("L")
    # Clean near-white background noise to pure white first
    im = im.point(lambda p: 255 if p >= white_cutoff else p)
    # Optionally thin thick dark lines by expanding white pixels gently
    for _ in range(max(0, thin_passes)):
        thinned = im.filter(ImageFilter.MaxFilter(3))
        # Blend lightly so ultra-thin lines don't completely break
        im = Image.blend(im, thinned, alpha=0.75)
    # Remap remaining dark tones [0..white_cutoff] -> [target_gray..255]
    lo = max(140, min(230, target_gray))
    span = max(1, white_cutoff)
    lut = [
        255 if v >= white_cutoff else int(round(lo + (255 - lo) * (v / span)))
        for v in range(256)
    ]
    out_im = im.point(lut).convert("RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_im.save(str(out_path))
    return {
        "input": str(input_path),
        "output": str(out_path),
        "target_gray": lo,
        "thin_passes": thin_passes,
        "ok": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Kids Craft Homework exact-scale packing, verification & PDF export CLI"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check-env", help="Report available Python/Pillow/Browser capabilities")

    p_pack = sub.add_parser("pack", help="Pack parts, run verification, and export print HTML/PDF")
    p_pack.add_argument("--manifest", required=True, help="Path to manifest.json")
    p_pack.add_argument("--out", required=True, help="Output directory")
    p_pack.add_argument("--skip-pdf", action="store_true", help="Generate HTML & JSON only")

    p_line = sub.add_parser(
        "lighten-lineart",
        help="Post-process dark/thick raster line-art into ultra-thin light-gray tracing lines",
    )
    p_line.add_argument("--input", required=True, help="Input line-art PNG/JPG")
    p_line.add_argument("--out", required=True, help="Output light-gray tracing PNG")
    p_line.add_argument("--gray", type=int, default=192, help="Darkest line gray level (185-205, default 192)")
    p_line.add_argument("--thin", type=int, default=1, help="Gentle line-thinning passes (0-2, default 1)")

    p_clean = sub.add_parser(
        "clean-part",
        help="Remove exterior white background (preserving interior whites), drop edge debris, and tight-trim",
    )
    p_clean.add_argument("--input", required=True, help="Input part PNG/JPG")
    p_clean.add_argument("--out", required=True, help="Output transparent RGBA PNG")
    p_clean.add_argument("--white-thresh", type=int, default=236, help="Min RGB channel for background white")
    p_clean.add_argument("--sat-thresh", type=int, default=28, help="Max RGB spread for background white")

    p_split = sub.add_parser(
        "split-sheet",
        help="Auto-split a white-background isolated sticker sheet into clean contour-masked RGBA parts",
    )
    p_split.add_argument("--sheet", required=True, help="Input white-background sticker sheet PNG/JPG")
    p_split.add_argument("--out", required=True, help="Output directory for item_01.png, item_02.png, ...")
    p_split.add_argument("--white-thresh", type=int, default=236, help="Min RGB channel for background white")
    p_split.add_argument("--sat-thresh", type=int, default=28, help="Max RGB spread for background white")
    p_split.add_argument("--min-area-pct", type=float, default=0.25, help="Minimum component area % of sheet")
    p_split.add_argument("--merge-gap-px", type=int, default=6, help="Gap (px) to merge nearby tiny accents")

    args = parser.parse_args()
    if args.cmd == "check-env":
        print(json.dumps(cmd_check_env(), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "pack":
        plan = cmd_pack(Path(args.manifest), Path(args.out), skip_pdf=args.skip_pdf)
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0 if plan["verification"]["passed"] else 2
    if args.cmd == "lighten-lineart":
        res = cmd_lighten_lineart(
            Path(args.input), Path(args.out), target_gray=args.gray, thin_passes=args.thin
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "clean-part":
        res = cmd_clean_part(
            Path(args.input), Path(args.out), white_thresh=args.white_thresh, sat_thresh=args.sat_thresh
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "split-sheet":
        res = cmd_split_sheet(
            Path(args.sheet),
            Path(args.out),
            white_thresh=args.white_thresh,
            sat_thresh=args.sat_thresh,
            min_area_pct=args.min_area_pct,
            merge_gap_px=args.merge_gap_px,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
