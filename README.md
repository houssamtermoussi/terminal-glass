<p align="center">
  <img src="data/glass-bash.svg" alt="Terminal Glass" width="128">
</p>

# Terminal Glass

A glass theme for [Ptyxis](https://gitlab.gnome.org/chergert/ptyxis), the GNOME terminal. A small window sets the background transparency, from 0% (opaque) to 100% (the desktop behind shows through completely).

The first launch saves the current Ptyxis profile. **Restore** puts back the palette, opacity, and interface style from before.

## Requirements

- Ptyxis
- Python 3
- PyGObject, GTK 4, and libadwaita

On Debian or Ubuntu:

```bash
sudo apt install ptyxis python3-gi gir1.2-gtk-4.0 gir1.2-adw-1
```

## Usage

Open the transparency picker:

```bash
python3 glass_terminal.py
```

Apply a value without opening the window (0 = opaque, 100 = invisible):

```bash
python3 glass_terminal.py 35
```

See the current setting, or go back to the previous theme:

```bash
python3 glass_terminal.py --status
python3 glass_terminal.py --reset
```

The first launch also installs:

- a **Terminal Glass** launcher in the application menu
- the `glass-bash` icon in `~/.local/share/icons`
- the `glass-terminal` command in `~/.local/bin`, if that folder already exists

## What changes

| Item | Location |
| --- | --- |
| `glass` palette | `~/.local/share/org.gnome.Ptyxis/palettes/glass.palette` |
| Default Ptyxis profile | opacity and palette, via GSettings |
| Interface style | switched to dark when the theme is applied |
| Original backup | `~/.config/glass-bash/state.json` |

Theme colors live in [`palettes/glass.palette`](palettes/glass.palette).
