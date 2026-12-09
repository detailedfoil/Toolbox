"""Colours and fonts for the overlay. Add a theme here and it appears in the settings list."""
import os

THEMES = {
    "Easy on the eyes": {
        "bg": "#f6f0e2", "text": "#26221c", "muted": "#776b5b", "line": "#e2d6bf", "card": "#fffaf0",
        "band": "#eee4cf", "head": "#f1e8d5", "zebra": "#fbf5e8", "accent": "#7a5a2e", "accent_soft": "#efe1c6",
        "select": "#f3dfb5", "chip": "#fffaf0", "veil": (246, 240, 226, 165),
    },
    "White": {
        "bg": "#ffffff", "text": "#111418", "muted": "#5d6673", "line": "#dfe3e8", "card": "#ffffff",
        "band": "#f3f5f7", "head": "#f3f5f7", "zebra": "#f9fafb", "accent": "#1f5fbf", "accent_soft": "#e4edfb",
        "select": "#dfeafc", "chip": "#ffffff", "veil": (255, 255, 255, 170),
    },
    "Blue grey": {
        "bg": "#e7edf2", "text": "#14263a", "muted": "#566a7e", "line": "#cdd8e2", "card": "#f8fafc",
        "band": "#dbe4ec", "head": "#e3eaf0", "zebra": "#f0f4f7", "accent": "#2a5d8f", "accent_soft": "#d6e3ef",
        "select": "#cfe0f1", "chip": "#f8fafc", "veil": (231, 237, 242, 170),
    },
    "High contrast": {
        "bg": "#ffffff", "text": "#000000", "muted": "#2e2e2e", "line": "#8a8a8a", "card": "#ffffff",
        "band": "#ececec", "head": "#e6e6e6", "zebra": "#f5f5f5", "accent": "#0040a0", "accent_soft": "#dce6f7",
        "select": "#cfe0ff", "chip": "#ffffff", "veil": (255, 255, 255, 190),
    },
}
DEFAULT_THEME = "Easy on the eyes"

# Messages keep the same meaning in every theme.
TONES = {
    "danger": {"bg": "#fde8e6", "text": "#9b1c1c", "line": "#f2bdb8", "bar": "#d6342b"},
    "warning": {"bg": "#fff1d6", "text": "#7a4b00", "line": "#f0d29a", "bar": "#e09a12"},
    "info": {"bg": "#e5f0fb", "text": "#1d4f86", "line": "#bcd6f0", "bar": "#2f74c0"},
}

WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
LINUX = "/usr/share/fonts/truetype/"

# (regular, bold) font files by name. The first that exists is used.
UI_FONTS = {
    "Arial": [("arial.ttf", "arialbd.ttf"), (LINUX + "liberation/LiberationSans-Regular.ttf",
                                             LINUX + "liberation/LiberationSans-Bold.ttf")],
    "Segoe UI": [("segoeui.ttf", "segoeuib.ttf")],
    "Verdana": [("verdana.ttf", "verdanab.ttf"), (LINUX + "dejavu/DejaVuSans.ttf", LINUX + "dejavu/DejaVuSans-Bold.ttf")],
    "Tahoma": [("tahoma.ttf", "tahomabd.ttf")],
    "Calibri": [("calibri.ttf", "calibrib.ttf")],
}
DEFAULT_UI_FONT = "Arial"
# Codes and references use a typewriter font where 0 and O look different.
MONO_FONTS = [("consola.ttf", "consolab.ttf"),
              (LINUX + "jetbrains-mono/JetBrainsMono-Regular.ttf", LINUX + "jetbrains-mono/JetBrainsMono-Bold.ttf"),
              (LINUX + "dejavu/DejaVuSansMono.ttf", LINUX + "dejavu/DejaVuSansMono-Bold.ttf"),
              ("cour.ttf", "courbd.ttf")]


def _resolve(pairs):
    for reg, bold in pairs:
        r = reg if os.path.isabs(reg) else os.path.join(WIN_FONTS, reg)
        b = bold if os.path.isabs(bold) else os.path.join(WIN_FONTS, bold)
        if os.path.exists(r):
            return r, (b if os.path.exists(b) else r)
    return None


def ui_font_files(name):
    found = _resolve(UI_FONTS.get(name, [])) or _resolve(UI_FONTS[DEFAULT_UI_FONT])
    if found:
        return found
    for pairs in UI_FONTS.values():
        found = _resolve(pairs)
        if found:
            return found
    raise RuntimeError("No usable font found")


def mono_font_files():
    return _resolve(MONO_FONTS) or ui_font_files(DEFAULT_UI_FONT)


def available_ui_fonts():
    return [n for n, pairs in UI_FONTS.items() if _resolve(pairs)]


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

