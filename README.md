<p align="center">
  <img src="data/glass-bash.svg" alt="Terminal Glass" width="128">
</p>

# Terminal Glass

Thème verre pour [Ptyxis](https://gitlab.gnome.org/chergert/ptyxis), le terminal GNOME. Une petite fenêtre choisit la transparence du fond : de 0 % (opaque) à 100 % (on voit entièrement le bureau derrière).

Le premier lancement enregistre le profil Ptyxis actuel. **Restaurer** remet la palette, l’opacité et le style d’interface d’avant.

## Prérequis

- Ptyxis
- Python 3
- PyGObject, GTK 4 et libadwaita

Sur Debian ou Ubuntu :

```bash
sudo apt install ptyxis python3-gi gir1.2-gtk-4.0 gir1.2-adw-1
```

## Utilisation

Ouvrir le sélecteur de transparence :

```bash
python3 glass_terminal.py
```

Appliquer une valeur sans ouvrir la fenêtre (0 = opaque, 100 = invisible) :

```bash
python3 glass_terminal.py 35
```

Voir le réglage actuel, ou revenir au thème d’avant :

```bash
python3 glass_terminal.py --status
python3 glass_terminal.py --reset
```

Le premier lancement installe aussi :

- un lanceur **Terminal Glass** dans le menu des applications
- l’icône `glass-bash` dans `~/.local/share/icons`
- la commande `glass-terminal` dans `~/.local/bin`, si ce dossier existe déjà

## Ce qui est modifié

| Élément | Emplacement |
| --- | --- |
| Palette `glass` | `~/.local/share/org.gnome.Ptyxis/palettes/glass.palette` |
| Profil Ptyxis par défaut | opacité et palette, via GSettings |
| Style d’interface | passé en sombre à l’application du thème |
| Sauvegarde d’origine | `~/.config/glass-bash/state.json` |

Les couleurs du thème sont dans [`palettes/glass.palette`](palettes/glass.palette).
