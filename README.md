# Kali Swiss Army Knife

A GUI toolbox for the Kali Linux toolset: every Kali tool on your
machine, organized by category, searchable, and launchable in one
click — instead of buried in menus or memorized command names.

Built as part of [Trinity Linux](https://github.com/fixxxxer101/Trinity-Linux),
but not locked to it. It runs on any Kali install. If Kali were easier
to use, people could make better things for themselves — this is a
step in that direction.

## What it does

- Reads a catalog of the Kali tools installed on **your** machine
- Browses them by category (54 categories, 231 tools on the reference
  system) with a live search across names and descriptions
- Clicking a tool opens its **use panel**: the exact command, an
  arguments field, and buttons to run it, show its own `--help`, or
  read its man page
- Terminal tools run **inside the window**, in the built-in console —
  live output, a Stop button, and an input line for interactive tools.
  No separate terminal ever opens. Graphical tools launch as their
  own window

## Install

Needs Python 3 and PySide6:

```
pip install --user PySide6-Essentials
```

Then build the catalog from your own machine's desktop files:

```
python3 make_catalog.py
```

That writes `catalog.json` beside the app. Run it again whenever you
install or remove Kali tools.

## Run

```
python3 swiss_army_knife.py
```

A ready-made desktop entry (`kali-swiss-army-knife.desktop`) is
included; adjust its paths to where you put the folder.

Headless self-check (no display needed):

```
python3 swiss_army_knife.py --check
```

## Files

- `swiss_army_knife.py` — the app
- `make_catalog.py` — builds `catalog.json` from your system
- `catalog.json` — the tool catalog (a reference copy is bundled;
  regenerate it on your own machine)
- `VERSION` — the version, single source of truth (shown in the
  window title)
- `kali-swiss-army-knife.desktop` — desktop launcher template

## License

MIT — see `LICENSE`. Use it, fork it, make it better.
