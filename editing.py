"""Bars and beats on the timeline, and editing without touching the audio (part of App).

Timeline: minutes and seconds, or bars and beats. A song analysed by Notbanken brings its beats (they
are in its project), and then the timeline shows bars by itself; otherwise Beats uses a steady tempo.
The tempo next to the track count can always be typed: a steady beat at that tempo (from the song's
first bar, when it has beats); emptied, the song's own beats come back.

Editing: trim a track from either edge, split it with Alt+click, remove a part (click it, Delete).
All of it only changes which parts of a track are heard (engine.Track.segments): the audio is never
changed and never moves on the timeline, so dragging an edge back out brings the audio back.
Ctrl+Z undoes, Ctrl+Y (or Ctrl+Shift+Z) redoes, also a removed track.
"""
import struct
import sys
import tkinter as tk
import traceback

import beats
import engine
from theme import *  # noqa: F401,F403

MIN_PART = 0.02          # seconds: the shortest part a trim or a split leaves
SNAP_PX = 6              # an edge this close to its neighbour (or the track's end) snaps onto it
ALT_MASK = 0x20000 if sys.platform == "win32" else 0x0008


def alt_held(e):
    try:
        return bool(int(getattr(e, "state", 0)) & ALT_MASK)
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------------------
# The scissors mouse pointer (Alt over a track)
# ---------------------------------------------------------------------------

def _write_cur(img, path, hx, hy):
    """A Windows cursor file from a 32x32 RGBA image, hot spot at (hx, hy)."""
    w, h = img.size
    pixels = img.transpose(1).tobytes("raw", "BGRA")            # rows bottom-up
    mask = b"\x00" * (((w + 31) // 32) * 4 * h)
    head = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, len(pixels) + len(mask), 0, 0, 0, 0)
    data = head + pixels + mask
    entry = struct.pack("<BBBBHHII", w, h, 0, 0, hx, hy, len(data), 6 + 16)
    path.write_bytes(struct.pack("<HHH", 0, 2, 1) + entry + data)


def scissors_cursor():
    """The scissors pointer as a Tk cursor (made once, next to the settings), or a plain cross where
    that can't be done."""
    if sys.platform != "win32":
        return "crosshair"
    path = engine.DATA_DIR / "scissors.cur"
    try:
        if not path.exists():
            from PIL import Image, ImageDraw
            S = 128
            img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            # open scissors pointing up: the cut is where the blades meet the top
            blades = [((44, 104), (90, 12)), ((84, 104), (38, 12))]
            rings = [(44, 104), (84, 104)]
            for width, colour in ((22, (0, 0, 0, 255)), (10, (255, 255, 255, 255))):
                for a, b in blades:
                    d.line([a, b], fill=colour, width=width)
                for x, y in rings:
                    r = 16 + (width - 10) // 2
                    d.ellipse([x - r, y - r, x + r, y + r], outline=colour, width=width)
            d.ellipse([58, 54, 70, 66], fill=(0, 0, 0, 255))
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            _write_cur(img.resize((32, 32), Image.LANCZOS), tmp, 16, 3)
            tmp.replace(path)
        return ("@" + str(path),)            # a list of one: the folder name may have spaces
    except Exception:
        traceback.print_exc()
        return "crosshair"


class EditingMixin:
    def init_editing(self):
        self.timeline = "auto"   # "auto" = bars and beats when the song brings them, else "time" / "beats"
        self.song_meta = {}      # beats, downbeats, bpm, time_sig: from Notbanken; tempo: typed here
        self._meta_ver = 0
        self._grid = None
        self.history, self.redo_stack = [], []
        self.cut_sel = None      # (track, index of the selected part)
        self._scissors = None

    def reset_editing(self):
        self.timeline = "auto"
        self.set_song_meta({})
        self.history, self.redo_stack = [], []
        self.cut_sel = None

    # ----- timeline: time or bars and beats -----
    def set_song_meta(self, meta):
        m = {}
        try:
            if meta.get("beats"):
                m["beats"] = [float(x) for x in meta["beats"]]
                m["downbeats"] = [int(x) for x in meta.get("downbeats") or []]
            if meta.get("bpm"):
                m["bpm"] = float(meta["bpm"])
            if meta.get("time_sig"):
                m["time_sig"] = str(meta["time_sig"])
            if meta.get("tempo"):
                m["tempo"] = float(meta["tempo"])
        except (TypeError, ValueError, AttributeError):
            m = {}
        self.song_meta = m
        self._meta_ver += 1
        self._grid = None
        self.timeline_changed()

    def beats_on(self):
        if self.timeline == "beats":
            return True
        return self.timeline == "auto" and bool(self.song_meta.get("beats") or self.song_meta.get("bpm"))

    def grid(self):
        if self._grid is None:
            m = self.song_meta
            if m.get("tempo"):                  # typed here: steady, from the song's first bar
                start = 0.0
                if m.get("beats"):
                    song = beats.BeatGrid(m.get("beats"), m.get("downbeats"), None, m.get("time_sig"))
                    start = song.time_of(song.downs[0])
                self._grid = beats.BeatGrid(None, None, m["tempo"], m.get("time_sig"), start=start)
            else:
                self._grid = beats.BeatGrid(m.get("beats"), m.get("downbeats"), m.get("bpm"), m.get("time_sig"))
        return self._grid

    def toggle_timeline(self):
        self.timeline = "time" if self.beats_on() else "beats"
        self.timeline_changed()
        self._update_title()

    def timeline_changed(self):
        if not hasattr(self, "ruler"):
            return
        self.refresh_tempo()
        self.draw_ruler()
        self._update_positions()

    def position_label(self, src):
        """A place on the timeline (samples of the tracks) as the timeline shows it."""
        if self.beats_on():
            return beats.bar_text(self.grid(), src / engine.SR)
        return fmt_time(src / engine.SR / max(1e-6, self.player.speed))

    def position_text(self):
        p = self.player
        if not p.tracks:
            return "1.1 / 1" if self.beats_on() else "0:00 / 0:00"
        frac, n = p.position(), p.length()
        if self.beats_on():
            g, dur = self.grid(), p.source_length() / engine.SR
            return f"{beats.bar_text(g, frac * dur)} / {g.total_bars(dur)}"
        return f"{fmt_time(frac * n / engine.SR)} / {fmt_time(n / engine.SR)}"

    def tempo_text(self):
        g = self.grid()
        return f"{g.bpm:.0f}" if abs(g.bpm - round(g.bpm)) < 0.05 else f"{g.bpm:.1f}"

    def refresh_tempo(self):
        """Beats: the tempo next to the track count, which can always be typed."""
        box = getattr(self, "tempo_box", None)
        if box is None:
            return
        if not self.beats_on():
            box.grid_forget()
            return
        box.grid(row=0, column=1, padx=(0, 6))
        try:
            typing = self.root.focus_get() is self.tempo_entry._entry
        except (KeyError, tk.TclError):
            typing = False
        if not typing:
            self.tempo_var.set(self.tempo_text())

    def apply_tempo(self):
        """The tempo typed: a steady beat at it. Emptied: the song's own beats (or its BPM) again."""
        text = self.tempo_var.get().strip().replace(",", ".")
        meta = dict(self.song_meta)
        if not text:
            if meta.pop("tempo", None) is not None:
                self.set_song_meta(meta)
                self._update_title()
            self.tempo_var.set(self.tempo_text())
            return
        try:
            bpm = float(text)
        except ValueError:
            bpm = None
        if bpm is None or not 20 <= bpm <= 300:
            self.tempo_var.set(self.tempo_text())
            return
        if text != self.tempo_text():               # the same number back changes nothing
            self.set_song_meta({**meta, "tempo": bpm})
            self._update_title()
        self.tempo_var.set(self.tempo_text())

    # ----- parts of a track: trim, split, remove -----
    def lane_of(self, track):
        return next((l for l in self.lanes if l.track is track), None)

    def set_parts(self, track, segs):
        """What is heard of a track changed: the audio follows at once, and so does its lane."""
        track.set_segments(segs)
        if self.cut_sel and self.cut_sel[0] is track and self.cut_sel[1] >= len(track.segments):
            self.cut_sel = None
        lane = self.lane_of(track)
        if lane is not None:
            lane.parts_changed()

    def record(self, entry):
        self.history.append(entry)
        self.redo_stack.clear()
        self._update_title()

    def record_parts(self, track, before, after, what):
        if list(before) != list(after):
            self.record(("parts", track, list(before), list(after), what))

    def select_part(self, track, i=None):
        old, self.cut_sel = self.cut_sel, ((track, i) if track is not None and i is not None else None)
        for t in {x[0] for x in (old, self.cut_sel) if x}:
            lane = self.lane_of(t)
            if lane is not None:
                lane.draw_cuts()

    def split_at(self, track, src):
        """Alt+click: two parts where there was one, at exactly this place (samples of the track)."""
        m = MIN_PART * engine.SR
        segs = list(track.segments)
        for i, (a, b) in enumerate(segs):
            if a + m <= src <= b - m:
                p = int(round(src))
                after = segs[:i] + [(a, p), (p, b)] + segs[i + 1:]
                self.set_parts(track, after)
                self.record_parts(track, segs, after, "Split")
                return True
        return False

    def remove_part(self):
        """Delete: the selected part is no longer heard (drag a neighbour's edge, or undo, to bring it back)."""
        sel = self.cut_sel
        if not sel:
            return False
        track, i = sel
        segs = list(track.segments)
        if not 0 <= i < len(segs) or len(segs) < 2 or self.lane_of(track) is None:
            return False
        after = segs[:i] + segs[i + 1:]
        self.cut_sel = None
        self.set_parts(track, after)
        self.record_parts(track, segs, after, "Remove part")
        return True

    def _on_delete(self, e):
        if self._typing():
            return None
        return "break" if self.remove_part() else None

    # ----- undo / redo -----
    def _apply(self, entry, back):
        kind = entry[0]
        if kind == "parts":
            _, track, before, after, _ = entry
            self.set_parts(track, before if back else after)
        elif kind == "remove":
            _, index, track, colors, _ = entry
            if back:
                self._put_back(index, track, colors)
            else:
                lane = self.lane_of(track)
                if lane is not None:
                    self._take_out(lane)

    def undo(self):
        if not self.history:
            return False
        entry = self.history.pop()
        if entry[0] == "remove":
            self._hide_undo()
        self._apply(entry, back=True)
        self.redo_stack.append(entry)
        self.flash(f"Undone: {entry[-1]}", ms=2500)
        self._update_title()
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        entry = self.redo_stack.pop()
        self._apply(entry, back=False)
        self.history.append(entry)
        self.flash(f"Redone: {entry[-1]}", ms=2500)
        self._update_title()
        return True

    def _on_undo(self, e):
        if self._typing():
            return None
        return "break" if self.undo() else None

    def _on_redo(self, e):
        if self._typing():
            return None
        return "break" if self.redo() else None

    # ----- Alt: the scissors -----
    def scissors(self):
        if self._scissors is None:
            self._scissors = scissors_cursor()
            try:                                   # a cursor Tk can't load: the plain cross
                self.root.configure(cursor=self._scissors)
                self.root.configure(cursor="")
            except tk.TclError:
                self._scissors = "crosshair"
        return self._scissors

    def _alt_key(self, down):
        """Alt pressed or let go with the mouse resting over a track: the pointer changes at once."""
        try:
            x, y = self.root.winfo_pointerxy()
            w = self.root.winfo_containing(x, y)
        except (KeyError, tk.TclError):
            return None
        for lane in self.lanes:
            if w is lane.canvas:
                lane.canvas.configure(cursor=self.scissors() if down else "hand2")
        return None
