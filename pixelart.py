#!/usr/bin/env python3
"""pixelart.py — deterministic pixel art renderer for text sprite specs.

No AI, no network. A sprite is a plain-text file: a palette legend mapping
single characters to hex colors, followed by one or more character grids
(frames). This tool renders those grids to PNG, spritesheets, and GIFs,
and can convert a PNG back to a text grid for inspection.

Spec format (see SKILL.md for full docs):

    # a comment
    scale: 8              # default preview upscale factor
    outline: #1a1c2c      # optional: 1px outline around opaque pixels
    mirror-x: even        # optional: rows are the LEFT half; even|odd
    fps: 8                # optional: default GIF speed

    palette:
      . = transparent
      G = #38b764
      D = #257953
      K = #1a1c2c

    frame: idle_0
    ....GGGG....
    ...GGGGGG...
    (etc.)
    ---
    frame: idle_1
    ...

Commands:
    render  SPEC -o out.png   [--frame N|name] [--scale S] [--all] [--no-preview]
    sheet   SPEC -o sheet.png [--scale S] [--columns C] [--padding P]
    gif     SPEC -o anim.gif  [--scale S] [--fps F] [--background HEX]
    preview IMAGE             [--scale S]   # PNG -> text grid + legend
    palettes [NAME]                          # list built-in palettes
"""

import argparse
import math
import os
import re
import sys

from PIL import Image

TRANSPARENT = (0, 0, 0, 0)

BUILTIN_PALETTES = {
    "gameboy": ["#0f380f", "#306230", "#8bac0f", "#9bbc0f"],
    "pico8": [
        "#000000", "#1d2b53", "#7e2553", "#008751", "#ab5236", "#5f574f",
        "#c2c3c7", "#fff1e8", "#ff004d", "#ffa300", "#ffec27", "#00e436",
        "#29adff", "#83769c", "#ff77a8", "#ffccaa",
    ],
    "sweetie16": [
        "#1a1c2c", "#5d275d", "#b13e53", "#ef7d57", "#ffcd75", "#a7f070",
        "#38b764", "#257179", "#29366f", "#3b5dc9", "#41a6f6", "#73eff7",
        "#f4f4f4", "#94b0c2", "#566c86", "#333c57",
    ],
    "nes": [
        "#000000", "#fcfcfc", "#f8f8f8", "#bcbcbc", "#7c7c7c", "#a4e4fc",
        "#3cbcfc", "#0078f8", "#0000fc", "#b8b8f8", "#6888fc", "#0058f8",
        "#f8b8f8", "#f878f8", "#d800cc", "#e40058", "#f85898", "#f87858",
        "#fca044", "#f8b800", "#b8f818", "#58d854", "#00a800", "#00e8d8",
    ],
}

PREVIEW_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789@$%&*+?"


def parse_color(value, where=""):
    v = value.strip().lower()
    if v in ("transparent", "none", "clear"):
        return TRANSPARENT
    m = re.fullmatch(r"#?([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})", v)
    if not m:
        raise SystemExit(f"error: bad color '{value}' {where} (use #rgb, #rrggbb, #rrggbbaa, or 'transparent')")
    h = m.group(1)
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    a = int(h[6:8], 16) if len(h) == 8 else 255
    return (r, g, b, a)


class Spec:
    def __init__(self):
        self.palette = {}          # char -> RGBA
        self.frames = []           # list of (name, [row strings])
        self.scale = None
        self.outline = None
        self.mirror_x = None       # None | 'even' | 'odd'
        self.fps = 8


def parse_spec(path):
    try:
        text = open(path, encoding="utf-8").read()
    except OSError as e:
        raise SystemExit(f"error: cannot read spec: {e}")

    spec = Spec()
    cur_name = None
    cur_rows = []
    in_palette = False

    def flush_frame():
        nonlocal cur_name, cur_rows
        if cur_rows:
            spec.frames.append((cur_name or f"frame_{len(spec.frames)}", cur_rows))
        cur_name, cur_rows = None, []

    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if in_palette:
            m = re.fullmatch(r"(\S)\s*=\s*(\S+)", stripped)
            if m:
                spec.palette[m.group(1)] = parse_color(m.group(2), f"at line {lineno}")
                continue
            in_palette = False  # fall through, reprocess as normal line

        if re.fullmatch(r"-{3,}", stripped):
            flush_frame()
            continue
        if stripped.lower() == "palette:":
            in_palette = True
            continue
        m = re.fullmatch(r"(size|scale|outline|mirror-x|background|fps|frame)\s*:\s*(.*)", stripped, re.IGNORECASE)
        if m:
            key, val = m.group(1).lower(), m.group(2).strip()
            if key == "frame":
                flush_frame()
                cur_name = val or None
            elif key == "scale":
                spec.scale = max(1, int(val))
            elif key == "fps":
                spec.fps = max(1, int(val))
            elif key == "outline":
                spec.outline = None if val.lower() in ("none", "") else parse_color(val, f"at line {lineno}")
            elif key == "mirror-x":
                v = val.lower()
                if v in ("true", "even", "yes"):
                    spec.mirror_x = "even"
                elif v == "odd":
                    spec.mirror_x = "odd"
                elif v in ("false", "no", "none"):
                    spec.mirror_x = None
                else:
                    raise SystemExit(f"error: mirror-x must be even|odd|false (line {lineno})")
            # 'size' and 'background' accepted but size is inferred from rows
            continue

        # otherwise: a grid row
        cur_rows.append(line.lstrip("﻿"))

    flush_frame()

    if not spec.frames:
        raise SystemExit("error: spec has no frame rows")
    if "." not in spec.palette:
        spec.palette["."] = TRANSPARENT
    spec.palette[" "] = TRANSPARENT

    # validate characters
    for name, rows in spec.frames:
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch not in spec.palette:
                    raise SystemExit(
                        f"error: frame '{name}' row {y} col {x}: char '{ch}' not in palette "
                        f"(defined: {' '.join(sorted(c for c in spec.palette if c != ' '))})"
                    )
    return spec


def render_frame(rows, spec):
    if spec.mirror_x:
        rows = [r + r[::-1] if spec.mirror_x == "even" else r + r[:-1][::-1] for r in rows]
    w = max(len(r) for r in rows)
    h = len(rows)
    img = Image.new("RGBA", (w, h), TRANSPARENT)
    px = img.load()
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            px[x, y] = spec.palette[ch]

    if spec.outline:
        src = img.copy().load()
        for y in range(h):
            for x in range(w):
                if src[x, y][3] != 0:
                    continue
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and src[nx, ny][3] != 0 and src[nx, ny] != spec.outline:
                        px[x, y] = spec.outline
                        break
    return img


def upscale(img, s):
    return img if s == 1 else img.resize((img.width * s, img.height * s), Image.NEAREST)


def auto_scale(img, target=320, cap=32):
    return max(1, min(cap, round(target / max(img.width, img.height))))


def checkerboard_composite(img, s):
    """Upscale by s and place on a checkerboard so transparency is visible."""
    big = upscale(img, s)
    bg = Image.new("RGBA", big.size)
    px = bg.load()
    c1, c2 = (60, 60, 66, 255), (46, 46, 52, 255)
    for y in range(big.height):
        for x in range(big.width):
            px[x, y] = c1 if ((x // s) + (y // s)) % 2 == 0 else c2
    bg.alpha_composite(big)
    return bg


def write_preview(img, out_path, scale):
    s = scale or auto_scale(img)
    root, _ = os.path.splitext(out_path)
    ppath = root + "_preview.png"
    checkerboard_composite(img, s).save(ppath)
    return ppath, s


def pick_frames(spec, which):
    frames = [(name, render_frame(rows, spec)) for name, rows in spec.frames]
    if which is None:
        return frames
    if which.isdigit():
        i = int(which)
        if i >= len(frames):
            raise SystemExit(f"error: frame index {i} out of range (0..{len(frames)-1})")
        return [frames[i]]
    for f in frames:
        if f[0] == which:
            return [f]
    raise SystemExit(f"error: no frame named '{which}' (have: {', '.join(n for n, _ in frames)})")


def pad_to_common_size(images):
    w = max(i.width for i in images)
    h = max(i.height for i in images)
    out = []
    for im in images:
        if im.size == (w, h):
            out.append(im)
        else:
            canvas = Image.new("RGBA", (w, h), TRANSPARENT)
            canvas.paste(im, (0, 0))
            out.append(canvas)
    return out


# ---------------------------------------------------------------- commands

def cmd_render(args):
    spec = parse_spec(args.spec)
    frames = pick_frames(spec, args.frame)
    targets = frames if args.all else frames[:1]
    root, ext = os.path.splitext(args.output)
    for i, (name, img) in enumerate(targets):
        out = args.output if len(targets) == 1 else f"{root}_{i}{ext or '.png'}"
        s = args.scale or 1
        upscale(img, s).save(out)
        msg = f"wrote {out}  ({img.width}x{img.height} px" + (f", saved at {s}x" if s > 1 else "") + ")"
        if not args.no_preview:
            ppath, ps = write_preview(img, out, spec.scale)
            msg += f"  preview: {ppath} ({ps}x)"
        print(msg)
    if len(spec.frames) > 1 and args.frame is None and not args.all:
        print(f"note: spec has {len(spec.frames)} frames; rendered the first. Use --all, --frame, 'sheet' or 'gif'.")


def cmd_sheet(args):
    spec = parse_spec(args.spec)
    frames = pad_to_common_size([img for _, img in pick_frames(spec, None)])
    n = len(frames)
    cols = args.columns or n
    rows_n = math.ceil(n / cols)
    fw, fh, pad = frames[0].width, frames[0].height, args.padding
    sheet = Image.new("RGBA", (cols * fw + (cols - 1) * pad, rows_n * fh + (rows_n - 1) * pad), TRANSPARENT)
    for i, im in enumerate(frames):
        sheet.paste(im, ((i % cols) * (fw + pad), (i // cols) * (fh + pad)))
    s = args.scale or 1
    upscale(sheet, s).save(args.output)
    print(f"wrote {args.output}  ({n} frames of {fw}x{fh}, sheet {sheet.width}x{sheet.height} px"
          + (f", saved at {s}x" if s > 1 else "") + ")")
    if not args.no_preview:
        ppath, ps = write_preview(sheet, args.output, spec.scale)
        print(f"preview: {ppath} ({ps}x)")


def cmd_gif(args):
    spec = parse_spec(args.spec)
    frames = pad_to_common_size([img for _, img in pick_frames(spec, None)])
    s = args.scale or spec.scale or auto_scale(frames[0])
    frames = [upscale(f, s) for f in frames]
    bg = parse_color(args.background, "for --background") if args.background else None
    if bg:
        flat = []
        for f in frames:
            canvas = Image.new("RGBA", f.size, bg)
            canvas.alpha_composite(f)
            flat.append(canvas)
        frames = flat

    # exact palettization (pixel art has few colors)
    colors = []
    for f in frames:
        for c in f.getdata():
            c = c if c[3] >= 128 else TRANSPARENT
            if c not in colors:
                colors.append(c)
    has_alpha = TRANSPARENT in colors
    if has_alpha:
        colors.remove(TRANSPARENT)
        colors.insert(0, TRANSPARENT)
    if len(colors) > 256:
        raise SystemExit(f"error: {len(colors)} colors exceed GIF's 256-color limit")
    index = {c: i for i, c in enumerate(colors)}
    pal = []
    for c in colors:
        pal.extend([c[0], c[1], c[2]] if c[3] else [255, 0, 255])
    pal.extend([0] * (768 - len(pal)))

    pframes = []
    for f in frames:
        p = Image.new("P", f.size)
        p.putpalette(pal)
        p.putdata([index[c if c[3] >= 128 else TRANSPARENT] for c in f.getdata()])
        pframes.append(p)

    fps = args.fps or spec.fps
    kwargs = dict(save_all=True, append_images=pframes[1:], duration=int(round(1000 / fps)), loop=0, disposal=2)
    if has_alpha:
        kwargs["transparency"] = 0
    pframes[0].save(args.output, **kwargs)
    print(f"wrote {args.output}  ({len(frames)} frames at {fps} fps, {frames[0].width}x{frames[0].height} px, {s}x scale)")


def cmd_preview(args):
    try:
        img = Image.open(args.image).convert("RGBA")
    except OSError as e:
        raise SystemExit(f"error: cannot open image: {e}")
    s = args.scale
    w, h = img.width // s, img.height // s
    if w > 96 or h > 96:
        raise SystemExit(f"error: {w}x{h} cells is too large to print; pass --scale to downsample (image {img.width}x{img.height})")
    px = img.load()
    legend = {}  # color -> char
    grid = []
    for y in range(h):
        row = []
        for x in range(w):
            c = px[x * s, y * s]
            c = TRANSPARENT if c[3] < 128 else c[:3] + (255,)
            if c not in legend:
                legend[c] = "." if c == TRANSPARENT else PREVIEW_CHARS[len([k for k in legend if k != TRANSPARENT]) % len(PREVIEW_CHARS)]
            row.append(legend[c])
        grid.append("".join(row))
    print("palette:")
    for c, ch in sorted(legend.items(), key=lambda kv: kv[1]):
        val = "transparent" if c == TRANSPARENT else "#{:02x}{:02x}{:02x}".format(*c[:3])
        print(f"  {ch} = {val}")
    print()
    print("\n".join(grid))


def cmd_palettes(args):
    names = [args.name] if args.name else sorted(BUILTIN_PALETTES)
    for n in names:
        if n not in BUILTIN_PALETTES:
            raise SystemExit(f"error: unknown palette '{n}' (have: {', '.join(sorted(BUILTIN_PALETTES))})")
        print(f"{n}:")
        for i, c in enumerate(BUILTIN_PALETTES[n]):
            print(f"  {c}")
        print()


def main():
    ap = argparse.ArgumentParser(prog="pixelart", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("render", help="render a frame (or all frames) to PNG")
    p.add_argument("spec")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--frame", help="frame index or name (default: first)")
    p.add_argument("--all", action="store_true", help="render every frame to name_N.png")
    p.add_argument("--scale", type=int, help="upscale factor for the output PNG itself (default 1)")
    p.add_argument("--no-preview", action="store_true", help="skip writing *_preview.png")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("sheet", help="render all frames into one spritesheet PNG")
    p.add_argument("spec")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--columns", type=int)
    p.add_argument("--padding", type=int, default=0, help="pixels between frames (default 0)")
    p.add_argument("--scale", type=int)
    p.add_argument("--no-preview", action="store_true")
    p.set_defaults(func=cmd_sheet)

    p = sub.add_parser("gif", help="render all frames as an animated GIF")
    p.add_argument("spec")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--fps", type=int)
    p.add_argument("--scale", type=int)
    p.add_argument("--background", help="composite onto a solid color, e.g. #222323")
    p.set_defaults(func=cmd_gif)

    p = sub.add_parser("preview", help="convert a PNG back into a text grid + legend")
    p.add_argument("image")
    p.add_argument("--scale", type=int, default=1, help="source pixels per cell (use N if image was saved at Nx)")
    p.set_defaults(func=cmd_preview)

    p = sub.add_parser("palettes", help="list built-in palettes (hex values to copy into specs)")
    p.add_argument("name", nargs="?")
    p.set_defaults(func=cmd_palettes)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
