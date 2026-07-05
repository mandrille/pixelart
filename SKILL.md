---
name: pixel-art
description: Generate pixel art by code, without AI image models. Write sprites as text grids (character rows + hex color legend) and render them deterministically to PNG, spritesheets, or animated GIFs with pixelart.py. Use when asked to create pixel art, sprites, sprite sheets, game icons, tiles, or pixel animations.
---

# Pixel Art Generator

Deterministic pixel art from text specs. You author the art by writing a
character grid; `pixelart.py` (this skill's directory) renders it. No AI
image generation is involved — the grid IS the art, so you have exact
pixel-level control and results are reproducible.

Installed as an editable pip package: the `pixelart` command works from any
directory. If `pixelart` is not found (fresh shell without updated PATH), fall
back to `python "C:\Users\lordm\.claude\skills\pixel-art\pixelart.py" ...` —
same interface.

## Workflow (always follow this loop)

1. Write a `.txt` sprite spec (format below) next to where the asset belongs,
   or in the scratchpad if it's a draft.
2. Render it: `pixelart render sprite.txt -o sprite.png`
3. **Read the generated `*_preview.png` with the Read tool and look at it.**
   The preview is upscaled on a checkerboard so shape, silhouette, and
   transparency are visible. Judge it like an artist: silhouette readable?
   shading direction consistent? outline clean?
4. Edit the spec text and re-render until it looks right. Expect 2–4 iterations.
5. Deliver the 1x PNG (game engines want 1x); keep the spec file as the
   editable "source code" of the sprite.

## Spec format

```
# comment lines start with #
scale: 10            # preferred preview upscale (optional)
outline: #1a1c2c     # auto 1px outline around opaque pixels (optional)
mirror-x: even       # rows are the LEFT half; 'even' doubles width,
                     # 'odd' shares the last column as center (optional)
fps: 8               # default GIF speed (optional)

palette:
  . = transparent
  G = #38b764
  D = #257953
  W = #f4f4f4
  K = #1a1c2c

frame: idle_0
....GGGG....
..GGGGGGGG..
.GGWKGGWKGG.
.GGGGGGGGGG.
..DDDDDDDD..
---
frame: idle_1
............
....GGGG....
..GGWKWKGG..
.GGGGGGGGGG.
.DDDDDDDDDD.
```

Rules:
- Palette keys are any single non-space character. `.` and space are always
  transparent. Colors: `#rgb`, `#rrggbb`, `#rrggbbaa`, or `transparent`.
- Every frame is one grid; separate frames with `---` or `frame: name` lines.
- Width is the longest row; short rows are padded transparent.
- With `mirror-x`, only draw the left half — great for symmetric sprites
  (faces, items, idle poses).

## Commands

```
pixelart render  spec.txt -o out.png [--frame N|name] [--all] [--scale S]
pixelart sheet   spec.txt -o sheet.png [--columns C] [--padding P]
pixelart gif     spec.txt -o anim.gif [--fps F] [--scale S] [--background #hex]
pixelart preview image.png [--scale S]    # PNG -> text grid (inspect existing art)
pixelart palettes [name]                  # built-ins: gameboy, pico8, sweetie16, nes
```

`render` and `sheet` also write `*_preview.png` (upscaled, checkerboard
background) unless `--no-preview`. GIFs are palettized exactly — colors are
never approximated.

`preview` is the reverse direction: point it at any small PNG (sprite you or
someone else made) to get back a text grid you can edit. If the PNG was saved
upscaled, pass `--scale` with that factor.

## Craft guidelines for good pixel art

- **Silhouette first**: block the shape in one color, check the preview, then
  add interior detail. If the silhouette isn't readable, detail won't save it.
- **Small palettes**: 3–5 colors per material (base, shadow, highlight).
  Steal ramps from `palettes sweetie16` rather than inventing hex values.
- **Consistent light source**: pick top-left; highlights up-left, shadows
  down-right, on every material.
- **Hue-shift ramps**: shadows shift toward blue/purple, highlights toward
  yellow — don't just darken/lighten the same hue.
- **Outlines**: `outline:` gives a uniform dark outline; for selective
  ("selout") outlines, draw them manually in the grid instead.
- **Animation**: 2 frames for idle bounce, 4 for walk cycles. Move the whole
  silhouette 1px and squash/stretch rather than redrawing.
- Typical sizes: 8x8 (tiny icons), 16x16 (items/tiles), 24x24–32x32
  (characters), 48x48+ (bosses/portraits).

An example spec lives in `examples/slime.txt` in this skill's directory.
