"""Tracks in the main window: adding files, lanes, selection, reordering, track height, volume automation
and the ruler."""
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk

import editing
import engine
import project
import settings
from theme import *  # noqa: F401,F403
from widgets import ForkSwitch, MasterFader, ctrl_reset  # noqa: F401
from lane import Lane, VolumePopover  # noqa: F401


class TracksMixin:
    """Track handling (part of App)."""

    # ----- files -----
    def open_dialog(self):
        exts = " ".join("*" + e for e in sorted(engine.AUDIO_EXTS))
        projs = " ".join("*" + e for e in project.EXTS)
        paths = filedialog.askopenfilenames(
            parent=self.root, title="Open audio files or a project", initialdir=self.last_dir,
            filetypes=[("Audio files and projects", exts + " " + projs), ("Audio files", exts),
                       ("NiSH Player projects", projs), ("All files", "*.*")])
        if paths:
            self.open_paths(paths)

    def open_paths(self, paths):
        """Audio files are added; a project file replaces the workspace."""
        projects = [p for p in paths if project.is_project(p)]
        if projects:
            self.open_project(projects[0])
        audio = [p for p in paths if not project.is_project(p)]
        if audio:
            self.add_files(audio)

    def _on_drop(self, event):
        self._drop_highlight(False)
        paths = self.root.tk.splitlist(event.data)
        pop = self.split_pop
        if pop is not None and pop.is_open() and pop.accepts_drop(paths):
            return event.action        # the Split dialog takes the file to split
        self.open_paths(paths)
        return event.action

    def add_files(self, paths, names=None, prefer_names=False):
        """names: optional {path: track name} for files that have no saved name yet
        (prefer_names: these names win, as when opening a project)."""
        files = []
        for p in paths:
            p = Path(p)
            if p.is_dir():
                files += sorted(q for q in p.iterdir() if q.suffix.lower() in engine.AUDIO_EXTS)
            elif p.suffix.lower() in engine.AUDIO_EXTS:
                files.append(p)
        have = {str(Path(l.track.path).resolve()) for l in self.lanes}
        files = [f for f in dict.fromkeys(files) if str(f.resolve()) not in have]
        if not files:
            if paths:
                self.flash("Those files are already loaded or aren't audio files.")
            return
        self.last_dir = str(files[0].parent)
        self.loading += len(files)
        self._draw_drop()
        labels = engine.load_labels()
        names = {str(Path(k).resolve()): v for k, v in (names or {}).items()}

        def work():  # decoded side by side, handed over in file order so the lanes keep that order
            workers = max(1, min(len(files), os.cpu_count() or 2, 4))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                jobs = [pool.submit(engine.decode, f) for f in files]
                for f, job in zip(files, jobs):
                    key = str(f.resolve())
                    try:
                        audio = job.result()
                        name = ((names.get(key) or labels.get(key)) if prefer_names
                                else (labels.get(key) or names.get(key)))
                        self.events.put(("loaded", f, audio, name))
                    except Exception as e:
                        self.events.put(("load_error", f, str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _add_track(self, path, audio, label):
        track = engine.Track(path, audio, label)
        lane = Lane(self, self.lanes_box, track, TRACK_COLORS[len(self.lanes) % len(TRACK_COLORS)])
        self.lanes.append(lane)
        self.player.add(track)
        if self.selected is None:
            self.select(lane)
        t = (self._restore or {}).get("tracks", {}).get(str(Path(path).resolve()))
        if t:
            lane.vol.set(round(t.get("volume", 1.0) * 100))
            lane.on_volume(round(t.get("volume", 1.0) * 100))
            track.mute, track.solo = bool(t.get("mute")), bool(t.get("solo"))
            a = t.get("automation")
            if isinstance(a, dict) and a.get("points"):
                try:
                    lane.set_automation(bool(a.get("on")), [(float(x), float(y)) for x, y in a["points"]])
                except (TypeError, ValueError):
                    pass
            if t.get("segments") is not None:
                try:
                    self.set_parts(track, [(float(x) * engine.SR, float(y) * engine.SR) for x, y in t["segments"]])
                except (TypeError, ValueError):
                    pass
            self.refresh_lanes()
        self.refresh_all()
        if self.auto and not (self._restore and self.auto_result):
            self.start_analysis()
        self._update_busy()

    # ----- track height (one for all lanes), compact mode -----
    def set_track_height(self, h, save=False):
        h = int(max(Lane.H_MIN, min(Lane.H_MAX, round(h))))
        if h != self.track_h:
            if self.track_h >= Lane.H_COMPACT and h < Lane.H_COMPACT:
                self.close_vol_pop()
            self.track_h = h
            for lane in self.lanes:
                lane.set_height(h)
            self._style_compact()
        if save:
            settings.put("track_height", self.track_h)
            if self.track_h >= Lane.H_COMPACT:
                self.prev_h = self.track_h
                settings.put("track_height_prev", self.prev_h)

    def toggle_compact(self):
        """Smallest height, and back to the previous height."""
        if self.track_h < Lane.H_COMPACT:
            prev = self.prev_h if isinstance(self.prev_h, int) and self.prev_h >= Lane.H_COMPACT else Lane.H_DEF
            self.set_track_height(prev, save=True)
        else:
            self.prev_h = self.track_h
            settings.put("track_height_prev", self.prev_h)
            self.set_track_height(Lane.H_MIN, save=True)

    def _style_compact(self):
        if not hasattr(self, "compact_btn"):
            return
        on = self.track_h < Lane.H_COMPACT
        self.compact_btn.configure(image=icon("compact", ACCENT_TXT if on else SOFT, 14),
                                   fg_color=ACCENT_TINT if on else BTN, border_color=ACCENT if on else BORDER2,
                                   hover_color=ACCENT_TINT_HOVER if on else BTN_HOVER)

    def resize_start(self, lane, e):
        self._resize = (e.y_root, self.track_h, lane)
        self.hide_auto_tip()
        lane.line.configure(fg_color=ACCENT, height=2)
        self._show_resize_hint(lane)

    def resize_move(self, e):
        if not self._resize:
            return
        y0, h0, lane = self._resize
        # the mouse moves in screen pixels; heights are before Windows display scaling
        scale = ctk.ScalingTracker.get_widget_scaling(self.root)
        self.set_track_height(h0 + (e.y_root - y0) / scale)
        self._show_resize_hint(lane)

    def resize_end(self):
        if not self._resize:
            return
        lane = self._resize[2]
        self._resize = None
        if lane.frame.winfo_exists():
            lane.line.configure(fg_color=BORDER, height=1)
        if self._resize_hint is not None and self._resize_hint.winfo_exists():
            self._resize_hint.place_forget()
        self.set_track_height(self.track_h, save=True)

    def _show_resize_hint(self, lane):
        r = self.root
        if self._resize_hint is None or not self._resize_hint.winfo_exists():
            self._resize_hint = ctk.CTkLabel(r, text="", font=font(11, "bold", True), fg_color=ACCENT,
                                             text_color=ACCENT_TXT, corner_radius=10, height=20)
        self._resize_hint.configure(text=f"  ↕ {self.track_h} px · all tracks  ")
        r.update_idletasks()
        edge = lane.frame if getattr(lane, "lux", False) else lane.line     # Lux: the card's bottom
        x = edge.winfo_rootx() - r.winfo_rootx() + HEAD_W / 2
        y = edge.winfo_rooty() - r.winfo_rooty() + (edge.winfo_height() if edge is lane.frame else 0) - 9
        place_px(self._resize_hint, x, y, anchor="center")
        self._resize_hint.lift()

    def toggle_vol_pop(self, lane):
        self.select(lane)
        same = self.vol_pop is not None and self.vol_pop.lane is lane and self.vol_pop.is_open()
        self.close_vol_pop()
        if not same:
            self.vol_pop = VolumePopover(self, lane)
            lane.refresh_v()

    def close_vol_pop(self):
        pop, self.vol_pop = self.vol_pop, None
        if pop is not None:
            pop.close()
            if pop.lane in self.lanes:
                pop.lane.refresh_v()

    def _click_anywhere(self, e):
        """A click outside a text field takes the keyboard back to the window (a track name or link
        field kept it, so the space bar stopped playing); and it closes the volume popover."""
        try:
            w = e.widget
            if not isinstance(w, (tk.Entry, tk.Text)) and isinstance(self.root.focus_get(), tk.Entry):
                self.root.focus_set()
        except (KeyError, tk.TclError, AttributeError):
            pass
        pop = self.vol_pop
        if pop is None or not pop.is_open():
            return
        w = e.widget
        try:
            path = str(w)
        except Exception:
            return
        if path.startswith(str(pop.frame)) or path.startswith(str(pop.lane.v_btn)):
            return
        self.close_vol_pop()

    def volume_changed(self, lane):
        pop = self.vol_pop
        if pop is not None and pop.lane is lane and pop.is_open():
            pop.lbl.configure(text=f"{round(lane.track.volume * 100)}%")

    def automation_changed(self, lane):
        """Automation edited or switched: the popover and the window title (unsaved •) follow."""
        pop = self.vol_pop
        if pop is not None and pop.lane is lane:
            self.close_vol_pop()
        self._update_title()

    def show_auto_tip(self, lane, x, y, text):
        """Value tip over an automation point: popover background, border in the track colour."""
        self.show_tip_at(lane.canvas, x, y, text, lane.color)

    def show_tip_at(self, c, x, y, text, color):
        r = self.root
        if self.auto_tip is None or not self.auto_tip.winfo_exists():
            self.auto_tip = tk.Label(r, text="", font=(MONO, 9), bg=POPOVER, fg=TEXT, padx=7, pady=2,
                                     highlightthickness=1, bd=0)
        tip = self.auto_tip
        tip.configure(text=text, highlightbackground=color, highlightcolor=color)
        tip.place(x=c.winfo_rootx() - r.winfo_rootx() + x, y=c.winfo_rooty() - r.winfo_rooty() + y - 10,
                  anchor="s")
        tip.lift()

    def hide_auto_tip(self):
        if self.auto_tip is not None and self.auto_tip.winfo_exists():
            self.auto_tip.place_forget()

    # ----- selection, exclusive solo, reordering -----
    def select(self, lane):
        if self.selected is lane:
            return
        if self.selected is not None and self.selected in self.lanes:
            self.selected.set_selected(False)
        self.selected = lane
        if lane is not None:
            lane.set_selected(True)

    def solo_only(self, lane):
        """Solo just this track (Ctrl+click on S). Again on the only solo turns it off."""
        self.select(lane)
        only = lane.track.solo and not any(l.track.solo for l in self.lanes if l is not lane)
        for l in self.lanes:
            l.track.solo = (l is lane) and not only
        self.refresh_lanes()

    def drag_start(self, lane, e):
        self.select(lane)
        self._drag = lane
        lane.grip.configure(image=icon("grip", ACCENT, 14))

    def drag_move(self, lane, e):
        if self._drag is not lane:
            return
        y = e.y_root
        i = self.lanes.index(lane)
        target = i
        for j, other in enumerate(self.lanes):
            top = other.frame.winfo_rooty()
            mid = top + other.frame.winfo_height() / 2
            if j < i and y < mid:
                target = j
                break
            if j > i and y > mid:
                target = j
        if target != i:
            self.move_lane(lane, target)

    def drag_end(self, lane, e):
        self._drag = None
        lane.grip.configure(image=icon("grip", GRIP, 14))

    def move_lane(self, lane, index):
        self.lanes.remove(lane)
        self.lanes.insert(index, lane)
        with self.player.lock:
            self.player.tracks = [l.track for l in self.lanes]
        for i, l in enumerate(self.lanes):
            l.frame.grid(row=i, column=0, sticky="ew")

    def _selected_key(self, action):
        if self._typing() or self.selected is None or self.selected not in self.lanes:
            return None
        action(self.selected)
        return "break"

    def remove_lane(self, lane):
        index, colors = self._take_out(lane)
        self.record(("remove", index, lane.track, colors, f"{lane.track.label} removed"))
        self._show_undo(f"{lane.track.label} removed")

    def _take_out(self, lane):
        """The lane goes; its track (with everything set on it) is kept for Undo."""
        if self.vol_pop is not None and self.vol_pop.lane is lane:
            self.close_vol_pop()
        self.hide_auto_tip()
        if self.selected is lane:
            self.selected = None
        if self.cut_sel and self.cut_sel[0] is lane.track:
            self.cut_sel = None
        index = self.lanes.index(lane)
        self.player.remove(lane.track)
        lane.destroy()
        self.lanes.remove(lane)
        self.refresh_all()
        if self.auto:
            self.start_analysis()
        return index, (lane.color, lane.dim)

    # ----- undo a removed track -----
    UNDO_MS = 8000

    def _show_undo(self, text):
        """A small notice over the bottom of the tracks: '<Track> removed   Undo' (also Ctrl+Z)."""
        self._hide_undo()
        t = self.undo_toast = ctk.CTkFrame(self.root, fg_color=POPOVER, border_color=BORDER_POP, border_width=1,
                                           corner_radius=10)
        ctk.CTkLabel(t, text=text, font=font(13), text_color=TEXT2).pack(side="left", padx=(14, 10), pady=8)
        ctk.CTkButton(t, text="Undo", width=64, height=28, corner_radius=6, font=font(13, "bold"),
                      fg_color="transparent", hover_color=BTN_HOVER, text_color=ACCENT_SOFT,
                      command=self.undo_remove).pack(side="left", padx=(0, 8), pady=6)
        self.root.update_idletasks()
        box = self.lanes_box.master
        x = box.winfo_rootx() - self.root.winfo_rootx() + box.winfo_width() / 2
        y = box.winfo_rooty() - self.root.winfo_rooty() + box.winfo_height() - 14
        place_px(t, x, y, anchor="s")
        t.lift()
        self._undo_job = self.root.after(self.UNDO_MS, self._hide_undo)

    def _hide_undo(self):
        job, self._undo_job = getattr(self, "_undo_job", None), None
        if job is not None:
            self.root.after_cancel(job)
        t, self.undo_toast = getattr(self, "undo_toast", None), None
        if t is not None and t.winfo_exists():
            t.destroy()

    def undo_remove(self):
        """The notice's Undo: the last removed track back where it was, as it was (volume, mute, solo,
        automation, its parts)."""
        self._hide_undo()
        for k in range(len(self.history) - 1, -1, -1):
            if self.history[k][0] == "remove":
                entry = self.history.pop(k)
                self._apply(entry, back=True)
                self.redo_stack.append(entry)
                self._update_title()
                return True
        return False

    def _put_back(self, index, track, colors):
        if tuple(colors) not in [tuple(c) for c in TRACK_COLORS]:      # removed before a theme change
            colors = TRACK_COLORS[index % len(TRACK_COLORS)]
        lane = Lane(self, self.lanes_box, track, colors)
        index = min(index, len(self.lanes))
        self.lanes.insert(index, lane)
        self.player.add(track)
        with self.player.lock:
            self.player.tracks = [l.track for l in self.lanes]
        lane.vol.set(round(track.volume * 100))
        lane.on_volume(round(track.volume * 100))
        if track.auto_pts:
            lane.set_automation(track.auto_on, track.auto_pts)
        self.select(lane)
        self.refresh_all()
        if self.auto:
            self.start_analysis()
        return lane

    def clear_all(self):
        self._hide_undo()
        self.reset_editing()
        self.close_vol_pop()
        self.hide_auto_tip()
        self.player.clear()
        self.selected = None
        for lane in self.lanes:
            lane.destroy()
        self.lanes = []
        self.auto_result = None
        self.sections = []          # they belong to the song that was open
        self.refresh_all()
        self._style_fine()

    def refresh_all(self):
        for i, lane in enumerate(self.lanes):
            lane.frame.grid(row=i, column=0, sticky="ew", pady=(0, 8) if getattr(lane, "lux", False) else 0)
        if self.lanes:
            self.empty.grid_forget()
            n = len(self.lanes)
            self.count_lbl.configure(text=f"{n} TRACK{'S' if n > 1 else ''}")
            self.song_lbl.configure(text=engine.song_name([l.track.path for l in self.lanes]))
            self.song_sep.pack(side="left")
            self.song_lbl.pack(side="left")
        else:
            self.empty.grid(row=0, column=0, pady=60)
            self.count_lbl.configure(text="NO TRACKS")
            self.song_sep.pack_forget()
            self.song_lbl.pack_forget()
        self.refresh_lanes()
        self.draw_ruler()
        self._update_hero()
        self._draw_drop()
        self.root.after_idle(self._fit_scrollbar)

    def refresh_lanes(self):
        gains = self.player.gains()
        for lane, g in zip(self.lanes, gains):
            lane.refresh_buttons()
            lane.set_silent(g <= 0)

    def _ruler_span(self):
        if not self.lanes:
            return 1
        return max(1, len(self.lanes[0].bars) * Lane.BAR)

    def _x_to_src(self, x):
        n = self.player.source_length()
        return max(0.0, min(1.0, (x - 8) / self._ruler_span())) * n

    def _src_to_x(self, p):
        n = self.player.source_length() or 1
        return 8 + self._ruler_span() * p / n

    def ruler_scale(self):
        """Windows display scaling: the ruler is drawn for 100 % and stretched up and down to it (its
        text already grows with the scaling)."""
        try:
            return ctk.ScalingTracker.get_widget_scaling(self.root)
        except Exception:
            return 1.0

    def draw_ruler(self):
        self._draw_ruler()
        s = self.ruler_scale()
        if abs(s - 1) > 0.01:
            self.ruler.scale("all", 0, 0, 1, s)

    def _draw_ruler(self):
        c = self.ruler
        c.delete("all")
        n = self.player.length()
        if not n or not self.lanes:
            return
        span = self._ruler_span()
        dur = n / engine.SR
        r = self.player.region
        if r:   # the loop area, behind the time marks
            on = self.player.loop
            x0, x1 = self._src_to_x(r[0]), self._src_to_x(r[1])
            c.create_rectangle(x0, 2, x1, 29, width=0, fill=ACCENT_BAND if on else RANGE_IDLE)
            edge = ACCENT if on else CONTROL
            c.create_line(x0, 2, x0, 29, fill=edge, width=2)
            c.create_line(x1, 2, x1, 29, fill=edge, width=2)
            if on:   # the fades, as slopes at both ends
                fw = (x1 - x0) * engine.loop_fade_len(r[0], r[1], self.player.loop_fade) / max(1, r[1] - r[0])
                if fw >= 1:
                    c.create_line(x0, 29, x0 + fw, 3, fill=ACCENT_SOFT, width=1)
                    c.create_line(x1 - fw, 3, x1, 29, fill=ACCENT_SOFT, width=1)
            busy = [(x0 - 4, x0 + 4), (x1 - 4, x1 + 4)]       # the loop's edges
        else:
            busy = []
        # song sections (Verse, Chorus ... from Notbanken): names along the top, click one to loop it
        self._section_hits = []
        secs = self._sections()
        last_end = -1e9
        for i, sec in enumerate(secs):
            x = self._src_to_x(sec["t"] * engine.SR)
            c.create_line(x, 2, x, 29, fill=BORDER2)
            name = str(sec.get("label", ""))
            nw = c.tk.call("font", "measure", (MONO, 8), name)
            nxt = self._src_to_x(secs[i + 1]["t"] * engine.SR) if i + 1 < len(secs) else 8 + span
            if x + 3 > last_end and x + 3 + nw < nxt - 2:
                c.create_text(x + 3, 8, text=name, anchor="w", fill=MUTED, font=(MONO, 8))
                last_end = x + 3 + nw + 6
            self._section_hits.append((x, nxt, i))
        time_y = 20 if secs else 14
        if self.beats_on():
            self._draw_bars(c, span, time_y, busy)
            self._ruler_len = self._ruler_key()
            return
        step = next((s for s in (5, 10, 15, 20, 30, 60, 120, 300) if dur / s <= 9), 600)
        t = 0
        while t <= dur:
            x = 8 + span * t / dur
            c.create_line(x, 23, x, 29, fill=BORDER2)
            txt = fmt_time(t)
            tw = c.tk.call("font", "measure", (MONO, 9), txt)
            # a time mark is left out where it would run into the loop's label or edges
            if not any(x + 3 < b1 and x + 3 + tw > b0 for b0, b1 in busy):
                c.create_text(x + 3, time_y, text=txt, anchor="w", fill=MUTED, font=(MONO, 9))
            t += step
        self._ruler_len = self._ruler_key()

    def _draw_bars(self, c, span, y, busy):
        """Bars and beats: a mark on every bar (a small one on every beat when there is room), bar
        numbers as often as they fit."""
        g = self.grid()
        dur = self.player.source_length() / engine.SR
        if dur <= 0:
            return
        px = span / dur                                    # pixels per second
        bar_s = 60.0 / g.bpm * g.per_bar
        every = next((k for k in (1, 2, 4, 8, 16, 32, 64) if bar_s * k * px >= 30), 128)
        if 60.0 / g.bpm * px >= 7:
            for t in g.beat_times(0.0, dur):
                x = 8 + t * px
                c.create_line(x, 26, x, 29, fill=BORDER2)
        for t, bar in g.bars(0.0, dur):
            x = 8 + t * px
            c.create_line(x, 21, x, 29, fill=CONTROL2 if (bar - 1) % every == 0 else BORDER2)
            if (bar - 1) % every:
                continue
            txt = str(bar)
            tw = c.tk.call("font", "measure", (MONO, 9), txt)
            if not any(x + 3 < b1 and x + 3 + tw > b0 for b0, b1 in busy):
                c.create_text(x + 3, y, text=txt, anchor="w", fill=MUTED, font=(MONO, 9))

    def _sections(self):
        """The project's sections that start inside the song, in time order ("_i": the index in
        self.sections)."""
        dur = self.player.source_length() / engine.SR
        out = []
        for i, s in enumerate(getattr(self, "sections", None) or []):
            try:
                t = float(s["t"])
            except (KeyError, TypeError, ValueError):
                continue
            if 0 <= t < dur:
                out.append({**s, "t": t, "_i": i})
        return sorted(out, key=lambda s: s["t"])

    def _section_at(self, x, y):
        """The section whose name strip (the top of the ruler) is under the mouse, or None."""
        if y > 13 * self.ruler_scale() or self._ruler_hit(x) in ("a", "b"):
            return None
        for x0, x1, i in getattr(self, "_section_hits", []):
            if x0 <= x < x1:
                return i
        return None

    def loop_section(self, i):
        """Loop section i, from its start to where the next one starts (or the end)."""
        secs = self._sections()
        if not 0 <= i < len(secs):
            return
        start = secs[i]["t"] * engine.SR
        end = secs[i + 1]["t"] * engine.SR if i + 1 < len(secs) else self.player.source_length()
        self.player.set_region(start, end)
        if not self.player.loop:
            self.toggle_loop()
        self.refresh_region()
        self.seek(start / max(1, self.player.source_length()))

    def _ruler_key(self):
        """What the ruler depends on; it is redrawn when this changes (also the waveform width, which
        is only known once the first lane has been laid out)."""
        p = self.player
        return (p.length(), p.region, p.loop, p.loop_fade, self._ruler_span(),
                self._sections_ver, self.beats_on(), self._meta_ver)

    def refresh_region(self):
        self.draw_ruler()
        for lane in self.lanes:
            lane.update_band()

    def _ruler_hit(self, x):
        r = self.player.region
        if not r:
            return None
        x0, x1 = self._src_to_x(r[0]), self._src_to_x(r[1])
        if abs(x - x0) < 7:
            return "a"
        if abs(x - x1) < 7:
            return "b"
        if x0 < x < x1:
            return "move"
        return None

    def _ruler_hint(self):
        try:
            x = self.ruler.winfo_pointerx() - self.ruler.winfo_rootx()
            y = self.ruler.winfo_pointery() - self.ruler.winfo_rooty()
        except tk.TclError:
            return None
        if not self.lanes:
            return None
        if self._section_at(x, y) is not None:
            return "Click: loop it  ·  Drag: move it  ·  Double-click: rename  ·  Right-click: more"
        return "Drag: mark a loop  ·  Right-click: add a section  ·  Ctrl+click: time or bars"

    def _ruler_hover(self, e):
        if self._section_at(e.x, e.y) is not None:
            self.ruler.configure(cursor="sb_h_double_arrow" if self._rdrag else "hand2")
            return
        hit = self._ruler_hit(e.x)
        self.ruler.configure(cursor={"a": "sb_h_double_arrow", "b": "sb_h_double_arrow", "move": "fleur"
                                     }.get(hit, "xterm"))

    def _ruler_press(self, e):
        if not self.lanes:
            return
        self._rdrag = {"x": e.x, "hit": self._ruler_hit(e.x), "region": self.player.region, "moved": False,
                       "section": self._section_at(e.x, e.y)}

    def _ruler_drag(self, e):
        d = self._rdrag
        if not d:
            return
        if not d["moved"] and abs(e.x - d["x"]) < 4:
            return
        d["moved"] = True
        if d.get("section") is not None:
            self._move_section(d, e)
            return
        hit, r = d["hit"], d["region"]
        free = editing.alt_held(e)                      # Alt: no snapping to the beats

        def at(x):
            return self.snap_src(self._x_to_src(x), free=free)
        if hit == "a":
            self.player.set_region(at(e.x), r[1])
        elif hit == "b":
            self.player.set_region(r[0], at(e.x))
        elif hit == "move":
            delta = self._x_to_src(e.x) - self._x_to_src(d["x"])
            delta = self.snap_src(r[0] + delta, free=free) - r[0]
            n = self.player.source_length()
            delta = max(-r[0], min(n - r[1], delta))
            self.player.set_region(r[0] + delta, r[1] + delta)
        else:
            self.player.set_region(at(d["x"]), at(e.x))
        self.refresh_region()

    def _move_section(self, d, e):
        """Drag a section along the ruler: onto bar lines (Shift: any beat; Alt: anywhere), never past
        its neighbours."""
        secs = self._sections()
        vis = d["section"]
        if not 0 <= vis < len(secs):
            return
        if "before" not in d:
            d["before"] = [dict(s) for s in self.sections]
        src = self.snap_src(self._x_to_src(e.x), bars=not editing.shift_held(e), free=editing.alt_held(e))
        t = src / engine.SR
        lo = secs[vis - 1]["t"] + 0.05 if vis > 0 else 0.0
        hi = secs[vis + 1]["t"] - 0.05 if vis + 1 < len(secs) else self.player.source_length() / engine.SR - 0.05
        t = max(lo, min(hi, t))
        self.sections[secs[vis]["_i"]]["t"] = round(t, 3)
        self._sections_ver += 1
        self.draw_ruler()
        x = self._src_to_x(t * engine.SR)
        self.show_tip_at(self.ruler, x, 4, f"{secs[vis]['label']}  {self.position_label(t * engine.SR)}", ACCENT)

    def _ruler_release(self, e):
        d, self._rdrag = self._rdrag, None
        if not d:
            return
        if "before" in d:                                # a section was moved: one step to undo
            self.hide_auto_tip()
            after = [dict(s) for s in self.sections]
            self.sections = d["before"]
            self.set_sections(after, "Move section")
            return
        if not d["moved"]:
            if d.get("section") is not None:
                self.loop_section(d["section"])
            else:
                self.seek(self._x_to_src(e.x) / max(1, self.player.source_length()))

    def _ruler_double(self, e):
        """Double-click on a section's name renames it; inside the loop area (or on its edges) it removes
        the loop."""
        vis = self._section_at(e.x, getattr(e, "y", 99))
        if vis is not None:
            j = self.section_index(vis)
            self.ask_section_name(e.x, editing.base_label(self.sections[j]["label"]),
                                  lambda v: self.rename_section(j, v))
            return "break"
        if self._ruler_hit(e.x):
            self.player.set_region(None, None)
            self.refresh_region()
