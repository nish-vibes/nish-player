"""One track lane (header with name, M/S and volume, plus the waveform) and the small volume popover
used in compact mode."""
import math
import tkinter as tk

import customtkinter as ctk
import numpy as np

import editing
import engine
import theme
from theme import *  # noqa: F401,F403
from widgets import ForkSwitch, MasterFader, ctrl_reset, hover_hint  # noqa: F401


# ---------------------------------------------------------------------------
# One track lane: header (name, M/S, volume) + waveform
# ---------------------------------------------------------------------------

class Lane:
    BAR = 4  # px per waveform bar
    PAD = 8  # px above and below the automation line's range
    H_MIN, H_MAX, H_DEF, H_COMPACT = 44, 200, 92, 64   # one height for every lane; compact below 64
    LUX_HEAD_W = 452   # Lux: every control sits left of the waveform (name, volume, M, S, A, ×)
    LUX_INSET = 6      # Lux: the card's inner margin (keeps its round corners), part of the track height
    X_GAP = 32         # the room after a track's last button where its × appears (laid over, on hover)

    def __init__(self, app, parent, track, colors):
        self.app, self.track = app, track
        self.color, self.dim = colors
        self.compact = None
        lux = self.lux = theme.MODE == "lux"
        h = self.inner_h(app.track_h)
        # Lux: each track is a rounded card; the track height is the card's height
        self.frame = ctk.CTkFrame(parent, fg_color=LANE_BG if lux else WAVE, corner_radius=14 if lux else 0,
                                  border_width=0)
        self.frame.grid_columnconfigure(1, weight=1)

        inset = self.LUX_INSET
        head = self.head = ctk.CTkFrame(self.frame, fg_color=LANE_BG, corner_radius=0,
                                        width=self.LUX_HEAD_W if lux else HEAD_W, height=h)
        head.grid(row=0, column=0, sticky="nsw", padx=(inset, 0) if lux else 0, pady=inset if lux else 0)
        head.grid_propagate(False)
        head.grid_columnconfigure(2, weight=1)
        head.grid_rowconfigure(0, weight=1)
        head.grid_rowconfigure(3, weight=1)
        self.stripe = ctk.CTkFrame(head, fg_color=ACCENT, width=3, corner_radius=0)
        self.grip = ctk.CTkLabel(head, text="", image=icon("grip", GRIP, 14), width=18, cursor="fleur")
        self.grip.grid(row=0, column=0, rowspan=4, sticky="ns", padx=(6, 0))
        self.grip.bind("<Button-1>", lambda e: self.app.drag_start(self, e))
        self.grip.bind("<B1-Motion>", lambda e: self.app.drag_move(self, e))
        self.grip.bind("<ButtonRelease-1>", lambda e: self.app.drag_end(self, e))
        sep = ctk.CTkFrame(self.frame, fg_color=BORDER, width=1, height=1, corner_radius=0)
        if not lux:
            sep.grid(row=0, column=0, sticky="nse")

        # row 1: dot, name, (compact: V, A), M, S, ×
        self.dot = ctk.CTkLabel(head, text="", image=icon("dot", self.color, 12), width=14)
        self.name_var = tk.StringVar(value=track.label)
        self.name = ctk.CTkEntry(head, textvariable=self.name_var, font=font(15 if lux else 13, "bold"), height=28,
                                 width=60 if lux else 140,      # (Lux: as wide as the room beside it)
                                 fg_color=LANE_BG, border_width=1, border_color=LANE_BG,
                                 text_color=TEXT, corner_radius=6)
        self.name.bind("<FocusIn>", lambda e: (self.app.select(self),
                                               self.name.configure(border_color=ACCENT, fg_color=FIELD)))
        self.name.bind("<FocusOut>", lambda e: self._commit_name())
        self.name.bind("<Return>", lambda e: (self.app.root.focus_set(), "break")[1])
        self.name.bind("<Escape>", lambda e: (self.name_var.set(self.track.label), self.app.root.focus_set(),
                                              "break")[2])
        # a click on the name selects the track and leaves the keys to the player (Space plays);
        # a double-click renames it
        self.name._entry.bind("<Button-1>", self._name_click)
        self.name._entry.bind("<B1-Motion>", lambda e: None if self._renaming() else "break")
        self.name._entry.bind("<Double-Button-1>", self._name_edit)
        hover_hint(self.name, lambda: None if self._renaming() else "Double-click to rename")
        self.v_btn = ctk.CTkButton(head, text="V", width=30, height=28, corner_radius=6, border_width=1,
                                   font=font(12, "bold", True), command=lambda: self.app.toggle_vol_pop(self))
        self.auto_btn = ctk.CTkButton(head, text="A", width=30, height=28, corner_radius=6, border_width=1,
                                      font=font(12, "bold", True), command=self.toggle_auto)
        self.mute_btn = ctk.CTkButton(head, text="M", width=30, height=28, corner_radius=6,
                                      font=font(12, "bold", True), command=self.toggle_mute)
        self.solo_btn = ctk.CTkButton(head, text="S", width=30, height=28, corner_radius=6,
                                      font=font(12, "bold", True), command=self.toggle_solo)
        self.solo_btn.bind("<Control-Button-1>", lambda e: (self.app.solo_only(self), "break")[1])
        # × is laid over the track, in the gap after its last button, only while the mouse is over the
        # track (or it is selected): it never pushes anything aside
        self.remove_btn = ctk.CTkButton(head, text="", image=icon("close", DIM, 11), width=24, height=28,
                                        corner_radius=6,
                                        fg_color="transparent", hover_color=BTN_HOVER, text_color=DIM,
                                        font=font(12), command=lambda: self.app.remove_lane(self))

        # Lux: a caption under the name (82 % / Muted / Solo); click the name to rename it
        self.caption = ctk.CTkLabel(head, text="", font=font(12), text_color=MUTED, height=18, anchor="w")

        # row 2: Vol, value, slider, A (directly under S)
        volrow = self.volrow = ctk.CTkFrame(head, fg_color="transparent")
        volrow.grid_columnconfigure(2, weight=1)
        self.vol_name = ctk.CTkLabel(volrow, text="Vol", text_color=MUTED, font=font(12), width=26, height=22,
                                     anchor="w")
        self.vol_name.grid(row=0, column=0)
        self.vol_lbl = ctk.CTkLabel(volrow, text="100%", text_color=MUTED, font=font(11, mono=True),
                                    width=38, height=22, anchor="e")
        self.vol_lbl.grid(row=0, column=1, padx=(0, 4))
        self.vol = ctk.CTkSlider(volrow, from_=0, to=100, number_of_steps=100, height=16,
                                 command=self.on_volume, progress_color=self.color,
                                 button_color=self.color, button_hover_color=self.color, fg_color=self.dim)
        self.vol.set(100)
        ctrl_reset(self.vol, 100, self.on_volume)
        self.vol.grid(row=0, column=2, sticky="ew", padx=(0, 6))

        self.canvas = tk.Canvas(self.frame, height=self._px(h), bg=WAVE, highlightthickness=0, cursor="hand2")
        self.canvas.grid(row=0, column=1, sticky="nsew", padx=(0, self._px(inset + 8)) if lux else 0,
                         pady=self._px(inset) if lux else 0)
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<Button-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Double-Button-1>", self._double)
        self.canvas.bind("<Alt-Button-1>", self._split_click)       # the scissors
        self.canvas.bind("<Motion>", self._hover)
        self.canvas.bind("<Leave>", lambda e: (self._hide_tip(), self.canvas.delete("cuthot")))
        for w in (self.dot, volrow, self.vol_name, self.vol_lbl):
            w.bind("<Button-1>", lambda e: self.app.select(self))
        # drag the bottom edge of the header to resize all lanes
        head.bind("<Motion>", lambda e: self._edge_cursor(head, e))
        head.bind("<Button-1>", lambda e: self._edge_press(head, e) or self.app.select(self))
        head.bind("<B1-Motion>", lambda e: self.app.resize_move(e))
        head.bind("<ButtonRelease-1>", lambda e: self.app.resize_end())
        head.bind("<Double-Button-1>", lambda e: self._edge_double(head, e))
        if lux:   # Lux: the card's bottom margin is the resize edge too
            f = self.frame
            f.bind("<Motion>", lambda e: self._edge_cursor(f, e))
            f.bind("<Button-1>", lambda e: self._edge_press(f, e) or self.app.select(self))
            f.bind("<B1-Motion>", lambda e: self.app.resize_move(e))
            f.bind("<ButtonRelease-1>", lambda e: self.app.resize_end())
            f.bind("<Double-Button-1>", lambda e: self._edge_double(f, e))
        hover_hint(self.mute_btn, "Mute  ·  M")
        hover_hint(self.solo_btn, "Solo  ·  S   (Ctrl+click: only this track)")
        hover_hint(self.auto_btn, "Volume automation: draw the volume over time")
        hover_hint(self.v_btn, "Volume")
        hover_hint(self.remove_btn, "Remove track")
        # A and × show while the mouse is over the lane (or it is selected); A stays while automation is on
        self.hot = False
        self._hot_job = None
        for w in (self.frame, head, self.canvas):
            w.bind("<Enter>", lambda e: self._set_hot(True), add="+")
            w.bind("<Leave>", lambda e: self._check_hot(), add="+")
        self.selected = False
        self.line = ctk.CTkFrame(self.frame, fg_color=BORDER, height=1, corner_radius=0)
        if not lux:
            self.line.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.bars = []
        self.heard = []            # per bar: is that part of the track heard (not trimmed away)?
        self._trim = None          # an edge being dragged
        self.played = 0
        self.silent = False
        self.playhead = None
        self._pt_drag = None       # index of the automation point being dragged
        self._resizing = False
        self.layout()
        self.refresh_buttons()

    # --- hover: A and × ---
    def _set_hot(self, on):
        if self._hot_job is not None:
            try:
                self.frame.after_cancel(self._hot_job)
            except tk.TclError:
                pass
            self._hot_job = None
        if on != self.hot:
            self.hot = on
            self.refresh_buttons()
            self.draw_cuts()

    def _check_hot(self):
        """Leave also fires when the mouse moves onto a child widget: look where it really is."""
        def check():
            self._hot_job = None
            try:
                x, y = self.frame.winfo_pointerxy()
                w = self.frame.winfo_containing(x, y)
            except (tk.TclError, KeyError):
                w = None
            inside = w is not None and str(w).startswith(str(self.frame))
            self._set_hot(inside)
        if self._hot_job is None:
            self._hot_job = self.frame.after(40, check)

    def shows_tools(self):
        return self.hot or self.selected

    # --- layout (normal: two rows; compact: one row) ---
    def layout(self):
        compact = self.app.track_h < self.H_COMPACT
        if compact == self.compact:
            return
        self.compact = compact
        for w in (self.dot, self.name, self.v_btn, self.auto_btn, self.mute_btn, self.solo_btn, self.remove_btn,
                  self.volrow, self.caption):
            w.grid_forget()
        if self.lux:
            # grip | dot name / caption | volume | M S A | ×   ……… waveform ………
            self.dot.grid(row=1, column=1, padx=(4, 6), sticky="w")
            self.name.grid(row=1, column=2, sticky="ew", padx=(0, 6))
            if not compact:
                self.caption.grid(row=2, column=2, sticky="new", padx=(6, 0))    # (its own width: steady)
            size = 30 if compact else 34
            for b in (self.mute_btn, self.solo_btn, self.auto_btn):
                b.configure(width=size, height=size, corner_radius=size // 2, border_width=0)
            self.vol_name.grid_forget()
            self.vol_lbl.grid_forget()
            self.vol.configure(width=96)
            self.volrow.grid(row=1, column=3, rowspan=2, padx=(4, 10))
            self.mute_btn.grid(row=1, column=4, rowspan=2, padx=(0, 6))
            self.solo_btn.grid(row=1, column=5, rowspan=2, padx=(0, 6))
            self.auto_btn.grid(row=1, column=6, rowspan=2, padx=(0, self.X_GAP))   # (room for ×)
            self.refresh_volume_row()
            self.refresh_buttons()
            return
        r = 1
        self.dot.grid(row=r, column=1, padx=(2, 4), sticky="w")
        self.name.grid(row=r, column=2, sticky="ew", padx=(0, 4))
        if compact:
            self.v_btn.grid(row=r, column=3, padx=(0, 4))
            self.auto_btn.grid(row=r, column=4, padx=(0, 4))
        self.mute_btn.grid(row=r, column=5, padx=(0, 4))
        self.solo_btn.grid(row=r, column=6, padx=(0, self.X_GAP + 2))       # (room for ×)
        if not compact:
            self.volrow.grid(row=2, column=1, columnspan=5, sticky="ew", padx=(4, 0), pady=(7, 0))
            self.auto_btn.grid(row=2, column=6, padx=(0, self.X_GAP + 2), pady=(7, 0))
        self.refresh_volume_row()
        self.refresh_buttons()

    def inner_h(self, h):
        """Lux: the card is the track height, so its inside is a little lower."""
        return max(30, h - 2 * self.LUX_INSET) if self.lux else h

    def _px(self, v):
        """Screen pixels for v: Windows display scaling (125 %, 150 %) grows the controls, so the
        waveform (a plain Tk canvas, not scaled by itself) has to grow with them."""
        return round(self.head._apply_widget_scaling(v))

    def set_height(self, h):
        self.head.configure(height=self.inner_h(h))
        self.canvas.configure(height=self._px(self.inner_h(h)))
        self.layout()

    # --- resize from the bottom edge ---
    def _near_edge(self, widget, e):
        return e.y >= widget.winfo_height() - 5

    def _edge_cursor(self, widget, e):
        self._cfg(widget, cursor="sb_v_double_arrow" if self._near_edge(widget, e) else "")

    def _edge_press(self, widget, e):
        if self._near_edge(widget, e):
            self.app.resize_start(self, e)
            return True
        return False

    def _edge_double(self, widget, e):
        if self._near_edge(widget, e):
            self.app.set_track_height(Lane.H_DEF, save=True)

    # --- controls ---
    def _renaming(self):
        try:
            return self.app.root.focus_get() is self.name._entry
        except (KeyError, tk.TclError):
            return False

    def _name_click(self, e):
        if self._renaming():
            return None                     # the click places the cursor
        self.app._click_anywhere(e)         # closes the volume popover ("break" keeps it from running)
        self.app.root.focus_set()           # another track's name being edited is saved
        self.app.select(self)
        return "break"

    def _name_edit(self, e):
        entry = self.name._entry
        entry.focus_set()
        entry.select_range(0, "end")
        entry.icursor("end")
        return "break"

    def _commit_name(self):
        bg = SELECTED if self.selected else LANE_BG
        self.name.configure(border_color=bg, fg_color=bg)
        text = self.name_var.get().strip()
        if not text:
            text = engine.guess_label(self.track.path)
            self.name_var.set(text)
        if text != self.track.label:
            self.track.label = text
            engine.save_label(self.track.path, text)

    def toggle_mute(self):
        self.track.mute = not self.track.mute
        self.app.refresh_lanes()

    def toggle_solo(self):
        self.track.solo = not self.track.solo
        self.app.refresh_lanes()

    def on_volume(self, v):
        self.track.volume = float(v) / 100.0
        if not self.track.auto_on:
            self.vol_lbl.configure(text=f"{int(round(v))}%")
            self.refresh_caption()
        self.recolor()
        self.app.volume_changed(self)

    def toggle_auto(self):
        """A: volume automation. The first time, the line starts flat at the current volume.
        Off keeps the line but ignores it."""
        self.app.select(self)
        t = self.track
        if not t.auto_on and not t.auto_pts:
            dur = max(1e-3, self.app.player.source_length() / engine.SR)
            t.set_automation(True, [(0.0, t.volume), (dur, t.volume)])
        else:
            t.set_automation(not t.auto_on)
        self.refresh_buttons()
        self.refresh_volume_row()
        self.draw()
        self.app.automation_changed(self)

    def set_automation(self, on, pts):
        self.track.set_automation(on, pts)
        self.refresh_buttons()
        self.refresh_volume_row()
        self.draw()

    def refresh_volume_row(self):
        """With automation on, the volume controls dim and say Auto."""
        on = self.track.auto_on
        bg = SELECTED if self.selected else LANE_BG
        dimc = lambda c: blend(c, bg, 0.55)
        self.vol_name.configure(text_color=dimc(MUTED) if on else MUTED)
        self.vol_lbl.configure(text="Auto" if on else f"{int(round(self.track.volume * 100))}%",
                               text_color=dimc(MUTED) if on else MUTED)
        self.vol.configure(state="disabled" if on else "normal",
                           progress_color=dimc(self.color) if on else self.color,
                           button_color=dimc(self.color) if on else self.color,
                           button_hover_color=dimc(self.color) if on else self.color,
                           fg_color=dimc(self.dim) if on else self.dim)
        self.refresh_caption()
        self.refresh_v()

    def refresh_caption(self):
        """Lux: the line under the name says what the track is doing."""
        if not self.lux:
            return
        t = self.track
        if t.mute:
            text = "Muted"
        elif t.solo:
            text = "Solo"
        elif self.silent:
            text = "Silent while another track is solo"
        elif t.auto_on:
            text = "Volume follows automation"
        else:
            text = f"{int(round(t.volume * 100))}%"
        self._cfg(self.caption, text=text)

    def refresh_v(self):
        pop = self.app.vol_pop
        open_ = bool(pop and pop.lane is self and pop.frame.winfo_exists())
        bg = SELECTED if self.selected else LANE_BG
        if open_:
            self.v_btn.configure(fg_color=ACCENT_TINT, border_color=ACCENT, text_color=ACCENT_TXT,
                                 hover_color=ACCENT_TINT)
        else:
            fg = blend(SOFT, bg, 0.55) if self.track.auto_on else SOFT
            self.v_btn.configure(fg_color=BTN, border_color=BORDER2, text_color=fg, hover_color=BTN_HOVER)

    def set_selected(self, on):
        if on == self.selected:
            return
        self.selected = on
        bg = SELECTED if on else LANE_BG
        self.head.configure(fg_color=bg)
        if self.lux:
            self.frame.configure(fg_color=bg)
        if self.app.root.focus_get() is not self.name._entry:
            self.name.configure(fg_color=bg, border_color=bg)
        if on and not self.lux:
            self.stripe.place(x=0, y=0, relheight=1)
        else:
            self.stripe.place_forget()
        self.canvas.configure(bg=SELECTED_WAVE if on else WAVE)
        self.refresh_volume_row()
        self.refresh_buttons()
        self.draw()

    def _cfg(self, w, **kw):
        """Configure only what changed: hovering in and out of tracks then redraws nothing it
        doesn't have to (re-styling unchanged buttons made rows redraw and jump on Windows).
        image=("name", colour, size) builds the icon only when it changes."""
        cache = self.__dict__.setdefault("_cfg_cache", {})
        old = cache.setdefault(str(w), {})
        todo = {k: v for k, v in kw.items() if old.get(k) != v}
        if not todo:
            return
        old.update(todo)
        if "image" in todo:
            todo["image"] = icon(*todo["image"])
        w.configure(**todo)

    def refresh_buttons(self):
        for btn, on, cols in ((self.mute_btn, self.track.mute, MUTE_ON),
                              (self.solo_btn, self.track.solo, SOLO_ON)):
            if self.lux:
                bw = 2 if (on and btn is self.mute_btn) else 0
            else:
                bw = 1
            if on:
                self._cfg(btn, fg_color=cols[0], border_color=cols[1], text_color=cols[2],
                          hover_color=cols[0], border_width=bw)
            else:
                self._cfg(btn, fg_color=BTN, border_color=BORDER2, text_color=BTN_TXT,
                          hover_color=BTN_HOVER, border_width=bw)
        bg = SELECTED if self.selected else LANE_BG
        show = self.shows_tools()
        self.refresh_caption()
        bw = 0 if self.lux else 1
        if self.track.auto_on:
            self._cfg(self.auto_btn, fg_color=GREEN_BG, border_color=GREEN_BORDER, text_color=GREEN_TXT,
                      hover_color=GREEN_BG, state="normal", border_width=bw)
        elif show or self.compact or self.lux:      # Lux: A is always there
            self._cfg(self.auto_btn, fg_color=BTN, border_color=BORDER2, text_color=BTN_TXT if self.lux else DIM,
                      hover_color=BTN_HOVER, state="normal", border_width=bw)
        else:                       # hidden until the mouse is over the lane (keeps its place)
            self._cfg(self.auto_btn, fg_color=bg, border_color=bg, text_color=bg, hover_color=bg,
                      state="disabled", text_color_disabled=bg, border_width=bw)
        if show:
            self._cfg(self.remove_btn, image=("close", DIM, 11), state="normal", hover_color=BTN_HOVER)
            last = self.auto_btn if self.lux else self.solo_btn
            if last.winfo_manager() == "grid":
                self.remove_btn.place(in_=last, relx=1.0, x=2, rely=0.5, anchor="w")
                self.remove_btn.lift()
        else:
            self.remove_btn.place_forget()
            self._cfg(self.remove_btn, state="disabled")

    def set_silent(self, silent):
        if silent != self.silent:
            self.silent = silent
            self.refresh_caption()
            self.draw()

    # --- waveform ---
    def bg(self):
        return SELECTED_WAVE if self.selected else WAVE

    def colors(self):
        bg = self.bg()
        # Lux: warm-white waveforms (the track's colour stays on its dot and fader)
        color, dimc_ = (theme.LUX_WAVE if theme.MODE == "lux" else (self.color, self.dim))
        if self.silent:
            return blend(color, bg, 0.65), blend(dimc_, bg, 0.55)
        if self.track.auto_on:
            return blend(color, bg, 0.55), blend(dimc_, bg, 0.55)
        # quieter tracks look quieter: up to 60 % towards the background at volume 0
        k = 0.6 * (1 - math.sqrt(max(0.0, min(1.0, self.track.volume))))
        if k < 0.01:
            return color, dimc_
        return blend(color, bg, k), blend(dimc_, bg, k * 0.8)

    def recolor(self):
        """New colours for the bars without redrawing them (volume changes while dragging)."""
        if not self.bars:
            return
        bright, dim = self.colors()
        key = (bright, dim)
        if key == getattr(self, "_cols", None):
            return
        self._cols = key
        c = self.canvas
        for i, b in enumerate(self.bars):
            c.itemconfigure(b, fill=self._fill(i, bright, dim))

    def _fill(self, i, bright, dim):
        """A bar's colour: played or not yet, and faint where the track is trimmed away."""
        if i < len(self.heard) and not self.heard[i]:
            return blend(dim, self.bg(), 0.72)
        return bright if i < self.played else dim

    def _hear_bars(self):
        """Which bars are heard: the middle of each one inside a part of the track."""
        n = len(self.bars)
        if not n:
            self.heard = []
            return
        N, L = self._src_n(), len(self.track.orig)
        segs = self.track.segments
        mids = [(i + 0.5) * N / n for i in range(n)]
        self.heard = [m < L and any(a <= m < b for a, b in segs) for m in mids]

    def draw(self):
        c = self.canvas
        c.delete("all")
        w, h = max(1, c.winfo_width()), max(1, c.winfo_height())
        pk = self.track.peaks
        n = max(1, (w - 16) // self.BAR)
        bright, dim = self.colors()
        self._cols = (bright, dim)
        self.bars = []
        # bar i covers the same stretch of the timeline in every lane (a shorter track ends early)
        N, L = self._src_n(), max(1, len(self.track.orig))
        idx = (np.arange(n + 1) * (N / n) * len(pk) / L).astype(np.int64)
        mid = h / 2
        frac = self.app.player.position()
        self.played = int(frac * n)
        self.band = c.create_rectangle(0, 0, 0, 0, width=0, fill=WAVE)
        self.bars = [None] * n
        self._hear_bars()
        for i in range(n):
            seg = pk[min(len(pk), idx[i]):min(len(pk), max(idx[i] + 1, idx[i + 1]))]
            v = float(seg.max()) if len(seg) else 0.0
            bh = max(1.5, v * (mid - min(10, h / 6))) if len(seg) else 0.0
            x0 = 8 + i * self.BAR
            self.bars[i] = c.create_rectangle(x0, mid - bh, x0 + self.BAR - 1, mid + bh, width=0,
                                              fill=self._fill(i, bright, dim), tags="bar")
        x = 8 + frac * n * self.BAR
        self.playhead = c.create_line(x, 0, x, h, fill=PLAYHEAD, width=2, tags="playhead")
        self.update_band()
        self.draw_auto()
        self.draw_cuts()

    # --- parts: trim from the edges, Alt+click splits, a selected part can be removed ---
    def _src_n(self):
        return max(1, self.app.player.source_length())

    def _x_of(self, p):
        return 8 + max(1, len(self.bars) * self.BAR) * p / self._src_n()

    def _p_of(self, x):
        span = max(1, len(self.bars) * self.BAR)
        return max(0.0, min(1.0, (x - 8) / span)) * self._src_n()

    def parts_changed(self):
        """The track's parts changed (trim, split, remove, undo): bars and edges follow."""
        self._hear_bars()
        self._cols = None
        self.recolor()
        self.draw_cuts()

    def draw_cuts(self):
        """The parts' edges (once the track is edited), their handles (mouse over the lane or selected)
        and the selected part's outline."""
        c = self.canvas
        c.delete("cut")
        if not self.bars:
            return
        t, h, bg = self.track, c.winfo_height(), self.bg()
        sel = self.app.cut_sel
        show = self.shows_tools() or self._trim is not None
        edge = blend(self.color, bg, 0.45)
        hh = max(8, h * 0.2)
        for i, (a, b) in enumerate(t.segments):
            xa, xb = self._x_of(a), self._x_of(b)
            if sel and sel[0] is t and sel[1] == i:
                c.create_rectangle(xa + 1, 1, xb - 1, h - 1, outline=ACCENT, width=2, tags="cut")
            if t.edited():
                c.create_line(xa, 0, xa, h, fill=edge, tags="cut")
                c.create_line(xb, 0, xb, h, fill=edge, tags="cut")
            if show:
                c.create_rectangle(xa, h / 2 - hh, xa + 5, h / 2 + hh, width=0, fill=self.color, tags="cut")
                c.create_rectangle(xb - 5, h / 2 - hh, xb, h / 2 + hh, width=0, fill=self.color, tags="cut")
        c.tag_raise("auto")
        c.tag_raise("playhead")

    def _edges_at(self, x):
        """The part edges within reach of x: [(part, "a" start | "b" end)], the nearest first."""
        found = []
        for i, (a, b) in enumerate(self.track.segments):
            for side, p in (("a", a), ("b", b)):
                d = abs(self._x_of(p) - x)
                if d <= 6:
                    found.append((d, i, side))
        if not found:
            return []
        best = min(d for d, _, _ in found)
        return [(i, side) for d, i, side in found if d - best < 1]

    def _part_at(self, p):
        return next((i for i, (a, b) in enumerate(self.track.segments) if a <= p < b), None)

    def _trim_move(self, e):
        d = self._trim
        if d["pick"] is None:
            if abs(e.x - d["x"]) < 2:
                return
            # where two parts meet: to the left trims the left one's end, to the right the right one's start
            want = "b" if e.x < d["x"] else "a"
            d["pick"] = next((c for c in d["cands"] if c[1] == want), d["cands"][0])
        i, side = d["pick"]
        segs = list(d["before"])
        a, b = segs[i]
        p = self._p_of(e.x)
        m = editing.MIN_PART * engine.SR
        snap = editing.SNAP_PX * self._src_n() / max(1, len(self.bars) * self.BAR)
        if side == "a":
            lo = segs[i - 1][1] if i > 0 else 0
            a = lo if p - lo < snap else max(lo, min(b - m, p))      # snapped: no gap, no fade
            shown = a
        else:
            hi = segs[i + 1][0] if i + 1 < len(segs) else len(self.track.orig)
            b = hi if hi - p < snap else min(hi, max(a + m, p))
            shown = b
        segs[i] = (a, b)
        self.app.set_parts(self.track, segs)
        x = self._x_of(shown)
        self.app.show_auto_tip(self, x, self.canvas.winfo_height() / 2, self.app.position_label(shown))

    def _cut_at(self, x):
        """The cut within reach of x, as j: parts j and j+1 meet there (or face each other)."""
        for i, side in self._edges_at(x):
            j = i if side == "b" else i - 1
            if 0 <= j < len(self.track.segments) - 1:
                return j
        return None

    def show_cut_hot(self, x):
        """Alt over a cut: the cut lights up (Alt+click removes it)."""
        c = self.canvas
        c.delete("cuthot")
        j = self._cut_at(x) if x is not None and self.bars else None
        if j is None:
            return False
        h = c.winfo_height()
        for p in {self.track.segments[j][1], self.track.segments[j + 1][0]}:
            c.create_line(self._x_of(p), 0, self._x_of(p), h, fill=ACCENT, width=2, tags="cuthot")
        return True

    def _split_click(self, e):
        """Alt+click: split here; on a cut, the cut goes and the two parts are one again."""
        self.app.select(self)
        j = self._cut_at(e.x)
        done = self.app.join_at(self.track, j) if j is not None else self.app.split_at(self.track, self._p_of(e.x))
        if done:
            self.app.select_part(None)
            self.show_cut_hot(e.x)
        return "break"

    # --- automation line ---
    def _dur(self):
        return max(1e-3, self.app.player.source_length() / engine.SR)

    def _xy(self, t, v):
        span = max(1, len(self.bars) * self.BAR)
        h = self.canvas.winfo_height()
        return 8 + span * t / self._dur(), self.PAD + (1 - v) * (h - 2 * self.PAD)

    def _tv(self, x, y):
        span = max(1, len(self.bars) * self.BAR)
        h = self.canvas.winfo_height()
        t = max(0.0, min(self._dur(), (x - 8) / span * self._dur()))
        v = max(0.0, min(1.0, 1 - (y - self.PAD) / max(1, h - 2 * self.PAD)))
        return t, v

    def draw_auto(self, hot=None):
        c = self.canvas
        c.delete("auto")
        if not self.track.auto_on or not self.track.auto_pts or not self.bars:
            return
        pts = [self._xy(t, v) for t, v in self.track.auto_pts]
        x_end = 8 + len(self.bars) * self.BAR
        line = [(8, pts[0][1])] + pts + [(x_end, pts[-1][1])]
        h = c.winfo_height()
        bg = self.bg()
        flat = [k for p in line for k in p]
        wash = c.create_polygon(*flat, x_end, h - self.PAD, 8, h - self.PAD, fill=blend(self.color, bg, 0.88),
                                outline="", tags="auto")
        c.tag_lower(wash, "bar")
        c.tag_lower(self.band)
        c.create_line(*flat, fill=self.color, width=2, tags="auto")
        for i, (x, y) in enumerate(pts):
            c.create_oval(x - 4.5, y - 4.5, x + 4.5, y + 4.5, width=2, outline=self.color,
                          fill=self.color if i == hot else bg, tags="auto")
        c.tag_raise("playhead")

    def _point_at(self, e):
        for i, (t, v) in enumerate(self.track.auto_pts):
            x, y = self._xy(t, v)
            if abs(e.x - x) <= 7 and abs(e.y - y) <= 7:
                return i
        return None

    def _near_line(self, e):
        t, _ = self._tv(e.x, e.y)
        _, y = self._xy(t, self.track.level_at(t))
        return abs(e.y - y) <= 7

    def _show_tip(self, i):
        t, v = self.track.auto_pts[i]
        x, y = self._xy(t, v)
        db = "−∞" if v <= 0 else f"{20 * math.log10(v):+.1f}".replace("-", "−")
        self.app.show_auto_tip(self, x, y, f"{db} dB · {fmt_time(t)}")
        self.draw_auto(hot=i)

    def _hide_tip(self):
        if self._pt_drag is None:
            self.app.hide_auto_tip()
            if self.track.auto_on:
                self.draw_auto()

    def _hover(self, e):
        c = self.canvas
        if self._near_edge(c, e):
            c.configure(cursor="sb_v_double_arrow")
            return
        if editing.alt_held(e):
            c.configure(cursor=self.app.scissors())
            self.show_cut_hot(e.x)
            return
        c.delete("cuthot")
        if self._edges_at(e.x) and not (self.track.auto_on and self._point_at(e) is not None):
            c.configure(cursor="sb_h_double_arrow")
            self._hide_tip()
            return
        if self.track.auto_on and self._pt_drag is None:
            i = self._point_at(e)
            if i is not None:
                c.configure(cursor="fleur")
                self._show_tip(i)
                return
            c.configure(cursor="plus" if self._near_line(e) else "hand2")
            self._hide_tip()
            return
        c.configure(cursor="hand2")

    def _press(self, e):
        self.app.select(self)
        if self._near_edge(self.canvas, e):
            self._resizing = True
            self.app.resize_start(self, e)
            return
        cands = self._edges_at(e.x)
        if cands and not (self.track.auto_on and self._point_at(e) is not None):
            self._trim = {"cands": cands, "x": e.x, "before": list(self.track.segments),
                          "pick": cands[0] if len(cands) == 1 else None}
            self.draw_cuts()
            return
        if self.track.auto_on:
            i = self._point_at(e)
            if i is None and self._near_line(e):
                t, _ = self._tv(e.x, e.y)
                pts = list(self.track.auto_pts)
                pts.append((t, self.track.level_at(t)))
                pts.sort()
                i = pts.index((t, self.track.level_at(t)))
                self.track.set_automation(True, pts)
                self.app.automation_changed(self)
            if i is not None:
                self._pt_drag = i
                self._show_tip(i)
                return
        self._seek(e)
        p = self._p_of(e.x)
        self.app.select_part(self.track, self._part_at(p) if len(self.track.segments) > 1 else None)

    def _motion(self, e):
        if self._resizing:
            self.app.resize_move(e)
            return
        if self._trim is not None:
            self._trim_move(e)
            return
        if editing.alt_held(e):           # Alt+click splits; a twitch of the mouse doesn't seek
            return
        if self._pt_drag is not None:
            pts = list(self.track.auto_pts)
            i = self._pt_drag
            t, v = self._tv(e.x, e.y)
            last = len(pts) - 1
            if i == 0:
                t = 0.0                       # the ends stay at the start and the end of the song
            elif i == last:
                t = pts[i][0]
            else:
                t = max(pts[i - 1][0] + 0.01, min(pts[i + 1][0] - 0.01, t))
            pts[i] = (t, v)
            self.track.auto_pts = pts
            self.track.set_automation(True, pts)
            self._show_tip(i)
            return
        self._seek(e)

    def _release(self, e):
        if self._resizing:
            self._resizing = False
            self.app.resize_end()
            return
        if self._trim is not None:
            d, self._trim = self._trim, None
            self.app.hide_auto_tip()
            self.app.record_parts(self.track, d["before"], self.track.segments, "Trim")
            self.draw_cuts()
            return
        if self._pt_drag is not None:
            self._pt_drag = None
            self.app.automation_changed(self)

    def _double(self, e):
        if self._near_edge(self.canvas, e):
            self.app.set_track_height(Lane.H_DEF, save=True)
            return
        if not self.track.auto_on:
            return
        i = self._point_at(e)
        if i is not None and 0 < i < len(self.track.auto_pts) - 1:
            pts = list(self.track.auto_pts)
            del pts[i]
            self._pt_drag = None
            self.track.set_automation(True, pts)
            self.app.hide_auto_tip()
            self.draw_auto()
            self.app.automation_changed(self)

    def update_band(self):
        """Faint band behind the waveform showing the loop area."""
        if not self.bars:
            return
        r = self.app.player.region
        n_src = self.app.player.source_length()
        if not r or not n_src:
            self.canvas.coords(self.band, 0, 0, 0, 0)
            return
        span = len(self.bars) * self.BAR
        on = self.app.player.loop
        bg = SELECTED_WAVE if self.selected else WAVE
        self.canvas.itemconfigure(self.band, fill=blend(BAND_ON if on else BAND_OFF, bg, 0.45))
        self.canvas.coords(self.band, 8 + span * r[0] / n_src, 0, 8 + span * r[1] / n_src,
                           self.canvas.winfo_height())

    def update_playhead(self, frac):
        if not self.bars:
            return
        n = len(self.bars)
        new = int(frac * n)
        if new != self.played:
            bright, dim = self.colors()
            lo, hi = sorted((self.played, new))
            self.played = new
            for i in range(lo, min(hi, n)):
                self.canvas.itemconfigure(self.bars[i], fill=self._fill(i, bright, dim))
        x = 8 + frac * n * self.BAR
        self.canvas.coords(self.playhead, x, 0, x, self.canvas.winfo_height())

    def _seek(self, e):
        n = max(1, len(self.bars))
        self.app.seek((e.x - 8) / (n * self.BAR))

    def destroy(self):
        self.frame.destroy()


class VolumePopover:
    """Compact lanes: V opens a small volume slider under the button."""
    W = 220

    def __init__(self, app, lane):
        self.app, self.lane, self.root = app, lane, app.root
        on = lane.track.auto_on
        f = self.frame = ctk.CTkFrame(self.root, fg_color=POPOVER, border_color=BORDER_POP, border_width=1,
                                      corner_radius=10, width=self.W, height=44)
        f.grid_propagate(False)
        f.grid_columnconfigure(1, weight=1)
        f.grid_rowconfigure(0, weight=1)
        dimc = (lambda c: blend(c, POPOVER, 0.55)) if on else (lambda c: c)
        ctk.CTkLabel(f, text="Vol", font=font(11), text_color=MUTED, width=24).grid(row=0, column=0, padx=(12, 6))
        self.slider = ctk.CTkSlider(f, from_=0, to=100, number_of_steps=100, height=16, command=self.on_change,
                                    progress_color=dimc(lane.color), button_color=dimc(lane.color),
                                    button_hover_color=dimc(lane.color), fg_color=dimc(lane.dim),
                                    state="disabled" if on else "normal")
        self.slider.set(round(lane.track.volume * 100))
        self.slider.grid(row=0, column=1, sticky="ew")
        self.lbl = ctk.CTkLabel(f, text="Auto" if on else f"{round(lane.track.volume * 100)}%", width=38,
                                font=font(11, mono=True), text_color=MUTED, anchor="e")
        self.lbl.grid(row=0, column=2, padx=(6, 12))
        self.place()

    def on_change(self, v):
        self.lane.vol.set(v)
        self.lane.on_volume(v)
        self.lbl.configure(text=f"{int(round(v))}%")

    def place(self):
        r, a = self.root, self.lane.v_btn
        r.update_idletasks()
        x = a.winfo_rootx() - r.winfo_rootx() + a.winfo_width() / 2 - self.W / 2 + 40
        y = a.winfo_rooty() - r.winfo_rooty() + a.winfo_height() + 6
        self.app.fit_popover(self.frame, x, y)

    def is_open(self):
        return bool(self.frame.winfo_exists() and self.frame.winfo_ismapped())

    def close(self):
        if self.frame.winfo_exists():
            self.frame.destroy()
