#!/usr/bin/env python3
"""Terminal Glass : thème verre pour le terminal Ptyxis de ce PC.

Lance la fenêtre pour choisir la transparence :

    python3 glass_terminal.py

Ou règle la transparence directement (0 = opaque, 100 = invisible) :

    python3 glass_terminal.py 35
    python3 glass_terminal.py --reset
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

APP_DIR = Path(__file__).resolve().parent
PALETTE_SOURCE = APP_DIR / "palettes" / "glass.palette"
ICON_SOURCE = APP_DIR / "data" / "glass-bash.svg"
ICON_PNG = APP_DIR / "data" / "glass-bash.png"
PALETTE_ID = "glass"
STATE_PATH = Path.home() / ".config" / "glass-bash" / "state.json"
PALETTE_DEST = (
    Path.home() / ".local" / "share" / "org.gnome.Ptyxis" / "palettes" / "glass.palette"
)
PROFILE_SCHEMA = "org.gnome.Ptyxis.Profile"
APP_SCHEMA = "org.gnome.Ptyxis"


class GlassError(RuntimeError):
    pass


def profile_path(uuid: str) -> str:
    return f"/org/gnome/Ptyxis/Profiles/{uuid}/"


def clamp_transparency(value: float) -> float:
    if value < 0 or value > 100:
        raise GlassError("La transparence doit être entre 0 et 100.")
    return float(value)


def opacity_from_transparency(transparency: float) -> float:
    return round(1.0 - (transparency / 100.0), 4)


def transparency_from_opacity(opacity: float) -> float:
    return round((1.0 - opacity) * 100.0, 1)


class PtyxisGlass:
    """Installe la palette verre et règle l'opacité du profil Ptyxis."""

    def __init__(self) -> None:
        try:
            self.settings = Gio.Settings.new(APP_SCHEMA)
        except GLib.Error as exc:
            raise GlassError(
                "Ptyxis n'est pas installé, ou ses réglages sont introuvables."
            ) from exc
        uuid = self.settings.get_string("default-profile-uuid")
        if not uuid:
            raise GlassError("Ptyxis n'a pas de profil par défaut.")
        self.uuid = uuid
        self.profile = self._profile(uuid)

    def _profile(self, uuid: str) -> Gio.Settings:
        return Gio.Settings.new_with_path(PROFILE_SCHEMA, profile_path(uuid))

    def current(self) -> dict:
        return {
            "palette": self.profile.get_string("palette"),
            "opacity": self.profile.get_double("opacity"),
            "interface_style": self.settings.get_string("interface-style"),
            "profile_uuid": self.uuid,
            "label": self.profile.get_string("label"),
        }

    def original(self) -> dict | None:
        if not STATE_PATH.exists():
            return None
        try:
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        original = data.get("original")
        if not isinstance(original, dict):
            return None
        return original

    def remember_original(self) -> None:
        if self.original() is not None:
            return
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = {"original": self.current()}
        STATE_PATH.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def install_palette(self) -> None:
        if not PALETTE_SOURCE.is_file():
            raise GlassError(f"Palette introuvable : {PALETTE_SOURCE}")
        PALETTE_DEST.parent.mkdir(parents=True, exist_ok=True)
        temporary = PALETTE_DEST.with_suffix(".palette.tmp")
        shutil.copyfile(PALETTE_SOURCE, temporary)
        temporary.replace(PALETTE_DEST)

    def apply(self, transparency: float, *, switch_theme: bool) -> dict:
        transparency = clamp_transparency(transparency)
        self.remember_original()
        if switch_theme or self.profile.get_string("palette") != PALETTE_ID:
            self.install_palette()
            self.profile.set_string("palette", PALETTE_ID)
            self.settings.set_string("interface-style", "dark")
        self.profile.set_double("opacity", opacity_from_transparency(transparency))
        Gio.Settings.sync()
        # Ptyxis recharge une palette nouvelle en arrière-plan. On réécrit
        # l'identifiant juste après, sinon la fenêtre déjà ouverte garde l'ancien thème.
        if switch_theme and ptyxis_is_running():
            self._repeat_palette_selection()
        return self.current()

    def _repeat_palette_selection(self) -> None:
        def select_again() -> bool:
            self.profile.set_string("palette", PALETTE_ID)
            Gio.Settings.sync()
            return GLib.SOURCE_REMOVE

        if GLib.MainContext.default().is_owner():
            GLib.timeout_add(450, select_again)
        else:
            time.sleep(0.45)
            select_again()

    def restore(self) -> dict:
        original = self.original()
        if original is None:
            raise GlassError("Aucun réglage précédent à restaurer.")
        uuid = original.get("profile_uuid") or self.uuid
        profile = self._profile(uuid)
        profile.set_string("palette", original["palette"])
        profile.set_double("opacity", float(original["opacity"]))
        self.settings.set_string("interface-style", original["interface_style"])
        Gio.Settings.sync()
        return original


def palette_color(section: str, key: str) -> str:
    key_file = GLib.KeyFile()
    key_file.load_from_file(str(PALETTE_SOURCE), GLib.KeyFileFlags.NONE)
    return key_file.get_string(section, key)


def install_launcher() -> None:
    if ICON_SOURCE.is_file():
        icon_dir = Path.home() / ".local/share/icons/hicolor/scalable/apps"
        icon_dir.mkdir(parents=True, exist_ok=True)
        icon_dest = icon_dir / "glass-bash.svg"
        if not icon_dest.exists() or icon_dest.read_bytes() != ICON_SOURCE.read_bytes():
            shutil.copyfile(ICON_SOURCE, icon_dest)

    for size in (48, 64, 128, 256, 512):
        sized = APP_DIR / "data" / "icons" / f"{size}x{size}" / "glass-bash.png"
        if not sized.is_file():
            continue
        dest_dir = Path.home() / ".local/share/icons/hicolor" / f"{size}x{size}" / "apps"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / "glass-bash.png"
        if not dest.exists() or dest.read_bytes() != sized.read_bytes():
            shutil.copyfile(sized, dest)

    icon_ref = ICON_PNG if ICON_PNG.is_file() else "glass-bash"
    apps_dir = Path.home() / ".local/share/applications"
    apps_dir.mkdir(parents=True, exist_ok=True)
    desktop = apps_dir / "app.glassbash.Terminal.desktop"
    script = APP_DIR / "glass_terminal.py"
    contents = f"""[Desktop Entry]
Name=Terminal Glass
Comment=Choisir la transparence du thème verre de Ptyxis
Exec={sys.executable} {script}
Icon={icon_ref}
Terminal=false
Type=Application
Categories=Utility;
StartupNotify=true
StartupWMClass=app.glassbash.Terminal
"""
    old_desktop = apps_dir / "glass-bash.desktop"
    if old_desktop.exists():
        old_desktop.unlink()
    if not desktop.exists() or desktop.read_text(encoding="utf-8") != contents:
        desktop.write_text(contents, encoding="utf-8")
        subprocess.run(
            ["update-desktop-database", str(apps_dir)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )

    bin_dir = Path.home() / ".local/bin"
    if bin_dir.is_dir():
        link = bin_dir / "glass-terminal"
        if not link.exists() or link.is_symlink():
            link.unlink(missing_ok=True)
            link.symlink_to(script)


def ptyxis_is_running() -> bool:
    try:
        completed = subprocess.run(
            ["pgrep", "-x", "ptyxis"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except FileNotFoundError:
        return False
    return completed.returncode == 0


def open_terminal() -> None:
    subprocess.Popen(
        ["ptyxis", "--new-window"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


class GlassWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, controller: PtyxisGlass) -> None:
        super().__init__(application=app, title="Terminal Glass")
        self.controller = controller
        self.live = False
        self._ready = False
        self._apply_source = 0
        self.set_default_size(480, 700)
        self.set_icon_name("glass-bash")

        current = controller.current()
        if current["palette"] == PALETTE_ID:
            initial = transparency_from_opacity(current["opacity"])
            self.live = True
        else:
            initial = 32.0

        header = Adw.HeaderBar()
        header.set_title_widget(
            Adw.WindowTitle(
                title="Terminal Glass",
                subtitle="Ptyxis · le bureau se voit à travers le fond",
            )
        )

        self.preview_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.preview_card.add_css_class("glass-card")
        self.preview_card.set_size_request(390, -1)
        self._build_preview()

        wallpaper = Gtk.Box()
        wallpaper.add_css_class("glass-wallpaper")
        overlay = Gtk.Overlay()
        overlay.set_child(wallpaper)
        overlay.add_overlay(self.preview_card)
        self.preview_card.set_halign(Gtk.Align.CENTER)
        self.preview_card.set_valign(Gtk.Align.CENTER)
        wallpaper.set_size_request(-1, 228)

        self.percent_label = Gtk.Label()
        self.percent_label.add_css_class("title-1")
        self.percent_label.set_xalign(0)

        self.detail_label = Gtk.Label()
        self.detail_label.add_css_class("dim-label")
        self.detail_label.set_xalign(0)
        self.detail_label.set_wrap(True)

        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.scale.set_hexpand(True)
        self.scale.set_draw_value(False)
        self.scale.set_margin_bottom(6)
        self.scale.set_value(initial)
        for mark, text in ((0, "0"), (50, "50"), (100, "100")):
            self.scale.add_mark(mark, Gtk.PositionType.BOTTOM, text)
        self.scale.connect("value-changed", self._on_transparency_changed)

        presets = Gtk.Box(spacing=8)
        presets.set_homogeneous(True)
        for label, value in (("Léger 15 %", 15), ("Verre 32 %", 32), ("Fort 55 %", 55)):
            button = Gtk.Button(label=label)
            button.connect("clicked", self._on_preset, value)
            presets.append(button)

        self.warning = Gtk.Label(label="Au-delà de 70 %, le texte devient difficile à lire.")
        self.warning.add_css_class("dim-label")
        self.warning.set_xalign(0)
        self.warning.set_wrap(True)

        self.status = Gtk.Label()
        self.status.set_xalign(0)
        self.status.set_wrap(True)
        self.status.add_css_class("caption")

        self.apply_button = Gtk.Button(label="Appliquer au terminal")
        self.apply_button.add_css_class("suggested-action")
        self.apply_button.connect("clicked", self._on_apply)

        self.restore_button = Gtk.Button(label="Restaurer")
        self.restore_button.connect("clicked", self._on_restore)

        self.open_button = Gtk.Button(label="Ouvrir le terminal")
        self.open_button.connect("clicked", self._on_open)

        actions = Gtk.Box(spacing=8)
        actions.set_homogeneous(True)
        actions.append(self.restore_button)
        actions.append(self.open_button)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        content.set_margin_top(16)
        content.set_margin_bottom(20)
        content.set_margin_start(16)
        content.set_margin_end(16)
        content.append(overlay)
        content.append(self.percent_label)
        content.append(self.detail_label)
        content.append(self.scale)
        content.append(presets)
        content.append(self.warning)
        content.append(self.status)
        content.append(self.apply_button)
        content.append(actions)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_child(content)
        scrolled.set_propagate_natural_height(True)
        self.toast_overlay = Adw.ToastOverlay()
        self.toast_overlay.set_child(scrolled)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)
        toolbar.set_content(self.toast_overlay)
        self.set_content(toolbar)

        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            self.css,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )
        self._ready = True
        self._refresh_preview(initial)
        self._refresh_status()

    def _build_preview(self) -> None:
        user = GLib.get_user_name()
        host = GLib.get_host_name().split(".")[0]
        fg = palette_color("Dark", "Foreground")
        cyan = palette_color("Dark", "Color6")
        green = palette_color("Dark", "Color2")
        blue = palette_color("Dark", "Color4")
        yellow = palette_color("Dark", "Color3")
        dim = palette_color("Dark", "Color8")

        dots = Gtk.Box(spacing=6)
        for css in ("dot-red", "dot-yellow", "dot-green"):
            dot = Gtk.Box()
            dot.add_css_class(css)
            dot.set_size_request(10, 10)
            dots.append(dot)
        title = Gtk.Label(label="ptyxis")
        title.add_css_class("caption")
        title.set_hexpand(True)
        title.set_xalign(0)
        top = Gtk.Box(spacing=8)
        top.append(dots)
        top.append(title)

        def line(markup: str) -> Gtk.Label:
            label = Gtk.Label()
            label.set_use_markup(True)
            label.set_xalign(0)
            label.set_markup(markup)
            return label

        prompt = line(
            f'<span font="monospace" foreground="{green}">{user}@{host}</span>'
            f'<span font="monospace" foreground="{dim}">:</span>'
            f'<span font="monospace" foreground="{blue}">~</span>'
            f'<span font="monospace" foreground="{fg}">$ </span>'
            f'<span font="monospace" foreground="{yellow}">ls</span>'
        )
        listing = line(
            f'<span font="monospace" foreground="{blue}">Documents</span>'
            f'<span font="monospace" foreground="{fg}">   </span>'
            f'<span font="monospace" foreground="{cyan}">glass-bash</span>'
            f'<span font="monospace" foreground="{fg}">   Images</span>'
        )
        self.preview_card.append(top)
        self.preview_card.append(prompt)
        self.preview_card.append(listing)

    def transparency(self) -> float:
        return round(self.scale.get_value(), 1)

    def _refresh_preview(self, transparency: float) -> None:
        opacity = opacity_from_transparency(transparency)
        background = palette_color("Dark", "Background")
        foreground = palette_color("Dark", "Foreground")
        self.css.load_from_string(
            f"""
            .glass-wallpaper {{
              background-image: linear-gradient(135deg, #1d4e89 0%, #0e7490 42%, #4338ca 100%);
              border-radius: 18px;
            }}
            .glass-card {{
              background-color: alpha({background}, {opacity});
              color: {foreground};
              border-radius: 14px;
              border: 1px solid alpha(white, 0.28);
              box-shadow: 0 10px 28px alpha(black, 0.28);
              padding: 16px 18px;
              margin: 22px;
            }}
            .dot-red, .dot-yellow, .dot-green {{
              border-radius: 999px;
              min-width: 10px;
              min-height: 10px;
            }}
            .dot-red {{ background: #ff6b8a; }}
            .dot-yellow {{ background: #f6d48a; }}
            .dot-green {{ background: #5eecc4; }}
            """
        )
        self.percent_label.set_text(f"{transparency:.0f} %")
        self.detail_label.set_text(
            "0 % garde le fond opaque. "
            "100 % laisse voir entièrement ce qu'il y a derrière."
        )
        self.warning.set_visible(transparency >= 70)

    def _refresh_status(self) -> None:
        current = self.controller.current()
        applied = current["palette"] == PALETTE_ID
        if applied:
            shown = transparency_from_opacity(current["opacity"])
            self.status.set_text(
                f"Ptyxis utilise le thème verre, à {shown:.0f} % de transparence. "
                "Le curseur met le terminal à jour tout de suite."
            )
        else:
            self.status.set_text(
                "L'aperçu suit le curseur. Ptyxis change quand tu appuies sur Appliquer."
            )
        self.restore_button.set_sensitive(self.controller.original() is not None)

    def _on_transparency_changed(self, _scale: Gtk.Scale) -> None:
        if not self._ready:
            return
        value = self.transparency()
        self._refresh_preview(value)
        if not self.live:
            self._refresh_status()
            return
        if self._apply_source:
            GLib.source_remove(self._apply_source)
        self._apply_source = GLib.timeout_add(140, self._apply_live)

    def _apply_live(self) -> bool:
        self._apply_source = 0
        try:
            self.controller.apply(self.transparency(), switch_theme=False)
        except GlassError as exc:
            self._toast(str(exc))
        self._refresh_status()
        return GLib.SOURCE_REMOVE

    def _on_preset(self, _button: Gtk.Button, value: int) -> None:
        self.scale.set_value(value)

    def _on_apply(self, _button: Gtk.Button) -> None:
        if self._apply_source:
            GLib.source_remove(self._apply_source)
            self._apply_source = 0
        try:
            self.controller.apply(self.transparency(), switch_theme=True)
        except GlassError as exc:
            self._toast(str(exc))
            return
        self.live = True
        self._refresh_status()
        self._toast("Thème verre appliqué. Ouvre un terminal pour le voir.")

    def _on_restore(self, _button: Gtk.Button) -> None:
        try:
            original = self.controller.restore()
        except GlassError as exc:
            self._toast(str(exc))
            return
        self.live = False
        self.scale.set_value(transparency_from_opacity(float(original["opacity"])))
        self._refresh_status()
        self._toast("Ancien thème restauré.")

    def _on_open(self, _button: Gtk.Button) -> None:
        if not self.live:
            self._on_apply(_button)
        open_terminal()

    def _toast(self, title: str) -> None:
        self.toast_overlay.add_toast(Adw.Toast(title=title, timeout=3))


class GlassApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id="app.glassbash.Terminal")
        self.controller: PtyxisGlass | None = None

    def do_activate(self) -> None:  # noqa: N802  (GObject virtual method)
        install_launcher()
        try:
            self.controller = PtyxisGlass()
        except GlassError as exc:
            print(exc, file=sys.stderr)
            self.quit()
            return
        window = GlassWindow(self, self.controller)
        window.present()


def print_status(controller: PtyxisGlass) -> None:
    current = controller.current()
    transparency = transparency_from_opacity(current["opacity"])
    print(f"Profil : {current['label'] or 'profil par défaut'}")
    print(f"Palette : {current['palette']}")
    print(f"Style : {current['interface_style']}")
    print(f"Transparence : {transparency:.0f} %")
    original = controller.original()
    if original is None:
        print("Réglage d'origine : pas encore enregistré")
    else:
        old = transparency_from_opacity(float(original["opacity"]))
        print(
            "Réglage d'origine : "
            f"palette {original['palette']}, transparence {old:.0f} %"
        )


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Applique un thème verre à Ptyxis et choisit sa transparence."
    )
    parser.add_argument(
        "transparence",
        nargs="?",
        type=float,
        help="Transparence de 0 (opaque) à 100 (invisible), sans ouvrir la fenêtre.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Restaure la palette et la transparence d'avant le thème verre.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Affiche le réglage actuel du terminal.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.reset or args.status or args.transparence is not None:
        try:
            controller = PtyxisGlass()
            if args.reset:
                original = controller.restore()
                print(
                    "Thème restauré : "
                    f"{original['palette']}, opacité {float(original['opacity']):.2f}."
                )
                return 0
            if args.transparence is not None:
                current = controller.apply(args.transparence, switch_theme=True)
                transparency = transparency_from_opacity(current["opacity"])
                print(f"Thème verre appliqué à {transparency:.0f} % de transparence.")
                return 0
            print_status(controller)
            return 0
        except GlassError as exc:
            print(exc, file=sys.stderr)
            return 1

    app = GlassApplication()
    return app.run([sys.argv[0]])


if __name__ == "__main__":
    raise SystemExit(main())
