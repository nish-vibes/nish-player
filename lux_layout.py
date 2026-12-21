"""The Lux main window (the JAMM Lux mockup on the design canvas, "JAMM Lux · Main window"):
a quiet header, the song in large type with its facts on a warm stage-light glow, the tracks as
rounded cards with the speed & pitch panel beside them, and the transport in one pill at the bottom.

Only used in the Lux theme; Dark and Light keep layout.py's window. It builds the same widgets
under the same names (speed_slider, play_btn, lanes_box, fader, ...), so everything else works as is.
"""
import re
import tkinter as tk

import customtkinter as ctk

import engine
import settings
import theme
from theme import *  # noqa: F401,F403
from widgets import ForkSwitch, MasterFader, TimeReadout, ctrl_reset, hover_hint

from lane import Lane


def num_font(size):
    """Light numerals (Urbanist Light / Segoe UI Light) for the big figures."""
    return ctk.CTkFont(family=theme.lux_numeral_family(), size=size)


def label(parent, text, **kw):
    """An uppercase peach label (JAMM Lux: wide-set, never clickable on its own)."""
    return ctk.CTkLabel(parent, text=text.upper(), font=font(11, "bold"), text_color=ACCENT_SOFT, **kw)


def lux_semis(semis):
    if not semis:
        return "0 st"
    return f"{'+' if semis > 0 else '−'}{abs(semis)} st"


def glow_image(w, h):
    """The hero's stage light: a soft orange glow from the top left fading into ink."""
    import numpy as np
    from PIL import Image, ImageTk
    sw, sh = max(2, w // 8), max(2, h // 8)
    x = (np.arange(sw)[None, :] / sw - 0.12) / 0.6
    y = (np.arange(sh)[:, None] / sh) / 1.4
    k = np.clip(1 - np.sqrt(x * x + y * y), 0, 1) ** 1.6 * 0.20

    def ease(t):                                    # 0 -> 1, smooth at both ends
        t = np.clip(t, 0, 1)
        return t * t * (3 - 2 * t)
    # no hard edges: the light fades out before the bottom and fades in from the left edge
    k = k * ease((1 - np.arange(sh)[:, None] / sh) / 0.45) * ease(np.arange(sw)[None, :] / sw / 0.05 + 0.15)
    bg = np.array([0x0d, 0x0d, 0x0d], float)
    glow = np.array([0xfe, 0x8b, 0x48], float)
    img = (bg + (glow - bg) * k[..., None]).astype("uint8")
    return ImageTk.PhotoImage(Image.fromarray(img, "RGB").resize((w, h), Image.BICUBIC))


class LuxLayoutMixin:
    """Lux layout (part of App)."""

    def _lux_short(self):
        """A short screen (1080p at 150 %: 720 points high): a lower song header and a tighter Speed &
        Pitch panel, so nothing has to be scrolled to."""
        r = self.root
        try:
            return r.winfo_screenheight() / ctk.ScalingTracker.get_window_scaling(r) < 820
        except Exception:
            return False

    def _build_ui_lux(self):
        self.root.configure(fg_color=BG)
        self._build_header_lux()
        main = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        main.grid(row=1, column=0, sticky="nsew", padx=32, pady=(0, 18))
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)
        self._build_hero(main)

        left = ctk.CTkFrame(main, fg_color="transparent")
        left.grid(row=1, column=0, sticky="nsew")
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)
        self._build_dropzone(left)
        self._build_tracks_lux(left)
        self._build_tune(main)
        # the master fader works as before but isn't shown: Lux has a master slider in the transport
        self._fader_home = ctk.CTkFrame(self.root, fg_color=BG)
        self.fader = MasterFader(self, self._fader_home)
        self._build_transport(main)

    # ----- header -----
    def _build_header_lux(self):
        bar = ctk.CTkFrame(self.root, fg_color=HEADER, corner_radius=0, height=72)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_columnconfigure(1, weight=1)
        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.grid(row=0, column=0, padx=32, pady=16, sticky="w")
        ctk.CTkLabel(left, text="NiSH", font=ctk.CTkFont(family=theme.lux_display_family(), size=20,
                                                         weight="bold"), text_color=TEXT).pack(side="left")
        ctk.CTkLabel(left, text=" Player", font=num_font(20), text_color=MUTED).pack(side="left")
        self.song_sep = ctk.CTkLabel(left, text="      ", font=font(13), text_color=MUTED)
        self.song_lbl = ctk.CTkLabel(left, text="", font=font(13), text_color=MUTED)
        self.status = ctk.CTkLabel(bar, text="", font=font(12), text_color=AMBER_TXT, justify="right")
        self.status.grid(row=0, column=1, sticky="e", padx=12)
        self._status_wrap = None

        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.grid(row=0, column=2, padx=32, pady=14, sticky="e")

        def quiet(parent, text, cmd, **kw):     # peach text, no fill (JAMM Lux "quiet" button)
            return ctk.CTkButton(parent, text=text, command=cmd, height=40, corner_radius=20,
                                 fg_color="transparent", hover_color=BTN_HOVER, text_color=ACCENT_SOFT,
                                 font=font(13, "bold"), **kw)
        openbox = ctk.CTkFrame(right, fg_color="transparent")
        openbox.pack(side="left")
        self.open_btn = quiet(openbox, "Open", self.open_dialog, width=64)
        self.open_btn.pack(side="left")
        self.recent_btn = ctk.CTkButton(openbox, text="", image=icon("chevron", ACCENT_SOFT, 12), width=28,
                                        height=40, corner_radius=14, fg_color="transparent",
                                        hover_color=BTN_HOVER, command=self.open_recent)
        self.recent_btn.pack(side="left")
        savebox = ctk.CTkFrame(right, fg_color="transparent")
        savebox.pack(side="left", padx=(4, 12))
        self.save_btn = quiet(savebox, "Save", lambda: self.save_project(), width=56)
        self.save_btn.pack(side="left")
        self.save_more_btn = ctk.CTkButton(savebox, text="", image=icon("chevron", ACCENT_SOFT, 12), width=28,
                                           height=40, corner_radius=14, fg_color="transparent",
                                           hover_color=BTN_HOVER, command=self.save_menu)
        self.save_more_btn.pack(side="left")
        hover_hint(self.save_more_btn, "Save as…  ·  Ctrl+Shift+S")
        self.split_btn = ctk.CTkButton(right, text="Import", image=icon("plus", TEXT, 14), compound="left",
                                       command=self.open_split, height=44, corner_radius=22, width=0,
                                       fg_color=BTN, hover_color=BTN_HOVER, text_color=TEXT,
                                       font=font(14, "bold"))
        self.split_btn.pack(side="left", padx=4)
        self.export_btn = ctk.CTkButton(right, text="Export", image=icon("export", TEXT, 15), compound="left",
                                        command=self.open_export, height=44, corner_radius=22, width=0,
                                        fg_color="transparent", hover_color=BTN_HOVER, text_color=TEXT,
                                        border_width=1, border_color=CONTROL, font=font(14, "bold"))
        self.export_btn.pack(side="left", padx=4)
        self.cog_btn = ctk.CTkButton(right, text="", image=icon("cog", TEXT2, 20), width=44, height=44,
                                     corner_radius=22, fg_color="transparent", hover_color=BTN_HOVER,
                                     command=self.open_settings)
        self.cog_btn.pack(side="left", padx=(8, 0))
        for b, tip in ((self.open_btn, "Open project  ·  Ctrl+O"), (self.save_btn, "Save project  ·  Ctrl+S"),
                       (self.split_btn, "Import a song from YouTube or your computer, and split it"),
                       (self.export_btn, "Export the mix or each track"), (self.cog_btn, "Settings and updates")):
            hover_hint(b, tip)
        self.settings_pop = None
        self._style_cog()
        ctk.CTkFrame(self.root, fg_color=SEPARATOR, height=1, corner_radius=0).grid(row=0, column=0, sticky="sew")
        for w in (bar, left, right):     # the window, or the song name or buttons beside it, changed size
            w.bind("<Configure>", lambda e: self._fit_status(bar, left, right), add="+")

    def _fit_status(self, bar, left, right):
        """A long notice in the header ("No audio output found …") goes onto two lines when the window is
        narrow (150 % scaling) instead of being cut off. The room comes from the header's width less its
        two sides, which the notice never changes, so this can't feed back on itself."""
        sc = self.ruler_scale()
        try:
            room = (bar.winfo_width() - left.winfo_reqwidth() - right.winfo_reqwidth()) / sc - 2 * 32 - 2 * 32 - 2 * 12
        except tk.TclError:
            return
        wrap = int(max(120, room))
        if wrap != self._status_wrap:
            self._status_wrap = wrap
            self.status.configure(wraplength=wrap)

    def _popup(self, items, x, y):
        """A small menu in Lux colours: items = [(label, command) | None for a line]."""
        m = tk.Menu(self.root, tearoff=0, bg=POPOVER, fg=TEXT, activebackground=BTN_HOVER, activeforeground=TEXT,
                    bd=0, font=(theme.UI, 10))
        for it in items:
            if it is None:
                m.add_separator()
            elif isinstance(it[1], list):
                sub_m = tk.Menu(m, tearoff=0, bg=POPOVER, fg=TEXT, activebackground=BTN_HOVER,
                                activeforeground=TEXT, bd=0, font=(theme.UI, 10))
                for lab, cmd in it[1]:
                    sub_m.add_command(label=lab, command=cmd)
                m.add_cascade(label=it[0], menu=sub_m)
            else:
                m.add_command(label=it[0], command=it[1])
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()
        return m

    def save_menu(self):
        b = self.save_btn
        self._popup([("Save  ·  Ctrl+S", lambda: self.save_project()),
                     ("Save as…  ·  Ctrl+Shift+S", lambda: self.save_project(save_as=True))],
                    b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    # ----- song header -----
    def _build_hero(self, parent):
        self._hero_h = 116 if self._lux_short() else 168
        c = self.hero = tk.Canvas(parent, height=round(self._hero_h * self.ruler_scale()), bg=BG,
                                  highlightthickness=0)
        c.grid(row=0, column=0, columnspan=2, sticky="ew", padx=(0, 0), pady=(0, 8))
        # stretch the canvas over the whole width (the glow starts at the window's edge)
        c.grid_configure(padx=(0, 0))
        self.hero_title = c        # (the old name: "is the Lux header there?")
        self._hero = {"kicker": "NO TRACKS YET", "title": "Drop a song to begin", "artist": "",
                      "Length": "–", "Key": "–"}
        self._hero_img = None
        c.bind("<Configure>", lambda e: self._draw_hero())

    def _draw_hero(self):
        c = self.hero
        try:
            w, h = c.winfo_width(), c.winfo_height()
        except tk.TclError:
            return
        if w < 50:
            return
        c.delete("all")
        try:
            self._hero_img = glow_image(w, h)
            c.create_image(0, 0, image=self._hero_img, anchor="nw")
        except Exception:
            pass
        v = self._hero
        disp = theme.lux_display_family()
        sc = self.ruler_scale()                         # Windows display scaling (the text grows by itself)
        k = h / 168                                     # (a lower header on short screens)
        big = 34 if k / sc > 0.9 else 28
        c.create_text(0, 44 * k, text=v["kicker"], anchor="w", fill=ACCENT_SOFT, font=(theme.UI, 9, "bold"))
        c.create_text(0, 92 * k, text=v["title"], anchor="w", fill=TEXT, font=(disp, big, "bold"))
        c.create_text(0, 136 * k, text=v["artist"], anchor="w", fill=TEXT2, font=(theme.UI, 12))
        # the song's facts: always there, each in its own place (a dash while it isn't known)
        num = (theme.lux_numeral_family(), 22 if k / sc > 0.9 else 20)
        lab = (theme.UI, 9, "bold")
        x = w
        widest = {"Key": "F# minor  ▾", "BPM": "000", "Length": "00:00"}
        for key in ("Key", "BPM", "Length"):           # laid out from the right: Length | BPM | Key
            # the key can be set by hand: click it
            text = (v.get(key) or "–") + ("  ▾" if key == "Key" and getattr(self, "lanes", None) else "")
            label_text = "KEY · SET BY YOU" if key == "Key" and self._manual_key() else key.upper()
            col = max(c.tk.call("font", "measure", num, t) for t in (text, widest[key]))
            col = max(col, c.tk.call("font", "measure", lab, label_text))
            tags = ("key",) if key == "Key" else ()
            c.create_text(x - col, 104 * k, text=label_text, anchor="w", fill=ACCENT_SOFT, font=lab, tags=tags)
            c.create_text(x - col, 132 * k, text=text, anchor="w", fill=TEXT, font=num, tags=tags)
            x -= col + 40 * sc
        c.tag_bind("key", "<Button-1>", lambda e: self.key_menu(e.x_root, e.y_root))
        c.tag_bind("key", "<Enter>", lambda e: c.configure(cursor="hand2"))
        c.tag_bind("key", "<Leave>", lambda e: c.configure(cursor=""))

    def _update_hero(self):
        c = getattr(self, "hero_title", None)
        try:
            if c is None or not c.winfo_exists():
                return
        except tk.TclError:
            return
        v = self._hero
        if self.lanes:
            name = (engine.song_name([lane.track.path for lane in self.lanes]) or "").lstrip("~").strip()
            artist, _, title = name.partition(" - ")
            if not title:
                artist, title = "", name
            n = len(self.lanes)
            v["kicker"] = f"NOW PLAYING  ·  {n} TRACK{'S' if n > 1 else ''}"
            v["title"], v["artist"] = title or "Untitled", artist
            v["Length"] = fmt_time(self.player.length() / engine.SR) if self.player.length() else "–"
            bpm = self.song_bpm()          # as it sounds: with the speed, like the key follows the pitch
            v["BPM"] = (f"{bpm:.0f}" if abs(bpm - round(bpm)) < 0.05 else f"{bpm:.1f}") if bpm else "–"
        else:
            v["BPM"] = "–"
            v.update(kicker="NO TRACKS YET", title="Drop a song to begin",
                     artist="Or click Split song to get one from YouTube.", Length="–")
        v["Key"] = self._lux_key()
        self._draw_hero()

    # ----- the key: found automatically, or set by hand (remembered per song) -----
    def _song_id(self):
        if not getattr(self, "lanes", None):
            return ""
        return (engine.song_name([lane.track.path for lane in self.lanes]) or "").lstrip("~").strip()

    def _manual_key(self):
        """The key set by hand for this song (at its original pitch), or ""."""
        sid = self._song_id()
        return (settings.get("song_keys") or {}).get(sid, "") if sid else ""

    def set_song_key(self, key):
        """Set the key by hand as it sounds now (with the pitch setting); "" = find it automatically."""
        import keydetect
        sid = self._song_id()
        if not sid:
            return
        keys = dict(settings.get("song_keys") or {})
        if key:
            keys[sid] = keydetect.transpose(key, -self.semis)     # stored at the original pitch
        else:
            keys.pop(sid, None)
        settings.put("song_keys", keys)
        self._update_hero()

    def key_menu(self, x, y):
        import keydetect
        if not self.lanes:
            return
        items = [("Major", [(f"{n} major", lambda k=f"{n} major": self.set_song_key(k))
                            for n in keydetect.MAJOR_NAMES]),
                 ("Minor", [(f"{n} minor", lambda k=f"{n} minor": self.set_song_key(k))
                            for n in keydetect.MINOR_NAMES])]
        if self._manual_key():
            items += [None, ("Find the key automatically", lambda: self.set_song_key(""))]
        self._popup(items, x, y)

    def _lux_key(self):
        """The song's key (set by hand, or found once per set of tracks in the background), moved with
        the pitch."""
        import keydetect
        if not self.lanes:
            return "–"
        manual = self._manual_key()
        if manual:
            return keydetect.transpose(manual, self.semis)
        paths = tuple(sorted(lane.track.path for lane in self.lanes))
        if getattr(self, "_key_for", None) != paths:
            self._key_for, self._key = paths, None
            tracks = [lane.track for lane in self.lanes]

            def work():
                k = keydetect.song_key(tracks)
                self.root.after(0, lambda: (setattr(self, "_key", k) if self._key_for == paths else None,
                                            self._update_hero()))
            import threading
            threading.Thread(target=work, daemon=True).start()
        if self._key is None:
            return "…"
        if self._key == "":
            return "–"
        return keydetect.transpose(self._key, self.semis)

    # ----- tracks -----
    def _build_tracks_lux(self, parent):
        box = ctk.CTkFrame(parent, fg_color=BG, corner_radius=0)
        box.grid(row=1, column=0, sticky="nsew")
        box.grid_columnconfigure(0, weight=1)
        box.grid_rowconfigure(1, weight=1)
        ruler = ctk.CTkFrame(box, fg_color=BG, height=34, corner_radius=0)
        ruler.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ruler.grid_columnconfigure(1, weight=1)
        cnt = ctk.CTkFrame(ruler, fg_color="transparent", width=Lane.LUX_HEAD_W + Lane.LUX_INSET - 16, height=34)
        cnt.grid(row=0, column=0, padx=(14, 2))
        cnt.grid_propagate(False)
        cnt.grid_columnconfigure(0, weight=1)
        cnt.grid_rowconfigure(0, weight=1)
        self.count_lbl = ctk.CTkLabel(cnt, text="NO TRACKS", font=font(11, "bold"), text_color=ACCENT_SOFT,
                                      anchor="w")
        self.count_lbl.grid(row=0, column=0, sticky="w")
        self.compact_btn = ctk.CTkButton(cnt, text="", width=28, height=24, corner_radius=12, border_width=0,
                                         command=self.toggle_compact)
        self.compact_btn.grid(row=0, column=3, padx=(0, 4))
        self._style_compact()
        self.build_timeline_controls(cnt)      # [tempo BPM] [Time | Beats]
        self.ruler = tk.Canvas(ruler, height=round(30 * self.ruler_scale()),
                               bg=BG, highlightthickness=0, cursor="xterm")
        self.ruler.grid(row=0, column=1, sticky="ew", padx=(0, Lane.LUX_INSET + 8))
        self.ruler.bind("<Configure>", lambda e: self.draw_ruler())
        self.ruler.bind("<Button-1>", self._ruler_press)
        self.ruler.bind("<B1-Motion>", self._ruler_drag)
        self.ruler.bind("<ButtonRelease-1>", self._ruler_release)
        self.ruler.bind("<Double-Button-1>", self._ruler_double)
        self.ruler.bind("<Motion>", self._ruler_hover)
        self._rdrag = None
        self.lanes_box = ctk.CTkScrollableFrame(box, fg_color=BG, corner_radius=0,
                                                scrollbar_button_color=BORDER2,
                                                scrollbar_button_hover_color=CONTROL2)
        self.lanes_box.grid(row=1, column=0, sticky="nsew")
        self.lanes_box._parent_canvas.bind("<Configure>", lambda e: self._fit_scrollbar(), add="+")
        self.lanes_box.bind("<Configure>", lambda e: self._fit_scrollbar(), add="+")
        self.lanes_box.grid_columnconfigure(0, weight=1)
        self.empty = ctk.CTkLabel(self.lanes_box, font=font(14), text_color=MUTED, justify="center",
                                  text="No tracks yet.\nDrop a song, a karaoke file or a set of stems "
                                       "anywhere — or click Open")

    # ----- speed & pitch panel -----
    def _build_tune(self, parent):
        short = self._lux_short()
        p = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=20, width=340)
        # beside the tracks and the transport, down to the bottom: room for all of it at 150 % scaling
        p.grid(row=1, column=1, rowspan=2, sticky="ns", padx=(24, 0), pady=(6 if short else 40, 0))
        self._tune_panel = p
        p.grid_propagate(False)
        p.pack_propagate(False)
        # scrolls only when the window is made smaller than the screen allows for
        inner = self.tune_scroll = ctk.CTkScrollableFrame(p, fg_color="transparent", scrollbar_button_color=CARD,
                                                          scrollbar_button_hover_color=BORDER2)
        inner.pack(fill="both", expand=True, padx=(16, 4), pady=10 if short else 14)
        gap = 10 if short else 22

        def block(title, lo, hi, steps, value, command, big=32 if short else 40):
            top = ctk.CTkFrame(inner, fg_color="transparent")
            top.pack(fill="x")
            label(top, title).pack(side="left", anchor="s", pady=(0, 8))
            val = ctk.CTkLabel(top, text="", font=num_font(big), text_color=TEXT)
            val.pack(side="right")
            sl = ctk.CTkSlider(inner, from_=lo, to=hi, number_of_steps=steps, height=18, command=command,
                               progress_color=TEXT, button_color=TEXT, button_hover_color=ACCENT_STRONG,
                               fg_color=BORDER2)
            sl.set(value)
            sl.pack(fill="x", pady=(6, gap))
            return val, sl

        self.speed_val, self.speed_slider = block("Speed", 0.5, 1.5, 20, 1.0, self.on_speed)
        self.pitch_val, self.pitch_slider = block("Pitch", -6, 6, 12, 0, self.on_pitch)
        ctk.CTkFrame(inner, fg_color=SEPARATOR, height=1, corner_radius=0).pack(fill="x", pady=(0, gap - 4))

        self.fine_card = fc = ctk.CTkFrame(inner, fg_color="transparent")
        fc.pack(fill="x")
        top = ctk.CTkFrame(fc, fg_color="transparent")
        top.pack(fill="x")
        label(top, "Fine tune").pack(side="left", anchor="s", pady=(0, 6))
        self.fine_val = ctk.CTkLabel(top, text="0 ct", font=num_font(26), anchor="e")
        self.fine_val.pack(side="right")
        self.fine_slider = ctk.CTkSlider(fc, from_=-50, to=50, number_of_steps=100, height=18,
                                         command=self.on_fine)
        self.fine_slider.set(0)
        self.fine_slider.pack(fill="x", pady=(6, 10 if short else 16))
        self.fine_scale = ctk.CTkFrame(fc, fg_color="transparent")       # (Dark/Light: the ±50 marks)
        row = ctk.CTkFrame(fc, fg_color="transparent")
        row.pack(fill="x")
        self.auto_var = tk.BooleanVar(value=False)
        self.auto_chk = ForkSwitch(row, "Auto 440", self.auto_var, self.on_auto)
        self.auto_chk.pack(side="left")
        ctk.CTkLabel(row, text=" BETA ", font=font(9, "bold"), text_color=ACCENT_SOFT, fg_color="transparent",
                     corner_radius=8, height=20).pack(side="left", padx=(8, 0))
        ctk.CTkLabel(fc, text="Tunes to A = 440 Hz and overrides fine tune.", font=font(12), text_color=MUTED,
                     anchor="w", justify="left", wraplength=288).pack(fill="x", pady=(8, 0))
        ctrl_reset(self.speed_slider, 1.0, self.on_speed)
        ctrl_reset(self.pitch_slider, 0, self.on_pitch)
        ctrl_reset(self.fine_slider, 0, self.on_fine)
        self._style_fine()

        bottom = ctk.CTkFrame(inner, fg_color="transparent")
        bottom.pack(fill="x", pady=(6 if short else 24, 0))
        self.busy_lbl = ctk.CTkLabel(bottom, text="", font=font(12), text_color=ACCENT_SOFT, compound="left",
                                     anchor="w", justify="left", wraplength=288)
        self.busy_lbl.pack(fill="x")
        self.reset_btn = ctk.CTkButton(bottom, text="Reset speed & pitch", width=0, height=40, corner_radius=20,
                                       font=font(13, "bold"), fg_color="transparent", hover_color=BTN_HOVER,
                                       border_width=0, text_color=ACCENT_SOFT, command=self.reset_stretch)
        self.reset_btn.pack(anchor="w", pady=(6, 0))

    # ----- transport: one pill at the bottom -----
    def _build_transport(self, parent):
        bar = ctk.CTkFrame(parent, fg_color=DECK, corner_radius=40, border_width=1, border_color=BORDER2)
        # under the tracks, at the left (the Speed & Pitch panel has the right side down to the bottom)
        bar.grid(row=2, column=0, sticky="w", pady=(16, 0))
        self._pill = bar
        tr = ctk.CTkFrame(bar, fg_color="transparent")
        tr.pack(padx=(10, 28), pady=7)
        back = RoundButton(tr, text="", image=icon("back", TEXT, 16), width=44, height=44, corner_radius=22,
                           fg_color=BTN, hover_color=BTN_HOVER, border_width=0, text_color=TEXT,
                           command=lambda: self.seek(0))
        back.grid(row=0, column=0, padx=(2, 6))
        hover_hint(back, "Back to the start  ·  Home")
        self.play_ring = self._ring(tr, 60)
        self.play_ring.grid(row=0, column=1, padx=2)
        self.play_btn = RoundButton(self.play_ring, text="", image=icon("play", ACTION_TXT, 24), width=60,
                                    height=60, corner_radius=30, fg_color=ACTION, hover_color=ACTION_HOVER,
                                    text_color=ACTION_TXT, command=self.toggle_play)
        self.play_btn.place(relx=0.5, rely=0.5, anchor="center")
        hover_hint(self.play_btn, "Play / Pause  ·  Space")
        self.loop_btn = RoundButton(tr, text="", width=44, height=44, corner_radius=22, border_width=0,
                                    command=self.toggle_loop)
        self.loop_btn.grid(row=0, column=2, padx=6)
        hover_hint(self.loop_btn, "Loop the marked area  ·  L")
        fade = self.fade_box = ctk.CTkFrame(tr, fg_color="transparent", width=160, height=44)
        fade.grid(row=0, column=3, padx=(4, 0))
        fade.grid_propagate(False)
        fade.pack_propagate(False)
        self.fade_inner = ctk.CTkFrame(fade, fg_color="transparent")
        ctk.CTkLabel(self.fade_inner, text="Fade", font=font(12), text_color=MUTED, width=34).pack(side="left")
        self.fade_slider = ctk.CTkSlider(self.fade_inner, from_=0, to=2, number_of_steps=20, width=76, height=16,
                                         command=self.on_fade, progress_color=ACCENT, button_color=ACCENT,
                                         button_hover_color=ACCENT_HOVER, fg_color=ACCENT_TRACK)
        self.fade_slider.set(engine.LOOP_FADE)
        self.fade_slider.pack(side="left", padx=4)
        self.fade_val = ctk.CTkLabel(self.fade_inner, text="1.0 s", font=font(12), text_color=ACCENT_SOFT,
                                     width=40, anchor="w")
        self.fade_val.pack(side="left")
        ctrl_reset(self.fade_slider, engine.LOOP_FADE, self.on_fade)
        self.time_lbl = TimeReadout(tr, num_font(28), TEXT)
        self.time_lbl.configure(text="0:00 / 0:00")
        self.time_lbl.grid(row=0, column=4, padx=(14, 20))
        # master volume (the hidden fader does the work, and its meters keep running)
        ctk.CTkFrame(tr, fg_color=SEPARATOR, width=1, height=32, corner_radius=0).grid(row=0, column=5,
                                                                                          padx=(0, 16))
        self.master_lbl = label(tr, "Master")
        self.master_lbl.grid(row=0, column=6, padx=(0, 10))
        self.master_slider = ctk.CTkSlider(tr, from_=0, to=1, width=110, height=16, command=self.fader.set_pos,
                                           progress_color=TEXT, button_color=TEXT,
                                           button_hover_color=ACCENT_STRONG, fg_color=BORDER2)
        self.master_slider.grid(row=0, column=7)
        self.master_db = ctk.CTkLabel(tr, text="0.0 dB", font=font(12), text_color=MUTED, anchor="e")
        self.master_db.grid(row=0, column=8)

        def follow(pos):
            self.master_slider.set(pos)
            self.master_db.configure(text=self.fader.db_lbl.cget("text"))
        self.fader.on_change = follow
        follow(self.fader.pos)
        ctrl_reset(self.master_slider, self.fader.pos, self.fader.set_pos)
        self._style_loop()
        self._fit_job = None
        self._fit_n = 0
        if not getattr(self, "_fit_bound", False):         # (the window stays; its insides are rebuilt)
            self._fit_bound = True
            self.root.bind("<Configure>", self._fit_soon, add="+")
        self._fit_soon()

    def _fit_soon(self, e=None):
        if e is not None and e.widget is self.root and e.width != getattr(self, "_fit_w", None):
            self._fit_w = e.width
            self._fit_n = 0          # a new window width: the transport may adjust again
        if getattr(self, "_fit_job", None) is None:
            self._fit_job = self.root.after_idle(self._fit_transport)

    def _fit_transport(self):
        """A narrow window: the master slider gets shorter, then its MASTER label goes. Only resizing
        the window does this; playing, looping and changing numbers never change the transport."""
        bar = getattr(self, "_pill", None)
        tune = getattr(self, "_tune_panel", None)
        if bar is None or tune is None or not bar.winfo_exists():
            self._fit_job = None
            return
        self._fit_job = "busy"           # (no second fit is queued while this one measures)
        try:
            bar.update_idletasks()       # the sizes after the last change, not before it
        finally:
            self._fit_job = None
        sc = self.ruler_scale()

        def pad_x(w):                    # both sides ("32" means 32 left and 32 right)
            v = [float(x) for x in re.findall(r"[\d.]+", str(w.grid_info().get("padx", 0)))]
            return 2 * v[0] if len(v) == 1 else sum(v)
        try:
            # The room under the tracks comes from the window: its width less the margins and the Speed &
            # Pitch panel. (The pill's own grid column grows with the pill, so it can't be the measure.)
            avail = (self.root.winfo_width() - pad_x(bar.master) - tune.winfo_reqwidth() - pad_x(tune)) / sc
        except (tk.TclError, TypeError, ValueError):
            return
        lbl, sl = self.master_lbl, self.master_slider
        shown = lbl.winfo_manager() == "grid"
        lab_w = lbl.winfo_reqwidth() / sc + 10
        rest = bar.winfo_reqwidth() / sc - sl.cget("width") - (lab_w if shown else 0)
        room = avail - rest
        if room >= 60 + lab_w:
            want, show = min(110, room - lab_w), True
        else:
            want, show = max(40, min(110, room)), False
        want = int(want)
        if show == shown and want == sl.cget("width"):
            return
        # At most a few adjustments per window width: a size read before Tk has laid the pill out again
        # must not make the slider flip back and forth for ever (each change fires <Configure> again).
        if self._fit_n >= 4:
            return
        self._fit_n += 1
        if show != shown:
            if show:
                lbl.grid()
            else:
                lbl.grid_remove()
        if want != sl.cget("width"):
            sl.configure(width=want)
