"""Colours, fonts, icons and small widgets shared by the NiSH Player windows."""
import math
import sys

import customtkinter as ctk

# ---------- colours ----------
# Every colour has a job and a (dark, light) pair. set_mode() switches all of them (and the copies
# other modules made with "from theme import *").
# The colours the design canvas defines come from design/colors.css (run tools/sync_colors.py after
# the canvas changes; tests/test_colors.py fails if this block is out of date).
# >>> generated from design/colors.css by tools/sync_colors.py - do not edit by hand
CANVAS_COLORS = {
    "BG": ("#111316", "#f3f4f6"),            # --bg
    "HEADER": ("#16191d", "#ffffff"),        # --header
    "PANEL": ("#15181c", "#ffffff"),         # --panel
    "CARD": ("#15181c", "#ffffff"),          # --panel
    "LANE_BG": ("#171a1f", "#fafbfc"),       # --lane
    "WAVE": ("#15181c", "#f1f3f6"),          # --wave
    "DECK": ("#15181c", "#eceef2"),          # --deck
    "POPOVER": ("#1a1d22", "#ffffff"),       # --popover
    "FIELD": ("#0f1114", "#ffffff"),         # --field
    "BTN": ("#1c2025", "#f1f3f6"),           # --button
    "SEPARATOR": ("#262b31", "#e6e9ee"),     # --separator
    "SELECTED": ("#1a2030", "#edf1ff"),      # --selected
    "CHIP": ("#2a2e34", "#eceef2"),          # --chip
    "BORDER": ("#23272d", "#e1e4ea"),        # --border
    "BORDER2": ("#2c3138", "#d2d7df"),       # --border-strong
    "BORDER_POP": ("#343a42", "#cdd3dc"),    # --border-popover
    "CONTROL": ("#4a515b", "#a0a8b4"),       # --control
    "TEXT": ("#eef0f3", "#14171c"),          # --text
    "TEXT2": ("#d6d9de", "#2a2f37"),         # --text-2
    "SOFT": ("#b9bec6", "#454d58"),          # --soft
    "MUTED": ("#8a919b", "#5b6370"),         # --muted
    "DIM": ("#818891", "#656d79"),           # --dim
    "ACCENT": ("#7c9cff", "#3d5fd9"),        # --accent
    "ACCENT_TXT": ("#0f1114", "#ffffff"),    # --on-accent
    "ACCENT_SOFT": ("#9fb4ff", "#3350c2"),   # --accent-text
    "ACCENT_TINT": ("#1d2333", "#eaeeff"),   # --accent-tint
    "ACCENT_BAND": ("#26365a", "#d7e0ff"),   # --accent-band
    "ACCENT_TRACK": ("#2c3550", "#d6defa"),  # --accent-track
    "ACCENT_STRONG": ("#c8d4ff", "#2741a8"), # --accent-strong
    "WARN": ("#e8c45a", "#d28208"),          # --warn
    "WARN_KNOB": ("#eef0f3", "#d28208"),     # --warn-knob
    "WARN_TRACK": ("#e8c45a", "#f3c27a"),    # --warn-track
    "LAMP": ("#ffd25a", "#ffb21e"),          # --lamp
    "GREEN": ("#5fd0a4", "#1f9a6d"),         # --green
    "GREEN_TXT": ("#9fe3c6", "#126b4b"),     # --green-text
    "GREEN_BG": ("#14211c", "#e9f7f0"),      # --green-bg
    "GREEN_BORDER": ("#2f6b55", "#93d5b8"),  # --green-line
    "RED": ("#ff4d4d", "#d92b2b"),           # --red
    "RED_TXT": ("#ff8a8a", "#b02222"),       # --red-text
    "RED_BG": ("#3a1c1c", "#fde6e6"),        # --red-bg
    "RED_BORDER": ("#6b2a2a", "#eba3a3"),    # --red-line
    "CLIP_OFF": ("#4a2a2a", "#f1d4d4"),      # --red-off
    "AMBER": ("#e8c45a", "#8a5d00"),         # --amber
    "AMBER_TXT": ("#f0d68a", "#6e4a00"),     # --amber-text
    "AMBER_BG": ("#2a2414", "#fff6dc"),      # --amber-bg-2
    "AMBER_BORDER": ("#6b5520", "#e2c470"),  # --amber-line
    "AMBER_BADGE": ("#3a3220", "#fbefcb"),   # --amber-bg
}
CANVAS_TRACKS = [   # (strong, soft) per lane, as (dark, light): --track-N, --track-N-soft
    (("#c3a6ff", "#7b4fd6"), ("#443d61", "#dacdf7")),
    (("#f2a65a", "#cf7a20"), ("#5a4430", "#f5d8b8")),
    (("#5fd0a4", "#1f9a6d"), ("#2c5246", "#bfe6d6")),
    (("#e07bb8", "#c24d8c"), ("#55344a", "#e79bc3")),
    (("#c4b46a", "#dec334"), ("#4d4831", "#e8e0a5")),
    (("#8fc3e0", "#2f88b8"), ("#344a57", "#c4e1f0")),
]
# <<< end of generated colours
APP_COLORS = {   # colours the canvas doesn't define: hover and pressed states, switch and fader parts
    "BTN_HOVER": ("#252a31", "#e8ebf0"),   # the canvas's --button-hover is #232830 in dark; kept as shipped
    "THUMB": ("#2a2f36", "#eceef2"),
    "SELECTED_WAVE": ("#171c26", "#f5f7ff"),
    "DROP_HOT": ("#182033", "#eef2ff"),
    "RANGE_IDLE": ("#22272f", "#e9ecf0"),
    "CONTROL2": ("#3a414a", "#c3c9d2"),
    "SWITCH_OFF": ("#3a3f47", "#c9cfd8"),
    "SWITCH_KNOB": ("#e6e8eb", "#ffffff"),
    "GRIP": ("#5a616b", "#9aa2ad"),
    "BTN_TXT": ("#a8aeb7", "#454d58"),
    "ACCENT_HOVER": ("#94afff", "#2f4fc7"),
    "ACCENT_TINT_HOVER": ("#232b40", "#dfe6ff"),
    "ACCENT_SEL": ("#33405e", "#d3ddff"),
    "ACCENT_SEL_HOVER": ("#3c4b6e", "#c4d1fb"),
    "CHIP_ACCENT": ("#222a40", "#e3e9ff"),
    "CHIP_ACCENT_TXT": ("#b8c7ff", "#2e49b0"),
    "BAND_ON": ("#2a3a60", "#c9d6ff"),
    "BAND_OFF": ("#2a2f37", "#dfe2e8"),
    "PLAYHEAD": ("#ffffff", "#14171c"),
    "SLOT": ("#0f1114", "#e1e4ea"),
    "FADER_CAP": ("#e6e8eb", "#ffffff"),
    "FADER_CAP_EDGE": ("#9aa0a8", "#8a929e"),
    "FADER_CAP_MARK": ("#0f1114", "#14171c"),
    # the one action that matters (Play, Export, Split song): the accent in Dark and Light, JAMM orange in Lux
    "ACTION": ("#7c9cff", "#3d5fd9"),
    "ACTION_HOVER": ("#94afff", "#2f4fc7"),
    "ACTION_STRONG": ("#c8d4ff", "#2741a8"),
    "ACTION_TXT": ("#0f1114", "#ffffff"),
}
PALETTE = {**CANVAS_COLORS, **APP_COLORS}
GROUPS = {   # colours that come in sets
    "MUTE_ON": (("#4a2626", "#fde6e6"), ("#e07b7b", "#d96060"), ("#ffb3b3", "#a12a2a")),
    "SOLO_ON": (("#4a3f1c", "#fff0c4"), ("#e8c45a", "#c99a1a"), ("#ffe08a", "#6e4a00")),
}
TRACK_PAIRS = CANVAS_TRACKS + [   # more lanes than the canvas shows: (strong, soft) as (dark, light)
    (("#a6d46a", "#5d8f1f"), ("#3b4a2a", "#d9ebc1")),
    (("#e08a7b", "#c65a47"), ("#553530", "#f5cfc8")),
]
# Lux: the JAMM Lux design system (ink ground, warm white text, peach = selected, orange = act).
# Built on the dark palette; only these colours differ. Test version, not on the design canvas's
# colour system yet.
LUX = {
    "BG": "#0d0d0d", "HEADER": "#0d0d0d", "PANEL": "#141414", "CARD": "#1a1a1a", "LANE_BG": "#1a1a1a",
    "WAVE": "#1a1a1a", "DECK": "#1a1a1a", "POPOVER": "#1a1a1a", "FIELD": "#0d0d0d", "BTN": "#262626",
    "SEPARATOR": "#2b2a29", "SELECTED": "#221c18", "CHIP": "#262626", "BORDER": "#262626",
    "BORDER2": "#353433", "BORDER_POP": "#3a3938", "CONTROL": "#6c6b6a",
    "TEXT": "#faf8f6", "TEXT2": "#d9d7d5", "SOFT": "#c6c4c3", "MUTED": "#b3b2b0", "DIM": "#9e9c9b",
    "ACCENT": "#ffd2b4", "ACCENT_TXT": "#0d0d0d", "ACCENT_SOFT": "#ffd2b4", "ACCENT_TINT": "#2a221d",
    "ACCENT_BAND": "#3d3029", "ACCENT_TRACK": "#3a2f28", "ACCENT_STRONG": "#ffe6d4",
    "WARN": "#8fb0ff", "WARN_KNOB": "#faf8f6", "WARN_TRACK": "#8fb0ff", "LAMP": "#fe8b48",
    "RED": "#ff7a7a", "RED_TXT": "#ff9a9a", "RED_BG": "#3a1f1f", "RED_BORDER": "#6b3030",
    "BTN_HOVER": "#333231", "THUMB": "#2e2e2d", "SELECTED_WAVE": "#221c18", "DROP_HOT": "#2a221d",
    "RANGE_IDLE": "#262626", "CONTROL2": "#4a4948", "SWITCH_OFF": "#3a3938", "SWITCH_KNOB": "#faf8f6",
    "GRIP": "#6c6b6a", "BTN_TXT": "#c6c4c3", "ACCENT_HOVER": "#ffe0ca", "ACCENT_TINT_HOVER": "#33291f",
    "ACCENT_SEL": "#4a3a30", "ACCENT_SEL_HOVER": "#574438", "CHIP_ACCENT": "#2a221d",
    "CHIP_ACCENT_TXT": "#ffd2b4", "BAND_ON": "#3d3029", "BAND_OFF": "#2b2a29", "PLAYHEAD": "#fe8b48",
    "SLOT": "#0d0d0d", "FADER_CAP": "#faf8f6", "FADER_CAP_EDGE": "#9e9c9b", "FADER_CAP_MARK": "#0d0d0d",
    "ACTION": "#fe8b48", "ACTION_HOVER": "#ff9c60", "ACTION_STRONG": "#e8763a", "ACTION_TXT": "#0d0d0d",
}
LUX_GROUPS = {   # (fill, border, text)
    "MUTE_ON": ("#0d0d0d", "#faf8f6", "#faf8f6"),
    "SOLO_ON": ("#ffd2b4", "#ffd2b4", "#0d0d0d"),
}
LUX_TRACKS = [   # (strong, soft): quiet, warm hues
    ("#ffd2b4", "#4a3a30"), ("#8fb0ff", "#2e3650"), ("#ff9a8a", "#4d2e2a"), ("#e6c79c", "#463b2c"),
    ("#b8c7a0", "#383e30"), ("#cfc8c0", "#3d3a37"), ("#c9b6e4", "#3b3445"), ("#f0b58a", "#4a3526"),
]
MODES = ("dark", "light", "lux")
MODE = "dark"


def _values(mode):
    i = 1 if mode == "light" else 0
    v = {k: pair[i] for k, pair in PALETTE.items()}
    v.update({k: tuple(c[i] for c in cols) for k, cols in GROUPS.items()})
    v["TRACK_COLORS"] = [(s[i], d[i]) for s, d in TRACK_PAIRS]
    if mode == "lux":
        v.update(LUX)
        v.update(LUX_GROUPS)
        v["TRACK_COLORS"] = list(LUX_TRACKS)
    return v


def is_light():
    return MODE == "light"


def set_mode(mode):
    """Switch every colour to the dark, light or Lux palette (also in modules that copied the names)."""
    global MODE
    MODE = mode if mode in MODES else "dark"
    vals = _values(MODE)
    g = globals()
    g.update(vals)
    for mod in list(sys.modules.values()):
        # Modules that did `from theme import *` hold their own copies of the names; refresh them too.
        if mod is not None and getattr(mod, "font", None) is font and mod.__name__ != __name__:
            for k, v in vals.items():
                if hasattr(mod, k):
                    setattr(mod, k, v)
    try:
        ctk.set_appearance_mode("light" if MODE == "light" else "dark")
    except Exception:
        pass


globals().update(_values("dark"))
HEAD_W = 300   # width of the track header column
UI = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
MONO = "Consolas" if sys.platform == "win32" else "DejaVu Sans Mono"


_LUX_FAMILY = {}


def _lux_family(display):
    """Lux type: Manrope/Urbanist when installed, else Windows' Segoe UI Variable (Windows 11), else Segoe UI."""
    key = "display" if display else "text"
    if key not in _LUX_FAMILY:
        try:
            import tkinter.font as tkfont
            have = set(tkfont.families())
        except Exception:
            have = set()
        wish = (["Urbanist", "Manrope", "Segoe UI Variable Display"] if display
                else ["Manrope", "Segoe UI Variable Text"])
        _LUX_FAMILY[key] = next((f for f in wish if f in have), UI)
    return _LUX_FAMILY[key]


def _first_family(wish, fallback):
    try:
        import tkinter.font as tkfont
        have = set(tkfont.families())
    except Exception:
        have = set()
    return next((f for f in wish if f in have), fallback)


def lux_display_family():
    """Lux: the song name and screen titles (Urbanist when installed)."""
    return _lux_family(True)


def lux_numeral_family():
    """Lux: light numerals for the big figures (times, speed, pitch)."""
    if "num" not in _LUX_FAMILY:
        _LUX_FAMILY["num"] = _first_family(
            ["Urbanist Light", "Urbanist", "Segoe UI Variable Display Light", "Segoe UI Light"], UI)
    return _LUX_FAMILY["num"]


LUX_WAVE = ("#faf8f6", "#4a4948")


def place_px(widget, x, y, **kw):
    """place() at screen pixels. CustomTkinter widgets scale place() positions by the Windows display
    scaling (125 %, 150 %), which put hints, toasts and popovers in the wrong spot, even outside the
    window: hand them unscaled positions. Plain Tk widgets take pixels as they are."""
    if isinstance(widget, ctk.CTkBaseClass):
        k = ctk.ScalingTracker.get_widget_scaling(widget)
        x, y = x / k, y / k
    widget.place(x=x, y=y, **kw)


def lux_polish(top, radius=24):
    """Lux: give a popover or dialog the JAMM Lux shapes after it is built: round corners (24 on the
    popover, 16 on its boxes, 12 on fields), pill buttons, peach uppercase section labels, bigger title."""
    if MODE != "lux":
        return
    try:
        if isinstance(top, ctk.CTkFrame):
            top.configure(corner_radius=radius)
    except Exception:
        pass

    def walk(w):
        for c in w.winfo_children():
            try:
                if isinstance(c, ctk.CTkSegmentedButton):
                    c.configure(corner_radius=max(12, c.cget("height") // 2))
                    continue
                if isinstance(c, ctk.CTkEntry):
                    c.configure(corner_radius=12, border_color=CONTROL)
                elif isinstance(c, ctk.CTkButton):
                    h = int(c.cget("height"))
                    if h >= 24:
                        c.configure(corner_radius=h // 2)
                elif isinstance(c, ctk.CTkFrame) and int(c.cget("border_width")) > 0:
                    c.configure(corner_radius=max(int(c.cget("corner_radius")), 16))
                elif isinstance(c, ctk.CTkLabel):
                    t = c.cget("text")
                    if isinstance(t, str) and len(t) > 2 and t.isupper() and c.cget("text_color") == MUTED:
                        c.configure(text_color=ACCENT_SOFT, font=font(11, "bold"))
            except Exception:
                pass
            walk(c)
    walk(top)   # Lux waveforms: played warm white, the rest faint


def font(size=13, weight="normal", mono=False):
    if MODE == "lux" and not mono:
        return ctk.CTkFont(family=_lux_family(size >= 20), size=size, weight=weight)
    return ctk.CTkFont(family=MONO if mono else UI, size=size, weight=weight)


def fmt_time(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def cents_text(c, decimals=0):
    if decimals and abs(c) >= 0.05:
        return f"{c:+.{decimals}f} ct".replace("-", "−")
    r = int(math.floor(abs(c) + 0.5)) * (1 if c >= 0 else -1)
    return f"{r:+d} ct".replace("-", "−") if r else "0 ct"


def blend(c1, c2, t):
    """Mix two #rrggbb colours (t=0 -> c1, t=1 -> c2)."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


# Master fader law: the scale marks sit at equal steps, like the design.
FADER_POINTS = [(0.0, -60.0), (0.2, -24.0), (0.4, -12.0), (0.6, -6.0), (0.8, 0.0), (1.0, 6.0)]


def fader_db(pos):
    if pos <= 0.001:
        return -math.inf
    for (p0, d0), (p1, d1) in zip(FADER_POINTS, FADER_POINTS[1:]):
        if pos <= p1:
            return d0 + (d1 - d0) * (pos - p0) / (p1 - p0)
    return 6.0


def db_pos(db):
    if db <= -60:
        return 0.0
    for (p0, d0), (p1, d1) in zip(FADER_POINTS, FADER_POINTS[1:]):
        if db <= d1:
            return p0 + (p1 - p0) * (db - d0) / (d1 - d0)
    return 1.0


# ---------- icons (drawn, so they look the same on every PC) ----------
_ICONS = {}


def icon(name, color, size=16):
    key = (name, color, size, MODE)
    if key in _ICONS:
        return _ICONS[key]
    from PIL import Image, ImageDraw
    S = size * 4
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = max(4, S // 9)  # stroke width
    if name == "play":
        d.polygon([(S * .28, S * .16), (S * .28, S * .84), (S * .86, S * .5)], fill=color)
    elif name == "pause":
        d.rounded_rectangle([S * .24, S * .18, S * .42, S * .82], radius=S * .04, fill=color)
        d.rounded_rectangle([S * .58, S * .18, S * .76, S * .82], radius=S * .04, fill=color)
    elif name == "back":
        d.rectangle([S * .2, S * .2, S * .2 + w, S * .8], fill=color)
        d.polygon([(S * .8, S * .2), (S * .8, S * .8), (S * .32, S * .5)], fill=color)
    elif name == "loop":
        d.arc([S * .16, S * .2, S * .84, S * .8], -140, 160, fill=color, width=w)     # arrow at the top left
        d.polygon([(S * .4, S * .06), (S * .14, S * .27), (S * .44, S * .38)], fill=color)
    elif name == "export":
        d.line([(S * .5, S * .12), (S * .5, S * .62)], fill=color, width=w)
        d.polygon([(S * .26, S * .44), (S * .74, S * .44), (S * .5, S * .72)], fill=color)
        d.line([(S * .16, S * .86), (S * .84, S * .86)], fill=color, width=w)
    elif name == "check":
        d.line([(S * .16, S * .52), (S * .4, S * .76), (S * .86, S * .26)], fill=color, width=w + 2,
               joint="curve")
    elif name == "compact":       # two lines with arrows squeezing in (as in the design)
        u = S / 24
        for a, b in (((4, 9), (20, 9)), ((4, 15), (20, 15))):
            d.line([(a[0] * u, a[1] * u), (b[0] * u, b[1] * u)], fill=color, width=w)
        d.line([(9 * u, 4 * u), (12 * u, 7 * u), (15 * u, 4 * u)], fill=color, width=w, joint="curve")
        d.line([(9 * u, 20 * u), (12 * u, 17 * u), (15 * u, 20 * u)], fill=color, width=w, joint="curve")
    elif name == "close":
        d.line([(S * .24, S * .24), (S * .76, S * .76)], fill=color, width=w)
        d.line([(S * .76, S * .24), (S * .24, S * .76)], fill=color, width=w)
    elif name == "dot":
        d.ellipse([S * .2, S * .2, S * .8, S * .8], fill=color)
    elif name == "warn":
        d.polygon([(S * .5, S * .08), (S * .94, S * .88), (S * .06, S * .88)], outline=color, width=w)
        d.line([(S * .5, S * .36), (S * .5, S * .6)], fill=color, width=w)
        d.ellipse([S * .45, S * .68, S * .55, S * .78], fill=color)
    elif name.startswith("spin"):  # loading circle, 12 frames
        a = int(name[4:]) * 30
        d.arc([S * .12, S * .12, S * .88, S * .88], 0, 360,
              fill=(255, 255, 255, 40) if MODE == "dark" else (0, 0, 0, 34), width=w)
        d.arc([S * .12, S * .12, S * .88, S * .88], a, a + 100, fill=color, width=w)
    elif name == "grip":  # six dots
        r = S * .085
        for cx in (S * .36, S * .64):
            for cy in (S * .2, S * .5, S * .8):
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    elif name == "split":         # one line splitting into three (the Split… button)
        u = S / 24

        def curve(p0, p1, p2, p3, n=14):
            pts = []
            for i in range(n + 1):
                t = i / n
                x = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t * t * p2[0] + t ** 3 * p3[0]
                y = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t * t * p2[1] + t ** 3 * p3[1]
                pts.append((x * u, y * u))
            return pts
        d.line([(3 * u, 12 * u), (21 * u, 12 * u)], fill=color, width=w)
        d.line(curve((9, 12), (13, 12), (14, 5), (21, 5)), fill=color, width=w, joint="curve")
        d.line(curve((9, 12), (13, 12), (14, 19), (21, 19)), fill=color, width=w, joint="curve")
    elif name == "file":          # a document with a note on it
        u = S / 24
        d.line([(14 * u, 3 * u), (7 * u, 3 * u), (5 * u, 5 * u), (5 * u, 19 * u), (7 * u, 21 * u), (17 * u, 21 * u),
                (19 * u, 19 * u), (19 * u, 8 * u), (14 * u, 3 * u), (14 * u, 8 * u), (19 * u, 8 * u)],
               fill=color, width=w, joint="curve")
        d.line([(10 * u, 17.5 * u), (10 * u, 11.5 * u), (15 * u, 10.5 * u), (15 * u, 16.5 * u)], fill=color, width=w)
        d.ellipse([7.7 * u, 16.2 * u, 10.3 * u, 18.8 * u], fill=color)
        d.ellipse([12.7 * u, 15.2 * u, 15.3 * u, 17.8 * u], fill=color)
    elif name == "fork":          # tuning fork (on the Auto 440 switch knob)
        u = S / 24
        d.line([(8 * u, 2 * u), (8 * u, 9 * u)], fill=color, width=w + 1)
        d.line([(16 * u, 2 * u), (16 * u, 9 * u)], fill=color, width=w + 1)
        d.arc([8 * u, 5 * u, 16 * u, 13 * u], 0, 180, fill=color, width=w + 1)
        d.line([(12 * u, 13 * u), (12 * u, 22 * u)], fill=color, width=w + 1)
    elif name == "folder":
        u = S / 24
        d.line([(3 * u, 7 * u), (3 * u, 19 * u), (21 * u, 19 * u), (21 * u, 8.5 * u), (11.5 * u, 8.5 * u),
                (9.5 * u, 5.5 * u), (3 * u, 5.5 * u), (3 * u, 7 * u)], fill=color, width=w, joint="curve")
    elif name == "wave":          # waveform bars (like the logo)
        for x, h in ((4, 4), (8, 12), (12, 18), (16, 10), (20, 4)):
            d.line([(x * S / 24, (12 - h / 2) * S / 24), (x * S / 24, (12 + h / 2) * S / 24)], fill=color, width=w)
    elif name == "youtube":
        d.rounded_rectangle([S * .06, S * .2, S * .94, S * .8], radius=S * .18, outline=color, width=w)
        d.polygon([(S * .42, S * .36), (S * .42, S * .64), (S * .66, S * .5)], fill=color)
    elif name == "cog":
        cx = cy = S / 2
        for k in range(8):
            a = k * math.pi / 4
            d.line([(cx + math.cos(a) * S * .22, cy + math.sin(a) * S * .22),
                    (cx + math.cos(a) * S * .44, cy + math.sin(a) * S * .44)], fill=color, width=int(w * 1.6))
        d.ellipse([S * .2, S * .2, S * .8, S * .8], fill=color)
        d.ellipse([S * .38, S * .38, S * .62, S * .62], fill=(0, 0, 0, 0))
    elif name == "sun":
        cx = cy = S / 2
        d.ellipse([S * .32, S * .32, S * .68, S * .68], fill=color)
        for k in range(8):
            a = k * math.pi / 4
            d.line([(cx + math.cos(a) * S * .28, cy + math.sin(a) * S * .28),
                    (cx + math.cos(a) * S * .44, cy + math.sin(a) * S * .44)], fill=color, width=w)
    elif name == "moon":
        d.ellipse([S * .14, S * .14, S * .82, S * .82], fill=color)
        d.ellipse([S * .34, S * .04, S * .98, S * .66], fill=(0, 0, 0, 0))
    elif name == "more":  # three dots
        r = S * .075
        for cx in (.22, .5, .78):
            d.ellipse([S * cx - r, S * .5 - r, S * cx + r, S * .5 + r], fill=color)
    elif name == "plus":
        d.line([(S * .5, S * .18), (S * .5, S * .82)], fill=color, width=w)
        d.line([(S * .18, S * .5), (S * .82, S * .5)], fill=color, width=w)
    elif name == "chevron":  # small ▾
        d.line([(S * .22, S * .38), (S * .5, S * .66), (S * .78, S * .38)], fill=color, width=w + 2,
               joint="curve")
    elif name == "project":  # a page with a little waveform
        d.rounded_rectangle([S * .18, S * .08, S * .82, S * .92], radius=S * .1, outline=color, width=w)
        for x, h in ((.34, .12), (.44, .24), (.54, .16), (.64, .08)):
            d.line([(S * x, S * (.5 - h)), (S * x, S * (.5 + h))], fill=color, width=max(3, w - 2))
    img = img.resize((size * 2, size * 2), Image.LANCZOS)
    _ICONS[key] = ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))
    return _ICONS[key]


class ToolButton(ctk.CTkButton):
    def __init__(self, master, text, command=None, width=None, height=36, primary=False, **kw):
        lux = MODE == "lux"
        opts = dict(text=text, command=command, height=height, corner_radius=height // 2 if lux else 8,
                    font=font(13), fg_color=ACTION if primary else BTN,
                    hover_color=ACTION_HOVER if primary else BTN_HOVER,
                    text_color=ACTION_TXT if primary else TEXT2, border_width=0 if primary or lux else 1,
                    border_color=BORDER2)
        if width:
            opts["width"] = width
        if primary:
            opts["font"] = font(13, "bold")
        opts.update(kw)
        super().__init__(master, **opts)


class RoundButton(ctk.CTkButton):
    """A round button that stays as wide as it is tall. CTkButton keeps its corner radius free on
    both sides of the content, so a button with radius = half its size grows wider than tall (an
    oval or a stretched rounded square). Here only the border is kept free."""

    def _create_grid(self):
        super()._create_grid()
        free = self._apply_widget_scaling(max(self._border_width + 1, self._border_spacing))
        self.grid_columnconfigure(0, minsize=free)
        self.grid_columnconfigure(4, minsize=free)


# ---------------------------------------------------------------------------


_PHOTOS = {}


def photo(name, color, size=16):
    """An icon as a Tk PhotoImage (for drawing on a canvas)."""
    key = (name, color, size, MODE)
    if key not in _PHOTOS:
        from PIL import ImageTk
        img = icon(name, color, size)._light_image.resize((size, size))
        _PHOTOS[key] = ImageTk.PhotoImage(img)
    return _PHOTOS[key]


def striped(w, h, c1, c2, radius=8, step=6):
    """Diagonal stripes in a rounded rectangle (the YouTube 'always kept' original)."""
    key = ("stripes", w, h, c1, c2, radius, MODE)
    if key not in _PHOTOS:
        from PIL import Image, ImageDraw, ImageTk
        S = 3
        img = Image.new("RGBA", (w * S, h * S), c1)
        d = ImageDraw.Draw(img)
        for x in range(-h * S, w * S + h * S, step * 2 * S):
            d.polygon([(x, h * S), (x + step * S, h * S), (x + step * S + h * S, 0), (x + h * S, 0)], fill=c2)
        mask = Image.new("L", (w * S, h * S), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=radius * S, fill=255)
        img.putalpha(mask)
        _PHOTOS[key] = ImageTk.PhotoImage(img.resize((w, h)))
    return _PHOTOS[key]


def no_image(label):
    """CTkLabel keeps its old picture when given image=None; this really removes it."""
    label.configure(image=None)
    try:
        label._label.configure(image="")
    except Exception:
        pass


def place_px(widget, x, y, **kw):
    """place() at screen pixels. CustomTkinter widgets scale place() positions by the Windows display
    scaling (125 %, 150 %), which put hints, toasts and popovers in the wrong spot, even outside the
    window: hand them unscaled positions. Plain Tk widgets take pixels as they are."""
    if isinstance(widget, ctk.CTkBaseClass):
        k = ctk.ScalingTracker.get_widget_scaling(widget)
        x, y = x / k, y / k
    widget.place(x=x, y=y, **kw)


def fit_popover(frame, root, x, y):
    """Place a popover at (x, y) in the window (screen pixels), kept inside the window."""
    root.update_idletasks()

    def clamp(w, h):
        return (max(12, min(x, root.winfo_width() - w - 12)), max(12, min(y, root.winfo_height() - h - 12)))
    w = max(frame.winfo_reqwidth(), frame.winfo_width() if frame.winfo_ismapped() else 0)
    place_px(frame, *clamp(w, frame.winfo_reqheight()))
    frame.lift()
    root.update_idletasks()        # measured again once placed (the first measure can be too small)
    place_px(frame, *clamp(frame.winfo_width(), frame.winfo_height()))
