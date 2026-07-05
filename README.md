# pixelart

Deterministic pixel art from plain text. No AI image models — you write a
sprite as a character grid with a hex color legend, and `pixelart` renders it
to PNG, spritesheet, or animated GIF. Every pixel is exactly what the spec
says, so sprites are diffable, hand-editable, and reproducible.

Built to be authored by LLM coding agents (Claude Code loads it as a skill via
`SKILL.md`), but it's just as usable by humans.

## Install

```
pip install git+https://github.com/mandrille/pixelart
```

or clone and `pip install -e .` (needs Python 3.9+ and Pillow).

## A sprite is a text file

```
scale: 12
outline: #1a1c2c
mirror-x: even        # rows below are the LEFT half; width doubles
fps: 4

palette:
  . = transparent
  L = #a7f070
  G = #38b764
  D = #257953
  W = #f4f4f4
  K = #1a1c2c

frame: idle_0
........
.....LLG
....LLGG
...LGGGG
..LGGGGG
..GGWKGG
.GGGWKGG
.GGGGGGG
.GGGGGGG
.GDDDDDD
..DDDDDD
........
---
frame: idle_1
(second frame...)
```

- Palette keys are any single non-space character; `.` and space are always
  transparent. Colors: `#rgb`, `#rrggbb`, `#rrggbbaa`, `transparent`.
- Frames are separated by `---` or `frame: name` lines.
- `outline:` draws an automatic 1px outline around opaque pixels.
- `mirror-x:` (`even` or `odd`) mirrors the left half — draw half a symmetric
  sprite.

## Commands

```
pixelart render  spec.txt -o out.png [--frame N|name] [--all] [--scale S]
pixelart sheet   spec.txt -o sheet.png [--columns C] [--padding P]
pixelart gif     spec.txt -o anim.gif [--fps F] [--scale S] [--background #hex]
pixelart preview image.png [--scale S]   # PNG -> text grid + legend
pixelart palettes [name]                 # gameboy, pico8, sweetie16, nes
```

`render` and `sheet` also emit an upscaled `*_preview.png` on a checkerboard
background so you (or an agent) can eyeball transparency and silhouette.
`preview` goes the other way: turn any small PNG back into an editable grid.
GIF colors are palettized exactly, never approximated.

Example specs live in [`examples/`](examples/).

## Use with Claude Code

Drop this repo (or clone it) into `~/.claude/skills/pixel-art/` — `SKILL.md`
teaches the agent the authoring workflow: write spec, render, *look at* the
preview, iterate.
