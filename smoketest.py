"""GUI smoke test, used by the GitHub build:  NiSHPlayer.exe --gui-smoketest <folder>

Makes a small test song, loads it, clicks through every control, exports, and writes
gui_smoketest.txt (plus screenshots) to <folder>. Exit code 0 = passed.
"""
import faulthandler
import json
import os
import sys
import time
import traceback
from pathlib import Path

import numpy as np

import engine
from theme import cents_text, AMBER_BORDER

HANG_S = int(os.environ.get("NISH_HANG_S", 300))   # watchdog limit for one step (the AI split yields while it works)


def make_song(folder, seconds=8.0, a_hz=436.8):
    """Three 'stems' of a little song tuned to A = 436.8 Hz (about 13 cents flat)."""
    sr = engine.SR
    t = np.arange(int(seconds * sr)) / sr
    note = lambda s: a_hz * 2 ** (s / 12)
    chord = sum(np.sin(2 * np.pi * note(s) * t) for s in (-9, -5, -2, 0)) * 0.15
    mel = np.zeros_like(t)
    for i, s in enumerate([0, 2, 3, 5, 7, 5, 3, 2]):
        seg = (t >= i * seconds / 8) & (t < (i + 1) * seconds / 8)
        mel[seg] = 0.35 * np.sin(2 * np.pi * note(s + 12) * t[seg])
    drums = np.random.default_rng(1).standard_normal(len(t)) * 0.4 * (np.mod(t, 0.5) < 0.06)
    paths = []
    Path(folder).mkdir(parents=True, exist_ok=True)
    for name, sig in (("My Song_VOX.wav", mel), ("My Song_DRM.wav", drums), ("My Song_OTH.wav", chord)):
        p = Path(folder) / name
        engine._encode(np.stack([sig, sig], 1).astype(np.float32), p, "WAV")
        paths.append(p)
    return paths


def run(app, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    import project
    import settings
    import updater
    import splitter
    settings.FILE = out / "settings.json"     # don't touch the real user settings,
    splitter.SETTINGS_FILE = out / "split.json"   # Split choices
    engine.LABELS_FILE = out / "labels.json"      # or track names
    app.ask_save_changes = lambda: False       # never block on a real "Save changes?" box
    report = out / "gui_smoketest.txt"
    lines = []

    def log(msg):
        lines.append(msg)
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    current = {"name": "load the test song"}

    def section(name):
        current["name"] = name

    # Watchdog: if the test makes no progress for HANG_S seconds (a stuck dialog, a deadlock), write
    # where every thread is to the report and exit, instead of hanging until the build times out.
    hang_log = open(report.with_name("gui_smoketest_hang.txt"), "w", encoding="utf-8")

    def watchdog():
        hang_log.seek(0)
        hang_log.truncate()
        hang_log.write(f"HANG in section '{current['name']}': no progress for {HANG_S} s. Threads:\n")
        hang_log.flush()
        faulthandler.dump_traceback_later(HANG_S, exit=True, file=hang_log)

    def watchdog_off():          # finished or failed normally: no hang file left behind
        faulthandler.cancel_dump_traceback_later()
        hang_log.close()
        Path(hang_log.name).unlink(missing_ok=True)

    def shot(name):
        try:
            from PIL import ImageGrab
            r = app.root
            r.update()
            x, y = r.winfo_rootx(), r.winfo_rooty()
            img = ImageGrab.grab(bbox=(x, y, x + r.winfo_width(), y + r.winfo_height()), all_screens=True)
            img.save(out / f"{name}.png")
        except Exception as e:
            log(f"(screenshot {name} skipped: {e})")


    def probe_heights(tag):
        """Every lane is exactly the track height (times the display scaling), its controls fit, and
        the waveform fills it; at every height from the smallest to the largest."""
        import customtkinter as ctk
        scale = ctk.ScalingTracker.get_widget_scaling(app.root)
        h0 = app.track_h
        bad = []
        for h in (44, 52, 63, 64, 80, 92, 140, 200):
            app.set_track_height(h)
            yield 0.25
            for ln in app.lanes:
                want = round(h * scale)
                fh, hh, ch = ln.frame.winfo_height(), ln.head.winfo_height(), ln.canvas.winfo_height()
                low = max((c.winfo_y() + c.winfo_height() for c in ln.head.winfo_children()
                           if c.winfo_ismapped()), default=0)
                if abs(fh - want) > 3 or low > hh + 1 or ch < hh - 2:
                    bad.append((h, ln.track.label, f"frame {fh} want {want}", f"head {hh}", f"wave {ch}",
                                f"controls to {low}"))
        log(f"{tag} heights x{scale}: {'all ok' if not bad else bad[:6]}")
        app.set_track_height(h0, save=True)
        yield 0.2
        assert not bad, bad

    def fit_check(tag):
        """Nothing outside the window or squeezed smaller than it wants to be, and nothing to scroll
        except the list of tracks."""
        import customtkinter as ctk
        import tkinter as tk
        r = app.root
        r.update_idletasks()
        W, H = r.winfo_width(), r.winfo_height()
        lanes = str(app.lanes_box)
        bad = []

        def walk(w):
            for c in w.winfo_children():
                try:
                    if not c.winfo_viewable():
                        continue
                    x, y = c.winfo_rootx() - r.winfo_rootx(), c.winfo_rooty() - r.winfo_rooty()
                    cw, ch = c.winfo_width(), c.winfo_height()
                except Exception:
                    continue
                in_lanes = str(c).startswith(lanes)
                name = f"{type(c).__name__} {str(c)[-40:]}"
                par = c.master
                cut = False
                if not in_lanes and par is not r and not isinstance(par, tk.Canvas):     # inside its box?
                    px, pw = par.winfo_rootx() - r.winfo_rootx(), par.winfo_width()
                    cut = x + cw > px + pw + 2 or x < px - 2
                if cut:
                    bad.append(("cut off by its box", name, x, cw, px, pw))
                elif x + cw > W + 2 or x < -2:
                    bad.append(("off the side", name, x, cw, W))
                elif not in_lanes and (y + ch > H + 2):
                    bad.append(("below the window", name, y, ch, H))
                elif isinstance(c, (ctk.CTkButton, ctk.CTkLabel, ctk.CTkEntry, ctk.CTkSegmentedButton)) \
                        and (cw + 3 < c.winfo_reqwidth() or ch + 3 < c.winfo_reqheight()):
                    bad.append(("squeezed", name, cw, c.winfo_reqwidth(), ch, c.winfo_reqheight()))
                walk(c)
        walk(r)
        tune = getattr(app, "tune_scroll", None)
        if tune is not None and tune.winfo_viewable():
            need, have = tune.winfo_reqheight(), tune._parent_canvas.winfo_height()
            if need > have + 2:
                bad.append(("Speed & Pitch panel scrolls", need, have))
        log(f"{tag}: window {W}x{H}: {'everything fits' if not bad else bad[:8]}")
        return bad

    def layout_now():
        """Where every visible widget is and how big (the tracks' inside included)."""
        r = app.root
        r.update_idletasks()
        out = {}

        import customtkinter as ctk
        whole = (ctk.CTkLabel, ctk.CTkButton, ctk.CTkEntry, ctk.CTkSlider, ctk.CTkSwitch, ctk.CTkSegmentedButton)

        def walk(w):
            for c in w.winfo_children():
                try:
                    if not c.winfo_viewable() or c.winfo_manager() == "place":    # overlays: laid over
                        continue
                    out[str(c)] = (c.winfo_rootx(), c.winfo_rooty(), c.winfo_width(), c.winfo_height())
                except Exception:
                    continue
                if not isinstance(c, whole):               # a field, not the text inside it
                    walk(c)
        walk(r)
        return out

    def steady(tag):
        """Changing numbers, hovering and clicking moves nothing: every control keeps its place and size.
        Returns what moved (a widget, the action, before and after)."""
        bad = []
        names = {}
        for attr in ("time_lbl", "speed_val", "pitch_val", "fine_val", "master_db", "fade_val", "tempo_entry",
                     "loop_btn", "play_btn"):
            w = getattr(app, attr, None)
            if w is not None:
                names[str(w)] = attr
        lane = app.lanes[0]
        for attr in ("vol_lbl", "remove_btn", "mute_btn", "solo_btn", "auto_btn", "name", "caption", "vol"):
            names[str(getattr(lane, attr))] = "track " + attr

        def label(k):
            hit = max((n for n in names if k == n or k.startswith(n + ".")), key=len, default=None)
            return names[hit] if hit else k[-50:]

        def check(what, do, undo):
            before = layout_now()
            do()
            after = layout_now()
            undo()
            moved = [(label(k), before[k], after[k]) for k in before if k in after and after[k] != before[k]]
            gone = [label(k) for k in before if k not in after]
            came = [label(k) for k in after if k not in before and not k.startswith(".!toplevel")]
            if moved or gone or came:
                bad.append((what, moved[:4], gone[:3], came[:3]))

        def slider(s, fn, v, home):
            return (lambda: (s.set(v), fn(v)), lambda: (s.set(home), fn(home)))

        p0 = app.player.position()
        check("hover a track", lambda: lane._set_hot(True), lambda: lane._set_hot(False))
        if len(app.lanes) > 1:
            check("select a track", lambda: app.select(app.lanes[1]), lambda: app.select(lane))
        for v in (0.5, 0.75, 0.95, 1.25, 1.5):
            check(f"speed {v}", *slider(app.speed_slider, app.on_speed, v, 1.0))
        for v in (-6, -1, 1, 6):
            check(f"pitch {v}", *slider(app.pitch_slider, app.on_pitch, v, 0))
        for v in (-50, -7, 13, 50):
            check(f"fine tune {v}", *slider(app.fine_slider, app.on_fine, v, 0))
        home = app.fader.pos
        for v in (0.0, 0.31, 0.62, 1.0):
            check(f"master {v}", lambda v=v: app.fader.set_pos(v), lambda: app.fader.set_pos(home))
        for v in (0, 7, 55):
            check(f"track volume {v}", *slider(lane.vol, lane.on_volume, v, 100))
        check("mute", lane.toggle_mute, lane.toggle_mute)
        check("solo", lane.toggle_solo, lane.toggle_solo)
        check("automation", lane.toggle_auto, lane.toggle_auto)
        check("loop", app.toggle_loop, app.toggle_loop)
        for v in (0.13, 0.5, 0.99):
            check(f"time {v}", lambda v=v: app.seek(v), lambda: app.seek(p0))
        check("playing", lambda: app._style_play(True), lambda: app._style_play(False))
        b0, e0 = app.player.render_busy, app.player.render_error

        def busy(n, err):
            def do():
                app.player.render_busy, app.player.render_error = n, err
                app._update_busy()
            return do
        check("improving the sound", busy(1, None), busy(b0, e0))
        check("sound error", busy(0, "x"), busy(b0, e0))
        check("Auto 440 measuring", lambda: (setattr(app, "analysing", True), setattr(app, "auto", True),
                                             app._style_fine()),
              lambda: (setattr(app, "analysing", False), setattr(app, "auto", False), app._style_fine()))
        mode = app.timeline
        other = "time" if app.beats_on() else "beats"
        check("time | beats", lambda: app.set_timeline(other), lambda: app.set_timeline(mode))
        app.root.focus_set()
        log(f"{tag} steady: {'nothing moves' if not bad else ''}")
        for b in bad:
            log(f"   MOVES: {b}")
        return bad

    def at_150():
        """Windows display scaling 150 % and 125 % on a 1920 x 1080 screen, at the app's own window size
        there (app.py: the screen less 60 x 90, at most 1280 wide)."""
        yield from fit_at(1.5, "1220x630")
        yield from fit_at(1.25, "1280x774")

    def fit_at(scale, geometry):
        import customtkinter as ctk
        r = app.root
        dpi = ctk.ScalingTracker.get_window_dpi_scaling(r)
        f = scale / dpi
        tk0 = float(r.tk.call("tk", "scaling"))
        ctk.set_widget_scaling(f)
        ctk.set_window_scaling(f)
        r.tk.call("tk", "scaling", tk0 * f)
        geo0 = r.geometry()
        r.minsize(600, 400)
        r.geometry(geometry)
        yield 1.0
        bad = []
        pct = round(scale * 100)
        for mode in ("lux", "dark", "light"):
            app.apply_theme(mode)
            app.status.configure(text=app.NO_AUDIO)     # the longest notice the header shows (no sound card)
            yield 1.2
            shot(f"{pct}-{mode}")
            bad += fit_check(f"{pct} % {mode}")
        app.apply_theme("dark")
        app.status.configure(text="" if app.player.stream is not None else app.NO_AUDIO)
        ctk.set_widget_scaling(1.0)
        ctk.set_window_scaling(1.0)
        r.tk.call("tk", "scaling", tk0)
        r.geometry(geo0)
        yield 1.0
        assert not bad, bad[:8]

    def steps():
        root = app.root
        import theme
        try:
            saved = json.loads((engine.DATA_DIR / "settings.json").read_text(encoding="utf-8")).get("theme")
        except (OSError, ValueError):
            saved = None
        assert theme.MODE == (saved or "lux"), (theme.MODE, saved)      # JAMM Lux unless picked otherwise
        log(f"ok: opens in {theme.MODE} ({'saved' if saved else 'the default'})")
        if theme.MODE != "dark":
            app.apply_theme("dark")                 # (these checks start in Dark; Light and Lux come later)
            yield 0.8
        log(f"window up, drag-and-drop: {app.dnd}, audio device: "
            f"{'yes' if app.player.stream else 'none (' + str(app.player.device_error) + ')'}")
        shot("0-empty")
        files = make_song(out / "song")
        for f in files:  # forget names from an earlier run
            engine.save_label(f, engine.guess_label(f))
        app.add_files(files)
        t0 = time.time()
        while len(app.lanes) < 3:
            assert time.time() - t0 < 60, "files did not load"
            yield 0.1
        labels = sorted(l.track.label for l in app.lanes)
        assert labels == ["Drums", "Other", "Vocals"], labels
        assert app.song_lbl.cget("text") == "My Song", app.song_lbl.cget("text")
        log(f"ok: loaded 3 tracks {labels}, song name 'My Song'")
        if os.environ.get("NISH_SMOKE_ONLY") == "steady":    # (a quick run of the steadiness check)
            for mode in ("dark", "lux", "light"):
                app.apply_theme(mode)
                yield 1.0
                steady(mode)
            log("GUI SMOKETEST PASSED")
            return
        if os.environ.get("NISH_SMOKE_ONLY") == "fit":       # (a quick run of the display-scaling check)
            yield from at_150()
            log("GUI SMOKETEST PASSED")
            return
        yield 0.3
        xs = [app.ruler.coords(i)[0] for i in app.ruler.find_all() if app.ruler.type(i) == "text"]
        assert len(xs) >= 2 and max(xs) - min(xs) > 100, xs     # the time marks spread over the waveform
        app.add_files(files)  # duplicates are ignored
        yield 0.3
        assert len(app.lanes) == 3
        log("ok: duplicate files ignored")

        section("rename (file name stays the same)")
        lane = next(l for l in app.lanes if l.track.label == "Vocals")
        lane.name.focus_set()
        lane.name_var.set("Lead vocals")
        root.focus_set()
        lane._commit_name()
        yield 0.2
        assert lane.track.label == "Lead vocals" and Path(lane.track.path).name == "My Song_VOX.wav"
        assert engine.load_labels().get(str(Path(lane.track.path).resolve())) == "Lead vocals"
        log("ok: renamed track, label remembered, file untouched")

        section("mute / solo / volume")
        drums = next(l for l in app.lanes if l.track.label == "Drums")
        drums.mute_btn.invoke()
        lane.solo_btn.invoke()
        g = dict(zip([l.track.label for l in app.lanes], app.player.gains()))
        assert g == {"Lead vocals": 1.0, "Drums": 0.0, "Other": 0.0}, g
        assert drums.silent
        lane.solo_btn.invoke()
        lane.vol.set(60)
        lane.on_volume(60)
        g = dict(zip([l.track.label for l in app.lanes], app.player.gains()))
        assert g == {"Lead vocals": 0.6, "Drums": 0.0, "Other": 1.0}, g
        full = lane.colors()[0]
        lane.vol.set(2)
        lane.on_volume(2)
        assert lane.colors()[0] != full and lane.canvas.itemcget(lane.bars[-1], "fill") == lane.colors()[1]
        lane.vol.set(60)
        lane.on_volume(60)
        log("ok: mute, solo and volume (a quiet track's waveform is dimmer)")
        assert not app.drop.winfo_ismapped()          # tracks loaded: the drop zone gives its space to them
        app._drop_highlight(True)                     # files dragged over the window: it comes back
        yield 0.1
        assert app.drop.winfo_ismapped()
        app._drop_highlight(False)
        yield 0.1
        assert not app.drop.winfo_ismapped()
        quiet = app.lanes[1]
        quiet._set_hot(False)
        if not quiet.selected and not quiet.track.auto_on:
            assert not quiet.remove_btn.winfo_ismapped() and str(quiet.auto_btn.cget("state")) == "disabled"
        quiet._set_hot(True)
        app.root.update_idletasks()
        assert quiet.remove_btn.winfo_ismapped() and str(quiet.remove_btn.cget("state")) == "normal"
        assert str(quiet.auto_btn.cget("state")) == "normal"
        assert quiet.remove_btn.winfo_manager() == "place", "× is laid over the track, not in its layout"
        quiet._set_hot(False)
        log("ok: drop zone only while empty or dragging; A and × show on hover")

        section("selection, keyboard S / M, Ctrl+click on S, reorder with the grip")
        assert app.selected is app.lanes[0] and app.lanes[0].selected
        Lane = type(app.lanes[0])
        other = app.lanes[2]
        other.canvas.event_generate("<Button-1>", x=40, y=30)
        yield 0.2
        assert app.selected is other and other.selected and not app.lanes[0].selected
        app.root.focus_force()
        yield 0.2
        before = (other.track.solo, other.track.mute)
        app.root.event_generate("<KeyPress-s>", keysym="s")
        app.root.event_generate("<KeyPress-m>", keysym="m")
        yield 0.2
        if (other.track.solo, other.track.mute) == before:   # no keyboard focus on this display
            app._selected_key(Lane.toggle_solo)
            app._selected_key(Lane.toggle_mute)
        assert other.track.solo != before[0] and other.track.mute != before[1]
        app._selected_key(Lane.toggle_solo)
        app._selected_key(Lane.toggle_mute)
        assert (other.track.solo, other.track.mute) == before
        log("ok: click selects a track; S and M toggle solo and mute on it")
        for l in app.lanes:
            l.track.solo = True
        app.refresh_lanes()
        target = app.lanes[1]
        target.solo_btn._canvas.event_generate("<Control-Button-1>", x=6, y=6, state=0x0004)
        yield 0.2
        assert [l.track.solo for l in app.lanes] == [False, True, False], [l.track.solo for l in app.lanes]
        app._selected_key(app.solo_only)   # solo-only again on the only soloed track turns it off
        assert not any(l.track.solo for l in app.lanes)
        log("ok: Ctrl+click on S solos only that track (again = off)")
        first = app.lanes[0]

        class E:
            pass
        ev = E()
        app.drag_start(first, ev)
        last = app.lanes[-1]
        ev.y_root = last.frame.winfo_rooty() + last.frame.winfo_height() - 5
        app.drag_move(first, ev)
        app.drag_end(first, ev)
        yield 0.3
        assert app.lanes[-1] is first and app.player.tracks[-1] is first.track
        assert first.frame.winfo_y() > app.lanes[0].frame.winfo_y()
        app.move_lane(first, 0)
        yield 0.2
        assert app.lanes[0] is first and app.player.tracks[0] is first.track
        log("ok: drag the six-dot grip to reorder tracks (player order follows)")

        section("seek")
        app.seek(0.5)
        yield 0.1
        assert abs(app.player.position() - 0.5) < 0.01
        assert lane.played == len(lane.bars) // 2 or abs(lane.played - len(lane.bars) / 2) <= 1
        log(f"ok: seek, waveform bars={len(lane.bars)}")

        section("speed and pitch (live)")
        app.speed_slider.set(0.85)
        app.on_speed(0.85)
        app.pitch_slider.set(-2)
        app.on_pitch(-2)
        assert app.player.key() == (0.85, -2.0, False), app.player.key()  # heard at once (live)
        app.player.playing = True
        app.player.render_block(1024)
        assert app.player.mode == "live"
        app.player.playing = False
        log("ok: slider change goes to the real-time stretcher immediately")
        yield 0.6
        assert app.busy_lbl.cget("text").strip() == "Improving sound quality…" and app.busy_lbl.cget("image"), \
            app.busy_lbl.cget("text")
        log("ok: spinner + 'Improving sound quality…' while the high-quality version renders")
        t0 = time.time()
        while app.player.render_busy:
            assert time.time() - t0 < 90
            yield 0.2
        yield 0.2
        assert app.busy_lbl.cget("text").startswith("Tip") and not app.busy_lbl._label.cget("image"), \
            "spinner should disappear when done"
        yield 0.5
        t0 = time.time()
        while app.player.render_busy or any(t.buf_key != (0.85, -2.0, False) for t in app.player.tracks):
            assert time.time() - t0 < 90, "speed/pitch render timed out"
            yield 0.2
        n0 = app.player.source_length()
        assert abs(app.player.length() / n0 - 1 / 0.85) < 0.02
        assert abs(app.player.position() - 0.5) < 0.02
        assert app.speed_val.cget("text") == "0.85×" and app.pitch_val.cget("text") == "−2 semitones"
        log(f"ok: live speed 0.85x / pitch -2 st in {time.time() - t0:.1f}s, playhead kept")

        section("manual fine tune, then Auto 440 overrides it")
        app.fine_slider.set(12)
        app.on_fine(12)
        assert app.fine_val.cget("text") == "+12 ct"
        app.auto_chk.toggle()                      # the Auto 440 switch
        assert app.auto and app.auto_var.get()
        t0 = time.time()
        while app.analysing:
            assert time.time() - t0 < 60, "Auto 440 analysis timed out"
            yield 0.2
        yield 0.5
        corr, a_hz, conf = app.auto_result
        assert 9 <= corr <= 16 and abs(a_hz - 436.8) < 1.5, app.auto_result
        assert app.fine_slider.cget("state") == "disabled"
        assert abs(app.fine_slider.get() - corr) <= 1
        assert app.fine_val.cget("text") == cents_text(corr), app.fine_val.cget("text")
        log(f"ok: Auto 440 detected A = {a_hz:.1f} Hz -> {corr:+.1f} ct, slider locked at "
            f"{app.fine_val.cget('text')}")
        t0 = time.time()
        want = (round(app.speed, 6), -2.0, round(app.current_cents(), 6))   # Rubber Band, then varispeed
        while app.player.render_busy or any(t.buf_key != want for t in app.player.tracks):
            assert time.time() - t0 < 90, "Auto 440 render timed out"
            yield 0.2
        log("ok: Auto 440 correction applied to playback")

        section("master fader and clip light (latches until clicked)")
        app.fader.set_pos(0.7)
        assert abs(app.player.master - 10 ** (-3 / 20)) < 0.01, app.player.master
        app.fader.set_pos(0.8)
        app.player.clip = True
        yield 0.2
        assert app.fader.clip_shown
        app.player.process_master(np.zeros((64, 2), np.float32))
        yield 0.2
        assert app.fader.clip_shown, "clip light should stay on"
        app.fader.clip_btn.invoke()
        yield 0.2
        assert not app.fader.clip_shown and not app.player.clip
        log("ok: master fader, clip light latches and resets on click")

        section("playback (only if this machine has an audio device)")
        if app.player.stream is not None:
            app.seek(0)
            app.toggle_play()
            yield 1.0
            moved = app.player.position()
            app.toggle_play()
            assert moved > 0, "playhead did not move"
            log(f"ok: played 1 s (position {moved:.3f})")
        else:
            log("skip: no audio device on this machine, playback not tested")
        app.seek(0.33)
        yield 0.3
        shot("1-loaded")

        section("export dialog")
        app.open_export()
        yield 0.8
        d = app.export_dialog
        assert d is not None
        assert d.tags == ["0.85x", "-2semitones", "440hz"], d.tags
        assert d.name_var.get() == "My Song_mix_0.85x_-2semitones_440hz", d.name_var.get()
        try:
            from PIL import ImageGrab
            w = d.win
            w.update()
            x, y = w.winfo_rootx(), w.winfo_rooty()
            ImageGrab.grab(bbox=(x, y, x + w.winfo_width(), y + w.winfo_height()),
                           all_screens=True).save(out / "2-export.png")
        except Exception as e:
            log(f"(export screenshot skipped: {e})")
        d.folder = str(out / "export")
        d.fmt.set("MP3 320")
        d.refresh()
        d.start()
        t0 = time.time()
        while d.busy:
            assert time.time() - t0 < 120, "export timed out"
            yield 0.2
        assert d.written, d.msg.cget("text")
        mp3 = Path(d.written[0])
        secs = engine.probe_seconds(mp3)
        assert mp3.name == "My Song_mix_0.85x_-2semitones_440hz.mp3" and abs(secs - 8 / 0.85) < 0.2, (mp3, secs)
        log(f"ok: exported mix {mp3.name} ({secs:.2f} s)")
        d.mode.set("each")
        d.fmt.set("WAV")
        d.refresh()
        d.start()
        t0 = time.time()
        while d.busy:
            assert time.time() - t0 < 120, "export timed out"
            yield 0.2
        names = sorted(Path(p).name for p in d.written)
        assert names == ["My Song_DRM_0.85x_-2semitones_440hz.wav", "My Song_OTH_0.85x_-2semitones_440hz.wav",
                         "My Song_VOX_0.85x_-2semitones_440hz.wav"], names
        log(f"ok: exported each track: {names}")
        d.close()
        yield 0.2

        section("Auto 440 off -> manual value comes back")
        app.auto_var.set(False)
        app.on_auto()
        yield 0.2
        assert app.fine_val.cget("text") == "+12 ct" and app.fine_slider.cget("state") == "normal"
        log("ok: Auto 440 off restores the manual fine tune")

        section("Ctrl+click puts sliders back to their defaults")
        def ctrl_click(slider):
            c = slider._canvas
            c.event_generate("<Control-Button-1>", x=c.winfo_width() // 4, y=c.winfo_height() // 2,
                             state=0x0004)
        for sl in (app.speed_slider, app.pitch_slider, app.fine_slider, lane.vol):
            ctrl_click(sl)
        app.fader.set_pos(0.3)
        fc = app.fader.canvas
        fc.event_generate("<Control-Button-1>", x=60, y=40, state=0x0004)
        yield 0.3
        assert app.speed == 1.0 and app.semis == 0 and app.manual_cents == 0, (app.speed, app.semis,
                                                                               app.manual_cents)
        assert lane.track.volume == 1.0 and abs(app.fader.pos - 0.8) < 1e-6
        assert app.player.key() == (1.0, 0.0, 0.0)
        log("ok: Ctrl+click resets speed, pitch, fine tune, track volume and master")

        section("fine-tuning is always varispeed (pitch and tempo together, no compensation)")
        for c in (3, 12, -40):
            app.fine_slider.set(c)
            app.on_fine(c)
            yield 0.2
            assert app.player.varispeed and app.player.key() == (1.0, 0.0, float(c)), app.player.key()
        app.open_export()
        yield 0.6
        d = app.export_dialog
        d.folder = str(out / "export-vari")
        d.fmt.set("WAV")
        d.mode.set("mix")
        d.refresh()
        d.start()
        while d.busy:
            yield 0.2
        sv = engine.probe_seconds(d.written[0])
        d.close()
        n_sec = app.player.source_length() / engine.SR
        assert abs(sv - n_sec / engine.vari_ratio(-40)) < 0.03, (sv, n_sec)
        log(f"ok: fine-tuning is always varispeed (live + export −40 ct: {n_sec:.3f} s → {sv:.3f} s)")

        app.fine_slider.set(0)
        app.on_fine(0)
        section("Auto 440 has no dead zone: +3 ct is simply corrected")
        app.auto_var.set(True)
        app.on_auto()
        yield 0.1
        app._analysis_gen += 1
        app.analysing = True
        app._style_fine()
        assert app.fine_val.cget("text") == "…"
        app.events.put(("analysed", app._analysis_gen, (3.0, 439.24, 0.95)))  # A=439.24 -> +3.0 ct
        yield 0.4
        assert app.auto and app.current_cents() == 3.0 and app.player.varispeed
        assert app.fine_val.cget("text") == "+3 ct", app.fine_val.cget("text")
        shot("4b-auto440")
        section("Auto 440 can't detect the tuning: a popup, and Auto 440 turns itself off")
        app._analysis_gen += 1
        app.analysing = True
        app.events.put(("analysed", app._analysis_gen, (0.0, None, 0.0)))
        yield 0.6
        assert not app.auto and not app.auto_var.get() and app.auto_result is None
        w = app.alert_win
        assert w is not None and w.winfo_exists() and w.title() == "Auto 440"
        shot("4c-alert")
        try:
            from PIL import ImageGrab
            w.update()
            ImageGrab.grab(bbox=(w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(),
                                 w.winfo_rooty() + w.winfo_height())).save(out / "4d-alert-box.png")
        except Exception:
            pass
        w.destroy()
        yield 0.2
        log("ok: Auto 440 corrects small offsets too (no dead zone); 'couldn't detect' popup turns it off")

        section("projects: save, change something, reopen -> everything comes back")
        from tkinter import filedialog as fd
        real_ask = fd.asksaveasfilename
        fd.asksaveasfilename = lambda **kw: str(out / "Test Project.nishplayer")
        lane0 = app.lanes[0]
        lane0.vol.set(55)
        lane0.on_volume(55)
        for i, l in enumerate(app.lanes):
            l.track.mute, l.track.solo = (i == 1), False
        app.refresh_lanes()
        app.speed_slider.set(0.9)
        app.on_speed(0.9)
        app.player.set_region(engine.SR * 1, engine.SR * 3)
        app.refresh_region()
        n_tracks = len(app.lanes)
        names = [l.track.label for l in app.lanes]
        assert app.save_project()
        fd.asksaveasfilename = real_ask
        pth = out / "Test Project.nishplayer"
        assert pth.exists() and app.project_path == str(pth) and not app.is_dirty()
        app._update_title()
        assert app.root.title().startswith("Test Project – "), app.root.title()
        app.speed_slider.set(1.0)
        app.on_speed(1.0)
        app._update_title()
        assert app.is_dirty() and app.root.title().startswith("● Test Project – "), app.root.title()
        real_path, app.project_path = app.project_path, str(out / "~Smoke Band - Smoke Song.nishplayer")
        app._update_title()
        assert app.root.title().startswith("● Smoke Band - Smoke Song – "), app.root.title()   # no '~'
        app.project_path = real_path
        asked = []
        app.ask_save_changes = lambda: (asked.append(1), False)[1]      # "Don't save"
        app.open_project(pth)
        for _ in range(100):
            if app.project_path and len(app.lanes) == n_tracks and not app.loading:
                break
            yield 0.1
        assert asked == [1]
        assert [l.track.label for l in app.lanes] == names
        assert abs(app.lanes[0].track.volume - 0.55) < 1e-6, [(l.track.label, l.track.volume, l.track.mute)
                                                              for l in app.lanes]
        assert app.lanes[1].track.mute, [(l.track.label, l.track.volume, l.track.mute) for l in app.lanes]
        assert app.speed == 0.9 and app.player.region == (engine.SR * 1.0, engine.SR * 3.0), app.player.region
        assert not app.is_dirty()
        app.open_recent()
        yield 0.3
        rp = app.recent_pop
        assert rp.is_open() and rp.rows and Path(rp.rows[0][0]) == pth.resolve()
        shot("7-recent")
        rp.close()
        app.ask_save_changes = lambda: False
        app.lanes[1].toggle_mute()
        assert app.is_dirty()
        app.speed_slider.set(1.0)
        app.on_speed(1.0)
        app.player.set_region(None, None)
        app.refresh_region()
        app._set_project(None)
        log("ok: project saved, '•' when changed, 'save changes?' asked, reopened with names, volume, "
            "mute, speed and loop area; listed under Open ▾")

        section(".nishplayer files open with this app (Windows build only: written for the current user, no admin)")
        if sys.platform == "win32" and getattr(sys, "frozen", False):
            import instance
            import winreg
            instance.register_file_type()
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Classes\NiSHPlayer.Project\shell\open\command") as k:
                cmd = winreg.QueryValueEx(k, "")[0]
            assert str(Path(sys.executable).resolve()) in cmd and '"%1"' in cmd, cmd
            log(f"ok: .nishplayer registered for double-click: {cmd}")

        section("export folder: the open project's (song) folder when there is one")
        proj_path = str(pth)
        app.project_path = proj_path
        app.open_export()
        yield 0.5
        d = app.export_dialog
        assert d.folder == str(Path(proj_path).parent), d.folder
        assert "song folder" in d.loc_lbl.cget("text"), d.loc_lbl.cget("text")
        d.close()
        log("ok: exports go to the open project's folder")
        app.project_path = None
        section("otherwise the Desktop by default; 'Change…' makes the new folder the default")
        assert settings.export_folder() == settings.desktop()
        app.open_export()
        yield 0.5
        d = app.export_dialog
        assert d.folder == settings.desktop(), d.folder
        d.close()
        settings.set_export_folder(str(out))
        app.open_export()
        yield 0.5
        assert app.export_dialog.folder == str(out)
        app.export_dialog.close()
        log(f"ok: export folder defaults to the Desktop ({settings.desktop()}) and remembers a new choice")

        section("volume automation (A): flat line at the current volume, click adds, drag moves, double-click deletes")
        import theme as _th
        import project as _proj
        E = lambda **k: type("E", (), {"x": 0, "y": 0, "y_root": 0, **k})()
        lane = app.lanes[0]
        lane.vol.set(80)
        lane.on_volume(80)
        lane.auto_btn.invoke()
        yield 0.3
        t = lane.track
        assert t.auto_on and len(t.auto_pts) == 2 and abs(t.auto_pts[0][1] - 0.8) < 1e-6, t.auto_pts
        assert lane.vol_lbl.cget("text") == "Auto" and lane.vol.cget("state") == "disabled"
        assert lane.auto_btn.cget("fg_color") == _th.GREEN_BG
        mid_t = t.auto_pts[-1][0] / 2
        x, y = lane._xy(mid_t, 0.8)
        lane._press(E(x=int(x), y=int(y)))
        _, y2 = lane._xy(mid_t, 0.3)
        lane._motion(E(x=int(x), y=int(y2)))
        yield 0.2
        shot("8-automation")
        lane._release(E(x=int(x), y=int(y2)))
        assert len(t.auto_pts) == 3 and abs(t.auto_pts[1][1] - 0.3) < 0.05, t.auto_pts
        assert abs(float(t.envelope(np.array([t.auto_pts[1][0] * engine.SR]))[0]) - t.auto_pts[1][1]) < 1e-3
        app.open_export()
        yield 0.5
        def texts(w):
            out = []
            for c in w.winfo_children():
                try:
                    out.append(str(c.cget("text")))
                except Exception:
                    pass
                out += texts(c)
            return out
        assert any(f"Automation: {t.label}" in x for x in texts(app.export_dialog.win)), texts(app.export_dialog.win)
        app.export_dialog.close()
        st = app.project_state()
        assert st["tracks"][0]["automation"]["on"] and len(st["tracks"][0]["automation"]["points"]) == 3
        p2 = _proj.save(out / "Automation.nishplayer", st)
        app.ask_save_changes = lambda: False
        app.open_project(p2)
        for _ in range(100):
            if app.project_path and len(app.lanes) == n_tracks and not app.loading:
                break
            yield 0.1
        yield 0.5                      # let the waveforms draw at their real width
        lane = app.lanes[0]
        t = lane.track
        assert t.auto_on and len(t.auto_pts) == 3 and lane.vol_lbl.cget("text") == "Auto", t.auto_pts
        px, py = lane._xy(*t.auto_pts[1])
        lane._double(E(x=int(px), y=int(py)))
        assert len(t.auto_pts) == 2
        lane.auto_btn.invoke()
        assert not t.auto_on and len(t.auto_pts) == 2 and not t.automation_active()
        assert lane.vol.cget("state") == "normal" and lane.vol_lbl.cget("text") == "80%"
        app._set_project(None)
        log("ok: volume automation: A on/off, add, drag, delete, export chip, saved and reopened in a project")

        section("one height for every track: drag an edge, compact mode with V/A/M/S and the volume popover")
        assert app.track_h == 92 and app.lanes[0].head.cget("height") == 92
        import customtkinter as ctk
        _sc = ctk.ScalingTracker.get_widget_scaling(app.root)     # the mouse moves in screen pixels
        app.resize_start(lane, E(y_root=500))
        app.resize_move(E(y_root=500 + round(40 * _sc)))
        yield 0.2
        assert app.track_h == 132 and all(l.head.cget("height") == 132 for l in app.lanes)
        assert app._resize_hint.winfo_ismapped() and "132 px" in app._resize_hint.cget("text")
        shot("9-resize")
        app.resize_end()
        assert settings.get("track_height") == 132
        app.resize_start(lane, E(y_root=500))
        app.resize_move(E(y_root=0))
        app.resize_end()
        assert app.track_h == 44 and lane.compact, app.track_h
        app.set_track_height(132, save=True)
        app.toggle_compact()
        yield 0.3
        assert app.track_h == 44 and all(l.compact for l in app.lanes)
        assert lane.v_btn.winfo_ismapped() and not lane.volrow.winfo_ismapped()
        cols = [int(w.grid_info()["column"]) for w in (lane.v_btn, lane.auto_btn, lane.mute_btn, lane.solo_btn)]
        assert cols == sorted(cols), cols                       # V, A, M, S
        lane.v_btn.invoke()
        yield 0.3
        assert app.vol_pop and app.vol_pop.is_open() and lane.v_btn.cget("border_color") == _th.ACCENT, (
            app.vol_pop, app.vol_pop and app.vol_pop.is_open(), lane.v_btn.cget("border_color"))
        app.vol_pop.slider.set(40)
        app.vol_pop.on_change(40)
        assert abs(lane.track.volume - 0.4) < 1e-6
        shot("10-compact")
        lane.v_btn.invoke()
        assert app.vol_pop is None
        app.toggle_compact()
        yield 0.2
        assert app.track_h == 132 and not lane.compact and lane.volrow.winfo_ismapped()
        assert int(lane.auto_btn.grid_info()["column"]) == int(lane.solo_btn.grid_info()["column"])  # A under S
        app.set_track_height(92, save=True)
        log("ok: track height: drag an edge (all tracks follow, remembered), compact mode V/A/M/S with the "
            "volume popover, back to the previous height")

        section("settings cog: manual update check (GitHub simulated), YouTube-failure notice")
        assert not hasattr(app, "clear_btn")
        real_check = updater.check
        # the quick update asks the real GitHub; here it says "nothing new", so a YouTube fix that
        # happens to be out right now doesn't change the messages under test
        import apppack as _apppack
        real_apck = _apppack.check
        _apppack.check = lambda: {"newer": False, "fits": True, "app_newer": False, "yt_newer": False}
        updater.check = lambda: {"tag": "v9.9.9", "newer": True, "url": "https://example.invalid/x.zip",
                                 "size": 268_000_000, "notes": ""}
        app.cog_btn.invoke()
        yield 0.4
        m = app.settings_pop
        assert m.is_open() and m.btn.cget("text") == "Check for updates" and not m.notice.winfo_ismapped()
        import splitter
        lib = str(splitter.location(splitter.load_settings()))           # the library row: the Desktop at first
        assert m.lib_lbl.cget("text").strip() == lib, (m.lib_lbl.cget("text"), lib)
        m.btn.invoke()
        for _ in range(30):
            if m.state != "checking":
                break
            yield 0.1
        yield 0.3
        # "is also available" when GitHub really has a newer YouTube fix for the users' app right now
        txt = m.msg.cget("text")
        assert m.state == "newer" and ("9.9.9 is available (268 MB)" in txt
                                       or "9.9.9 is also available (268 MB)" in txt), txt
        assert m.btn.cget("text") in ("Download", "Open download page"), m.btn.cget("text")
        shot("6-update")
        section("after the download: a 'ready' message and a separate Close and update button")
        installed = []
        real_install = app.install_update
        app.install_update = lambda stage: installed.append(stage)
        m.state, m.stage = "ready", out / "fake.new"
        m.refresh()
        yield 0.2
        assert "downloaded and ready to install" in m.msg.cget("text") and m.btn.cget("text") == "Close and update"
        shot("6a-update-ready")
        assert not installed
        m.btn.invoke()
        yield 0.2
        assert installed == [out / "fake.new"] and m.state == "installing"
        app.install_update = real_install
        updater.check = lambda: {"tag": updater.current_tag(), "newer": False, "url": None, "size": None,
                                 "notes": ""}
        m.state = "idle"
        m.btn.invoke()
        for _ in range(30):
            if m.state != "checking":
                break
            yield 0.1
        yield 0.3
        assert m.state == "latest" and "latest version" in m.msg.cget("text"), m.msg.cget("text")
        _apppack.check = real_apck

        section("settings cog: no app update for this base -> the YouTube-only fix, also next to a full update")
        import apppack
        import ytpack
        real_acheck, real_ainstall, real_restart = apppack.check, apppack.install, app.restart

        def no_app_update():
            raise RuntimeError("no app update published")

        apppack.check = no_app_update
        real_ycheck, real_yinstall = ytpack.check, ytpack.install
        fix = {"format": 1, "version": "2099.01.01", "size": 3_100_000, "newer": True, "needs_app_update": False,
               "asset": "youtube-pack-2099.01.01.zip", "url": "https://example.invalid/p.zip"}
        ytpack.check = lambda: fix
        packs_installed = []

        def fake_install(info, progress=lambda f: None, cancelled=lambda: False, checking=lambda: None):
            for k in range(5):
                progress(k / 4)
                time.sleep(0.08)
            checking()
            time.sleep(0.2)
            packs_installed.append(info["version"])

        ytpack.install = fake_install
        m.btn.invoke()
        for _ in range(30):
            if m.state != "checking":
                break
            yield 0.1
        yield 0.3
        assert m.yt["state"] == "newer" and "YouTube fix is available (3" in m.yt_msg.cget("text"), \
            m.yt_msg.cget("text")
        assert m.yt_btn.winfo_ismapped() and m.yt_btn.cget("text") == "Install YouTube fix"
        assert not m.btn.winfo_ismapped() and not m.msg.winfo_ismapped()     # the app is up to date: no clutter
        shot("6b-youtube-fix")
        m.yt_btn.invoke()
        saw_checking = False
        for _ in range(60):
            saw_checking = saw_checking or "Checking the YouTube fix" in m.yt_msg.cget("text")
            if m.yt["state"] != "installing":
                break
            yield 0.05
        yield 0.3
        assert packs_installed == ["2099.01.01"] and m.yt["state"] == "installed" and saw_checking
        assert "YouTube fix installed" in m.yt_msg.cget("text") and m.btn.cget("text") == "Check for updates"
        shot("6c-youtube-fix-installed")
        updater.check = lambda: {"tag": "v9.9.9", "newer": True, "url": "https://example.invalid/x.zip",
                                 "size": 600_000_000, "notes": ""}
        m.btn.invoke()
        for _ in range(30):
            if m.state != "checking":
                break
            yield 0.1
        yield 0.3
        assert m.yt["state"] == "newer" and m.state == "newer"
        assert "9.9.9 is also available (600 MB)" in m.msg.cget("text"), m.msg.cget("text")
        assert m.yt_btn.cget("fg_color") == _th.ACCENT and m.btn.cget("fg_color") != _th.ACCENT   # quick fix first
        shot("6d-youtube-fix-and-new-version")
        ytpack.check, ytpack.install = real_ycheck, real_yinstall
        m.yt["state"], m.state = None, "idle"
        m.refresh()
        log("ok: YouTube fix: offered alone (no app clutter), installed with progress and a check step, "
            "offered first next to a new app version")

        section("settings cog: the app update (app + YouTube in one small download), then Restart now")
        upd = {"format": 2, "version": "9.1.0", "youtube": "2099.02.02", "base": "x", "size": 3_300_000,
               "asset": "app-update-9.1.0-yt2099.02.02.zip", "url": "https://example.invalid/u.zip",
               "fits": True, "app_newer": True, "yt_newer": True, "newer": True}
        apppack.check = lambda: dict(upd)
        updater.check = lambda: {"tag": updater.current_tag(), "newer": False, "url": None, "size": None,
                                 "notes": ""}
        got = []

        def fake_app_install(info, progress=lambda f: None, cancelled=lambda: False, checking=lambda: None):
            for k in range(5):
                progress(k / 4)
                time.sleep(0.08)
            checking()
            time.sleep(0.2)
            got.append(info["version"])
            return {"app": True, "youtube": True}

        apppack.install = fake_app_install
        restarts = []
        app.restart = lambda: restarts.append(1)
        m.btn.invoke()
        for _ in range(30):
            if m.state != "checking":
                break
            yield 0.1
        yield 0.3
        assert m.yt["state"] == "newer" and m.yt["kind"] == "app", m.yt
        assert "Version 9.1.0 is available (3 MB), with a YouTube fix" in m.yt_msg.cget("text"), m.yt_msg.cget("text")
        assert m.yt_btn.cget("text") == "Install update" and not m.msg.winfo_ismapped()
        shot("6e-app-update")
        m.yt_btn.invoke()
        saw = False
        for _ in range(60):
            saw = saw or "Checking the update" in m.yt_msg.cget("text")
            if m.yt["state"] != "installing":
                break
            yield 0.05
        yield 0.3
        assert got == ["9.1.0"] and saw and m.yt["state"] == "installed"
        assert "Version 9.1.0 is installed. It's used after a restart. The YouTube fix already works." \
            in m.yt_msg.cget("text"), m.yt_msg.cget("text")
        assert m.yt_btn.cget("text") == "Restart now" and m.yt_btn.cget("fg_color") == _th.ACCENT
        shot("6f-app-update-installed")
        m.yt_btn.invoke()
        assert restarts == [1]
        m.btn.invoke()                                   # checking again keeps "Restart now"
        for _ in range(30):
            if m.state != "checking":
                break
            yield 0.1
        yield 0.3
        assert m.yt["state"] == "installed" and m.yt_btn.cget("text") == "Restart now"
        apppack.check, apppack.install, app.restart = real_acheck, real_ainstall, real_restart
        m.yt["state"], m.state = None, "idle"
        m.refresh()
        log("ok: app update: offered as one small download with its YouTube fix, installed with progress and a "
            "check step, then Restart now (kept after checking again)")
        import autoupdate
        assert m.auto_sw.winfo_ismapped() and m.auto_var.get() and "by themselves" in m.auto_lbl.cget("text")
        autoupdate.last.update(youtube="2099.03.03")    # what a background installation leaves
        m.refresh()
        yield 0.2
        assert "YouTube support was updated automatically (2099.03.03)" in m.yt_msg.cget("text"), \
            m.yt_msg.cget("text")
        shot("6g-auto-updated")
        m.auto_sw.toggle()
        yield 0.1
        assert settings.get("auto_update") is False and "when you choose" in m.auto_lbl.cget("text")
        m.auto_sw.toggle()
        assert settings.get("auto_update") is True
        autoupdate.last.update(youtube=None)
        m.yt["state"] = None
        m.refresh()
        log("ok: automatic updates: on by default, says what it installed, can be switched off")
        updater.check = real_check
        for _ in range(5):
            app.note_yt_failure()
        yield 0.2
        assert m.notice.winfo_ismapped() and "failed 5 times today" in m.notice_lbl.cget("text")
        assert app.cog_btn.cget("border_color") == AMBER_BORDER
        shot("6b-update-notice")
        m.close()
        settings.put("yt_failures", {})
        app._style_cog()
        log("ok: cog menu: Check for updates -> Download -> ready -> Close and update / latest version; "
            "amber notice after 5 failed YouTube extractions today")

        section("track height: every height, in the dark theme")
        yield from probe_heights("Dark")
        # popovers stay inside the window
        for opener, get in ((app.open_split, lambda: app.split_pop), (app.open_settings, lambda: app.settings_pop)):
            opener()
            yield 0.4
            f, r = get().frame, app.root
            assert 0 <= f.winfo_x() and f.winfo_x() + f.winfo_width() <= r.winfo_width(), \
                ("inside (x)", f.winfo_x(), f.winfo_width(), r.winfo_width())
            get().close()
            yield 0.2
        section("theme: switched in the cog menu, remembered; window rebuilt in place")
        assert theme.MODE == "dark" and settings.get("theme") == "dark"
        n_lanes = len(app.lanes)
        vols = [round(l.track.volume, 3) for l in app.lanes]
        speed = app.speed
        app.open_settings()
        yield 0.3
        assert app.settings_pop.theme_seg.get() == "Dark"
        app.settings_pop.theme_seg._buttons_dict["Light"].invoke()
        yield 0.8
        assert theme.MODE == "light" and settings.get("theme") == "light"
        assert app.root.cget("fg_color") in (theme.PALETTE["BG"][1], ("gray92", "gray14")) or \
            theme.PALETTE["BG"][1] in str(app.root.cget("fg_color")), app.root.cget("fg_color")
        assert len(app.lanes) == n_lanes and [round(l.track.volume, 3) for l in app.lanes] == vols
        assert app.speed == speed and app.lanes[0].canvas.cget("bg") in (theme.PALETTE["PANEL"][1],
                                                                          theme.PALETTE["SELECTED_WAVE"][1])
        assert app.settings_pop is not None and app.settings_pop.is_open()
        assert app.settings_pop.theme_seg.get() == "Light"
        app.settings_pop.close()
        yield 0.3
        shot("8-light")
        app.open_export()
        yield 0.6
        shot("8b-light-export")
        app.export_dialog.close()
        app.open_split()
        yield 0.6
        shot("8c-light-youtube")
        app.split_pop.close()
        from theme import db_pos as _db_pos
        fader_db_pos0 = _db_pos(0.0)
        # Lux: the JAMM Lux look (ink ground, peach selected, orange Play)
        app.open_settings()
        yield 0.3
        app.settings_pop.theme_seg._buttons_dict["Lux"].invoke()
        yield 0.8
        assert theme.MODE == "lux" and settings.get("theme") == "lux" and len(app.lanes) == n_lanes
        assert theme.ACTION == theme.LUX["ACTION"] and app.play_btn.cget("fg_color") == theme.LUX["ACTION"]
        assert app.root.cget("fg_color") == theme.LUX["BG"] or theme.LUX["BG"] in str(app.root.cget("fg_color"))
        assert app.settings_pop is not None and app.settings_pop.theme_seg.get() == "Lux"
        app.settings_pop.close()
        # the Lux window: song header with Length, Speed and Pitch; speed in %, pitch in st
        assert app.hero_title is not None and app.hero.winfo_ismapped(), "Lux song header"
        assert app._hero["kicker"].startswith("NOW PLAYING")
        assert "Speed" not in app._hero and "Pitch" not in app._hero and app._hero["Length"] != "–"
        for _ in range(40):                                # the key is found in the background
            if app._hero["Key"] != "…":
                break
            yield 0.1
        key0 = app._hero["Key"]
        assert key0 != "…", "key detection finished"
        app.pitch_slider.set(-1)
        app.on_pitch(-1)
        yield 0.2
        assert app.pitch_val.cget("text") == "−1 st"
        import keydetect
        assert app._hero["Key"] == (keydetect.transpose(key0, -1) if key0 != "–" else "–"), app._hero["Key"]
        # the key set by hand (as it sounds now, at −1 st), remembered per song, back to automatic
        app.set_song_key("C major")
        assert app._hero["Key"] == "C major" and app._manual_key() == "D♭ major", app._manual_key()
        app.pitch_slider.set(0)
        app.on_pitch(0)
        assert app._hero["Key"] == "D♭ major"
        app.set_song_key("")
        assert app._manual_key() == "" and app._hero["Key"] == key0
        app.pitch_slider.set(-1)
        app.on_pitch(-1)
        assert app.split_btn.cget("text") == "Import" and app.save_more_btn.winfo_ismapped()
        log(f"ok: Lux header: Length {app._hero['Length']} | Key {key0} (−1 st: {app._hero['Key']})")
        assert app.master_slider.winfo_ismapped() and not app.fader.card.winfo_ismapped()
        app.fader.set_pos(0.5)
        assert abs(app.master_slider.get() - 0.5) < 0.01 and app.master_db.cget("text") == \
            app.fader.db_lbl.cget("text")
        app.fader.set_pos(fader_db_pos0)
        lane0 = app.lanes[0]
        # every control left of the waveform; A always shown; × shows on hover
        assert lane0.auto_btn.winfo_ismapped() and lane0.auto_btn.cget("state") == "normal"
        assert lane0.vol.winfo_ismapped() and lane0.caption.cget("text")
        assert lane0.vol.winfo_rootx() < lane0.canvas.winfo_rootx(), "volume left of the waveform"
        lane0._set_hot(True)
        app.root.update_idletasks()
        assert lane0.remove_btn.winfo_ismapped(), "× shows on hover"
        assert lane0.remove_btn.winfo_rootx() + lane0.remove_btn.winfo_width() <= lane0.canvas.winfo_rootx(), \
            ("× left of the waveform", lane0.remove_btn.winfo_rootx(), lane0.remove_btn.winfo_width(),
             lane0.canvas.winfo_rootx(), lane0.auto_btn.winfo_rootx(), lane0.auto_btn.winfo_width(),
             lane0.head.winfo_rootx(), lane0.head.winfo_width())
        lane0._set_hot(False)
        # track height: the card is the track height, and it follows the setting
        yield from probe_heights("Lux")
        lane0.toggle_mute()
        yield 0.1
        assert lane0.caption.cget("text") == "Muted"
        lane0.toggle_mute()
        # popovers: one at a time, inside the window
        app.open_settings()
        yield 0.3
        app.open_split()
        yield 0.5
        assert not app.settings_pop.is_open() and app.split_pop.is_open(), "only one popover"
        r = app.root
        for pop in (app.split_pop,):
            f = pop.frame
            assert f.winfo_x() >= 0 and f.winfo_x() + f.winfo_width() <= r.winfo_width(), \
                ("inside (x)", f.winfo_x(), f.winfo_width(), r.winfo_width())
            assert f.winfo_y() >= 0, "inside (y)"
        app.open_settings()
        yield 0.4
        assert app.settings_pop.is_open() and not app.split_pop.is_open()
        f = app.settings_pop.frame
        assert f.winfo_x() >= 0 and f.winfo_x() + f.winfo_width() <= r.winfo_width()
        app.settings_pop.close()
        app.pitch_slider.set(0)
        app.on_pitch(0)
        lane = app.lanes[0]
        assert lane.colors()[0] in (theme.LUX_WAVE[0],) or lane.silent or lane.track.volume < 1
        assert lane.frame.cget("corner_radius") == 14
        assert app.time_lbl.winfo_ismapped() and app.play_btn.winfo_ismapped()
        yield 0.3
        shot("8d-lux")
        # moving the pointer over the tracks and the gaps between them leaves every track as it was
        def geom():
            return [(ln.frame.winfo_y(), ln.frame.winfo_height(), ln.head.winfo_width(), ln.canvas.winfo_width(),
                     ln.vol.winfo_ismapped(), ln.mute_btn.winfo_ismapped(), ln.auto_btn.winfo_ismapped())
                    for ln in app.lanes]
        before = geom()
        r = app.root
        for ln in app.lanes:
            for fx in (0.1, 0.3, 0.6):
                x = ln.frame.winfo_rootx() - r.winfo_rootx() + int(ln.frame.winfo_width() * fx)
                for dy in (-6, -3, 2, ln.frame.winfo_height() - 4, ln.frame.winfo_height() + 3):
                    y = ln.frame.winfo_rooty() - r.winfo_rooty() + dy
                    r.event_generate("<Motion>", warp=True, x=x, y=y)
                    r.update()
                    yield 0.02
        yield 0.3
        shot("8d-lux-hover")
        after = geom()
        assert before == after, f"tracks changed under the pointer:\n{before}\n{after}"
        app.open_export()
        yield 0.6
        shot("8e-lux-export")
        app.export_dialog.close()
        app.open_split()
        yield 0.6
        shot("8f-lux-youtube")
        app.split_pop.close()
        app.apply_theme("dark")
        yield 0.6
        assert theme.MODE == "dark" and settings.get("theme") == "dark" and len(app.lanes) == n_lanes
        assert app.play_btn.cget("fg_color") == theme.PALETTE["ACCENT"][0] and app.hero_title is None
        log("ok: theme switch in the cog menu: dark -> light -> Lux -> dark, remembered, tracks kept")

        section("loop area: drag on the timeline, loop button, export only the area, double-click clears")
        rc = app.ruler
        span = app._ruler_span()
        x_a, x_b = 8 + span * 0.25, 8 + span * 0.6
        rc.event_generate("<Button-1>", x=int(x_a), y=15)
        rc.event_generate("<B1-Motion>", x=int(x_a) + 30, y=15)
        rc.event_generate("<B1-Motion>", x=int(x_b), y=15)
        rc.event_generate("<ButtonRelease-1>", x=int(x_b), y=15)
        yield 0.2
        n_src = app.player.source_length()
        r = app.player.region
        assert r and abs(r[0] / n_src - 0.25) < 0.02 and abs(r[1] / n_src - 0.6) < 0.02, r
        rc.event_generate("<Button-1>", x=int(8 + span * 0.8), y=15)        # plain click = seek
        rc.event_generate("<ButtonRelease-1>", x=int(8 + span * 0.8), y=15)
        yield 0.2
        assert app.player.region == r and abs(app.player.position() - 0.8) < 0.02
        assert app.player.active_region() is None
        assert app.loop_btn.cget("fg_color") == theme.BTN                      # off: an outlined button
        app.loop_btn.invoke()
        yield 0.2
        assert app.player.loop and app.player.active_region() == r
        assert app.loop_btn.cget("fg_color") == theme.ACCENT_TINT and app.loop_btn.cget("border_color") == theme.ACCENT
        assert app.fade_inner.winfo_ismapped() and app.player.loop_fade == 1.0
        app.fade_slider.set(0.5)
        app.on_fade(0.5)
        assert app.player.loop_fade == 0.5 and app.fade_val.cget("text") == "0.5 s"
        c = app.fade_slider._canvas
        c.event_generate("<Control-Button-1>", x=10, y=8, state=0x0004)
        yield 0.2
        assert app.player.loop_fade == 1.0, app.player.loop_fade
        log("ok: drag on the timeline marks a loop area; click still seeks; loop uses the area; "
            "Fade slider shows with loop (1 s default, Ctrl+click resets)")
        shot("5-loop")
        app.open_export()
        yield 0.8
        d = app.export_dialog
        assert d.region == r and any("m" in t and "-" in t for t in d.tags), d.tags
        d.folder = str(out / "export-loop")
        d.fmt.set("WAV")
        d.mode.set("mix")
        d.refresh()
        d.start()
        t0 = time.time()
        while d.busy:
            assert time.time() - t0 < 120
            yield 0.2
        secs = engine.probe_seconds(d.written[0])
        want = (r[1] - r[0]) / engine.SR
        assert abs(secs - want) < 0.1, (secs, want)
        log(f"ok: export with loop on writes only the area: {Path(d.written[0]).name} ({secs:.2f} s)")
        d.close()
        yield 0.2
        assert not rc.find_withtag("clear")                                    # no × on the timeline
        from types import SimpleNamespace as Ev                               # Tk can't fake a double-click
        assert "_ruler_double" in rc.bind("<Double-Button-1>")
        app._ruler_double(Ev(x=int(8 + span * 0.8)))                          # outside the area: kept
        yield 0.1
        assert app.player.region == r
        cx = int((app._src_to_x(r[0]) + app._src_to_x(r[1])) / 2)
        app._ruler_double(Ev(x=cx))
        yield 0.2
        assert app.player.region is None
        app.loop_btn.invoke()
        yield 0.2
        assert not app.fade_inner.winfo_ismapped() and app.loop_btn.cget("fg_color") == theme.BTN
        app.root.update_idletasks()
        for b in (app.play_btn, app.loop_btn):                                 # round: as wide as tall
            assert abs(b.winfo_width() - b.winfo_height()) <= 2, (b.winfo_width(), b.winfo_height())
        app._style_play(True)                                                  # playing: pause, strong accent, lit ring
        assert app.play_btn.cget("fg_color") == theme.ACCENT_STRONG
        assert app.play_ring.cget("border_color") == theme.ACCENT
        shot("5b-playing")
        app._shown_playing = None
        yield 0.1
        assert app.play_btn.cget("fg_color") == theme.ACCENT and app.play_ring.cget("border_color") == theme.DECK
        log("ok: double-click on the loop area clears it; Loop on = accent tint, Play lights its ring; "
            "both stay round")

        section("remove and clear")
        drums = next(l for l in app.lanes if l.track.label == "Drums")   # lanes were rebuilt by the project reopen
        at = app.lanes.index(drums)
        drums.track.volume = 0.5
        app.remove_lane(drums)
        yield 0.2
        assert len(app.lanes) == 2 and len(app.player.tracks) == 2
        assert app.undo_toast is not None and app.undo_toast.winfo_ismapped()
        shot("9b-undo")
        assert app.undo_remove()                      # Undo: back in its place, as it was
        yield 0.2
        back = app.lanes[at]
        assert back.track.label == "Drums" and abs(back.track.volume - 0.5) < 1e-6 and len(app.player.tracks) == 3
        assert [t for t in app.player.tracks] == [l.track for l in app.lanes] and app.undo_toast is None
        assert not app.undo_remove()                  # nothing left to undo
        app.remove_lane(back)
        yield 0.2
        assert len(app.lanes) == 2 and len(app.player.tracks) == 2
        log("ok: a removed track comes back with Undo, in its place")
        app.clear_all()
        yield 0.2
        assert not app.lanes and app.count_lbl.cget("text") == "NO TRACKS"
        log("ok: remove track and clear all")

        section("Split song – a local file stands in for the download; the AI split is real")
        import splitter
        if os.environ.get("NISH_FAKE_SPLIT"):
            def fake(audio, model, on_progress, check_cancel):
                on_progress(0.5)
                names = splitter.SIX if model == "htdemucs_6s" else ["vocals", "drums", "bass", "other"]
                return {n: audio * (0.5 if n in ("vocals", "other") else 0.0) for n in names}
            splitter.SEPARATOR = fake
        mix = sum(engine.decode(f) for f in files)
        song = out / "song" / "Smoke Song source.wav"
        engine._encode(mix, song, "WAV")
        app.open_split()
        yield 0.5
        pop = app.split_pop
        assert pop.is_open() and app.split_btn.cget("text") == "Split"
        assert pop.info_title.cget("text") in ("Paste a link to a song", "Choose a song on this computer"), \
            pop.info_title.cget("text")          # the card has its hint on the first open, too
        assert pop.name_hint.lbl.winfo_ismapped() and "Blank = " in pop.name_hint.lbl.cget("text")
        pop.name_var.set("x")
        yield 0.1
        assert not pop.name_hint.lbl.winfo_ismapped()       # the hint goes away while there's text
        pop.name_var.set("")
        yield 0.1
        assert pop.title.cget("text") == "Split song"
        ch = pop.choices
        E = lambda **k: type("E", (), {"x": 0, "y": 0, **k})()

        def texts():
            return [ch.itemcget(i, "text") for i in ch.find_all() if ch.type(i) == "text"]

        def click(*action):          # click the middle of a drawn choice, tab or button
            for x0, y0, x1, y1, act in ch.hits:
                if act == action:
                    ch._click(E(x=(x0 + x1) / 2, y=(y0 + y1) / 2))
                    return
            raise AssertionError(f"{action} not on the choice row: {[h[4] for h in ch.hits]}")
        pop.set_source("youtube")
        yield 0.3
        assert pop.yt_row.winfo_ismapped() and not pop.file_row.winfo_ismapped()
        assert pop.go.cget("text") == "Split song" and "always kept" in texts(), texts()
        assert ("toggle", "original") not in [h[4] for h in ch.hits]     # YouTube: the original can't be unticked
        assert splitter.effective(pop.s, False)[0]["original"]
        shot("3a-split-youtube")
        pop.set_source("file")                      # Split a file on this computer
        yield 0.2
        assert pop.file_row.winfo_ismapped() and not pop.yt_row.winfo_ismapped() and pop.drop_tip.winfo_ismapped()
        assert not pop.accepts_drop([str(song), str(song)])            # one file at a time
        assert pop.accepts_drop([str(song)])                           # dropped onto the window
        yield 1.0
        assert pop.file_var.get() == str(song) and pop.s["source"] == "file"
        assert pop.info and pop.info.get("title") == "Smoke Song source", pop.info
        assert pop.info.get("duration", 0) > 1 and "from this computer" in pop.info_sub.cget("text"), pop.info
        hint = pop.artist_hint.lbl.cget("text")
        assert hint.endswith("Unknown Artist"), hint                    # the file has no artist tag
        pop.artist_var.set("Smoke Band")
        pop.name_var.set("Smoke Song")
        splitter.set_location(str(out / "yt"))       # the library (shared with the cogwheel menu)
        pop.s.update(out_root=str(out / "yt"))
        pop.s["out"] = {"original": True, "karaoke": True, "stems": True, "stems6": False}
        pop.s["tune"] = {"original": True, "karaoke": True, "stems": True}
        pop.refresh_setup()
        yield 0.2
        click("toggle", "stems6")                   # 6 Stems replaces 4 Stems
        assert pop.s["out"]["stems6"] and not pop.s["out"]["stems"]
        assert pop.go.cget("text") == "Split song" and any(t.startswith("copy \u2192") for t in texts()), texts()
        click("toggle", "stems_box")                # untick Stems; ticking again brings back 6
        assert not (pop.s["out"]["stems"] or pop.s["out"]["stems6"])
        click("toggle", "stems_box")
        assert pop.s["out"]["stems6"] and not pop.s["out"]["stems"]
        click("toggle", "stems")                    # the 4 | 6 switch
        assert pop.s["out"]["stems"] and not pop.s["out"]["stems6"]
        click("toggle", "stems6")
        # Overnight (Beta) is a separate download: the warning comes first, and only with a card that can run it
        import overnight
        was = overnight._card, overnight.installed, overnight.have
        overnight.installed, overnight.have = lambda: False, lambda: 0
        overnight._card = {}
        click("toggle", "stems12")
        yield 0.3
        assert pop.night.winfo_ismapped() and pop.title.cget("text") == "Overnight split"
        assert "Beta" in pop.night_warn.cget("text") and "NVIDIA" in pop.night_facts.cget("text")
        assert pop.night_go.cget("state") == "disabled" and pop.s["out"]["stems6"]
        overnight._card = {"name": "GeForce RTX 2050", "mb": 4096, "driver": "573.44"}
        pop.refresh_night()
        yield 0.2
        txt = pop.night_warn.cget("text")
        assert "Beta" in txt and "about 5 h per song" in txt, txt
        assert pop.night_go.cget("text") == "Download 4.1 GB" and pop.night_go.cget("state") == "normal"
        shot("3d-overnight-warning")
        pop.night_back.invoke()                     # Not now: nothing is downloaded, the choice stays as it was
        yield 0.2
        assert pop.setup.winfo_ismapped() and pop.s["out"]["stems6"] and not pop.s["out"]["stems12"]
        overnight.installed = lambda: True
        click("toggle", "stems12")
        yield 0.2
        assert pop.s["out"]["stems12"] and not pop.s["out"]["stems6"] and pop.night_line.winfo_ismapped()
        assert "Smoke Song Brass & Woodwinds Auto440.flac" in pop.preview.cget("text"), pop.preview.cget("text")
        assert "Beta. This song takes" in pop.night_lbl.cget("text"), pop.night_lbl.cget("text")
        shot("3e-overnight-picked")
        overnight.installed = lambda: False         # the engine was removed: back to 6 stems
        pop.refresh_setup()
        yield 0.2
        assert pop.s["out"]["stems6"] and not pop.night_line.winfo_ismapped()
        overnight._card, overnight.installed, overnight.have = was
        log("ok: Overnight warns (Beta, hours, download size) before downloading and needs an NVIDIA card")
        tabs = [h[4][1] for h in ch.hits if h[4][0] == "tune"]
        assert sorted(tabs) == ["karaoke", "original", "stems"], tabs   # an Auto 440 for each choice
        click("tune", "karaoke")
        assert not pop.s["tune"]["karaoke"]
        click("tune", "karaoke")
        click("toggle", "original")                 # a file: Auto440 version without copying the original
        assert not pop.s["out"]["original"] and pop.s["tune"]["original"]
        assert "Smoke Song Auto440.flac" in pop.preview.cget("text") and "ORIGINAL.wav" not in pop.preview.cget("text")
        click("toggle", "original")
        assert "Desktop" not in splitter.location(pop.s) and "yt" in pop.loc_lbl.cget("text"), pop.loc_lbl.cget("text")
        assert not pop.preview.winfo_ismapped() and pop.files_btn.cget("text").startswith("Show ")
        pop.files_btn.invoke()                      # the file list is folded away until asked for
        yield 0.2
        assert pop.preview.winfo_ismapped() and pop.files_btn.cget("text") == "Hide files"
        click("cog")
        yield 0.3
        assert pop.suf.winfo_ismapped()
        pop.show("setup")
        yield 0.2
        click("cog")
        yield 0.3
        assert pop.suf.winfo_ismapped()
        pop.suf_vars["karaoke"].set("KARAOKE")
        pop.fmt.set("FLAC")
        pop.suffixes_done()
        yield 0.3
        txt = pop.preview.cget("text")
        assert txt.splitlines()[0] == "Smoke Band\\" and txt.splitlines()[1].strip() == "Smoke Song\\", txt
        # the project at the top
        assert txt.splitlines()[2].strip().startswith("~Smoke Band - Smoke Song.nishplayer"), txt
        for want in ("~Smoke Band - Smoke Song ORIGINAL.wav", "Smoke Song Auto440.flac",
                     "Smoke Song KARAOKE Auto440.mp3",
                     "Separated Stems - Smoke Song", "Smoke Song Vocals Auto440.flac", "Smoke Song Piano Auto440.flac"):
            assert want in txt, (want, txt)
        log("ok: Split popover: YouTube link or a file (Browse or drop), name, karaoke + stems, Auto 440 + "
            "tuned copy, suffixes, folder preview")
        shot("3-youtube")
        section("the song folder exists already: a notice under Song while typing, saved as '(2)'")
        there = out / "yt" / "Smoke Band" / "Smoke Song"
        there.mkdir(parents=True)
        assert not pop.exists_box.winfo_ismapped()
        pop.name_var.set("Smoke Song ")              # typing: checked on every change
        pop.name_var.set("Smoke Song")
        yield 0.3
        assert pop.exists_box.winfo_ismapped() and pop.existing == there
        assert "\u201cSmoke Song (2)\u201d" in pop.exists_lbl.cget("text"), pop.exists_lbl.cget("text")
        assert pop.exists_open.cget("text") == "Open location"
        assert pop.preview.cget("text").splitlines()[1].strip() == "Smoke Song (2)\\", pop.preview.cget("text")
        pop.body._parent_canvas.yview_moveto(0.25)
        yield 0.2
        shot("3c-split-exists")
        pop.artist_var.set("Other Band")             # another artist: no clash
        yield 0.2
        assert not pop.exists_box.winfo_ismapped() and pop.existing is None
        pop.artist_var.set("Smoke Band")
        yield 0.2
        assert pop.exists_box.winfo_ismapped()
        log("ok: an existing song folder shows a notice under Song (saved as 'Smoke Song (2)', Open location); "
            "the artist folder is reused")
        there.rmdir()
        pop.refresh_preview()
        yield 0.2
        assert not pop.exists_box.winfo_ismapped()
        pop.body._parent_canvas.yview_moveto(1.0)   # scrolled down to reach the Download button
        yield 0.2
        import split_ui as _sui                      # "Open folder when done": record instead of opening
        opened, real_oif = [], _sui.open_in_folder
        _sui.open_in_folder = lambda r: opened.append(r["folder"])
        pop.open_folder_var.set(True)
        pop.save()
        pop.go.invoke()
        yield 0.3
        job = app.split_job
        assert job is not None and pop.work.winfo_ismapped()
        assert pop.body._parent_canvas.yview()[0] == 0.0, "progress view must start at the top"
        f, dot, lbl, meta, bar = pop.step_rows["download"]
        for _ in range(30):                          # give a busy machine time to lay out the rows
            if f.winfo_ismapped() and f.winfo_y() < 200:
                break
            yield 0.1
        assert f.winfo_ismapped() and f.winfo_y() < 200, "download step not visible"
        assert lbl.cget("text") == "Read the file" and pop.title.cget("text") == "Splitting…", (
            lbl.cget("text"), pop.title.cget("text"))
        log("ok: progress view shows the steps at once, scrolled to the top")
        shot("3b-youtube-working")
        pop.close()
        yield 0.4
        assert app.split_btn.cget("text") != "Split", app.split_btn.cget("text")
        assert "YouTube" not in app.status.cget("text"), app.status.cget("text")
        log(f"ok: popover closed, header button spins: '{app.split_btn.cget('text')}'")
        app.open_split()
        yield 0.3
        assert pop.work.winfo_ismapped()
        t0 = time.time()
        while job.running:
            assert time.time() - t0 < 1200, "YouTube job timed out"
            yield 0.5
        assert not job.error, job.error
        yield 0.3
        assert not pop.is_open(), "the import sheet closes when the import is done"
        assert opened == [job.result["folder"]], opened
        _sui.open_in_folder = real_oif
        pop.open_folder_var.set(False)
        pop.save()
        log("ok: done: the sheet closed by itself and the song's folder was opened (Open folder when done)")
        folder = out / "yt" / "Smoke Band" / "Smoke Song"
        made = sorted(str(p.relative_to(folder)).replace("\\", "/") for p in folder.rglob("*.*"))
        log(f"ok: split took {time.time() - t0:.0f}s, wrote {made}; {job.result['tuning']}")
        if getattr(sys, "frozen", False):   # the built app: the AI models ship with it, nothing downloaded
            import splitter
            import torch
            have = splitter.bundled_models()
            assert len(have) >= 2, f"AI models missing from the app: {have}"
            if not os.environ.get("NISH_FAKE_SPLIT"):
                assert Path(torch.hub.get_dir()).resolve() == splitter.MODELS_DIR.resolve(), torch.hub.get_dir()
            log(f"ok: AI models bundled with the app: {have}")
        assert len(made) == 10 and "~Smoke Band - Smoke Song.nishplayer" in made, made
        assert "Smoke Song KARAOKE Auto440.mp3" in made, made
        t0 = time.time()
        while len(app.lanes) < 6:
            assert time.time() - t0 < 60, "stems were not added to the workspace"
            yield 0.2
        labels = [l.track.label for l in app.lanes]
        assert labels == ["Vocals", "Drums", "Bass", "Guitar", "Piano", "Other"], labels   # no karaoke
        for _ in range(30):
            if app.project_path:
                break
            yield 0.1
        assert app.project_path and Path(app.project_path).name == "~Smoke Band - Smoke Song.nishplayer", \
            app.project_path
        assert not app.is_dirty() and project.recent()[0] == str(Path(app.project_path).resolve())
        yield 0.5
        shot("4-youtube-done")
        log("ok: stems added to the workspace in order")
        assert app.split_btn.cget("text") == "Done"
        t0 = time.time()
        while app.split_btn.cget("text") != "Split":
            assert time.time() - t0 < 10, "button did not go back to normal"
            yield 0.3
        log("ok: header button shows Done, then returns to normal")
        app.open_split()
        yield 0.3
        assert pop.setup.winfo_ismapped() and not pop.url_var.get(), "a new import starts empty"
        # tracks are open: Replace / Add / Download only / Cancel; no stems or karaoke: the original,
        # with the player's Auto 440 as on the sheet
        assert len(app.lanes) == 6 and not app.is_dirty()
        pop.set_source("file")
        pop.set_file(str(song))
        pop.artist_var.set("Smoke Band")
        pop.name_var.set("Smoke Song B")
        pop.s["out"] = {"original": False, "karaoke": False, "stems": False, "stems6": False}
        pop.s["tune"] = {"original": True, "karaoke": False, "stems": False}
        pop.refresh_setup()
        yield 0.2
        pop.go.invoke()
        yield 0.4
        assert app.alert_win is not None and app.alert_win.winfo_exists() and app.split_job is None, \
            "asked before importing over open tracks"
        assert set(app.choice_buttons) == {"replace", "add", "download", None}
        app.choice_buttons[None].invoke()            # Cancel: nothing starts
        yield 0.3
        assert app.split_job is None and len(app.lanes) == 6
        pop.go.invoke()
        yield 0.4
        app.choice_buttons["replace"].invoke()
        yield 0.3
        job = app.split_job
        t0 = time.time()
        while job.running or app.loading or len(app.lanes) != 1:
            assert time.time() - t0 < 120, ("replace import", job.running, len(app.lanes))
            yield 0.3
        yield 0.5
        assert [l.track.label for l in app.lanes] == ["Original"], [l.track.label for l in app.lanes]
        assert app.auto and app.auto_var.get(), "Auto 440 follows the sheet's choice"
        assert Path(app.project_path).name == "~Smoke Band - Smoke Song B.nishplayer", app.project_path
        log("ok: tracks open: asked (Replace/Add/Download only/Cancel); Replace loaded the original with Auto 440 on")
        app.open_split()
        yield 0.3
        # space bar: a field in a closed popover, or a track name clicked away from, doesn't keep it
        for _ in range(20):                 # the window has to get the keyboard first
            pop.artist_entry._entry.focus_force()
            yield 0.05
            if app._typing():
                break
        assert app._typing()
        pop.close()
        yield 0.2
        assert not app._typing(), "closed popover kept the space bar"
        lane0 = app.lanes[0]
        for _ in range(20):                 # the window has to get the keyboard first
            lane0.name._entry.focus_force()
            yield 0.05
            if app._typing():
                break
        assert app._typing()

        class _E:
            widget = lane0.canvas
        app._click_anywhere(_E())
        yield 0.1
        assert not app._typing(), "a click on the waveform gives the space bar back"
        playing0 = app.player.playing
        app.root.event_generate("<space>")
        yield 0.2
        if app.player.stream is not None:
            assert app.player.playing != playing0, "space plays"
        log("ok: space bar plays after typing in a field and clicking elsewhere, or closing a popover")

        def key(k, w=None):                 # as typed: to the widget that has the keyboard
            (w or app.root.focus_get() or app.root).event_generate(k)

        def at(frac, what):
            assert abs(app.player.position() - frac) < 0.05, f"{what}: {app.player.position():.3f}"
        if app.player.playing:                # paused, so the playhead stays where it is put
            app.toggle_play()
        # a click on a track name selects the track; Space and Enter stay with the player
        lane1 = app.lanes[0]
        name = lane1.name._entry
        name.event_generate("<ButtonPress-1>", x=6, y=6)
        name.event_generate("<ButtonRelease-1>", x=6, y=6)
        yield 0.2
        assert app.selected is lane1 and not app._typing(), "a click on a track name took the keyboard"
        playing0 = app.player.playing
        key("<space>")
        yield 0.2
        if app.player.stream is not None:
            assert app.player.playing != playing0, "space plays after a click on a track name"
            key("<space>")
            yield 0.2
        app.seek(0.5)
        key("<Return>")
        yield 0.1
        at(0, "Enter goes back to the start")
        # (Windows gives the number pad's Enter as Return)
        # a double-click renames: then Space types, and Enter saves the name without moving the playhead
        lane1._name_edit(None)
        yield 0.1
        assert app._typing() and app.root.focus_get() is name
        app.seek(0.5)
        playing0 = app.player.playing
        key("<space>")
        key("<Return>")
        yield 0.2
        assert app.player.playing == playing0 and not app._typing(), "typing a name played or kept the keyboard"
        at(0.5, "Enter in a track name moved the playhead")
        # in a message box Enter is its OK
        app.show_alert("Smoke", "Enter closes this.")
        yield 0.4
        key("<Return>", app.alert_win)
        yield 0.2
        assert not app.alert_win.winfo_exists()
        at(0.5, "Enter in a message box moved the playhead")
        log("ok: a click on a track name selects it (double-click renames); Space plays, Enter goes back to the start")

        # ----- bars and beats on the timeline -----
        import editing
        pop.cancel_or_back()
        lane = app.lanes[0]
        t = lane.track
        n = len(t.orig)
        assert not app.beats_on() and ":" in app.time_lbl.cget("text"), app.time_lbl.cget("text")
        app.seek(0)
        app.toggle_timeline()                       # a click on the time
        yield 0.3
        assert app.beats_on() and app.time_lbl.cget("text").startswith("1.1 / "), app.time_lbl.cget("text")
        assert app.tempo_box.winfo_ismapped() and app.tempo_entry.winfo_ismapped() and app.tempo_var.get() == "120"
        app.tempo_entry._entry.focus_set()
        app.tempo_var.set("90")
        yield 0.1
        app.root.focus_set()                        # leaving the field sets the tempo
        yield 0.2
        assert abs(app.grid().bpm - 90) < 1e-6 and app.is_dirty()
        shot("11-beats")
        app.toggle_timeline()
        yield 0.1
        app.root.update_idletasks()
        assert not app.beats_on() and app.tempo_box.winfo_ismapped()      # the tempo always shows
        app.timeline = "auto"                       # the song's own beats (from Notbanken): bars by themselves
        app.set_song_meta({"beats": [0.25 + i * 0.5 for i in range(80)], "downbeats": list(range(2, 80, 4)),
                           "bpm": 120, "time_sig": "4/4"})
        yield 0.2
        assert app.beats_on() and app.grid().from_song and app.tempo_var.get() == "120"
        app.seek(0)
        yield 0.1
        assert app.time_lbl.cget("text").startswith("0."), app.time_lbl.cget("text")      # the pickup is bar 0
        app.tempo_var.set("100")                    # a tempo typed over the song's beats: steady, from bar 1
        app.apply_tempo()
        g = app.grid()
        assert not g.from_song and abs(g.bpm - 100) < 1e-6 and g.bar_beat(1.25) == (1, 1), g.bar_beat(1.25)
        assert app.song_meta["tempo"] == 100 and app.song_meta["beats"]
        app.tempo_var.set("")                       # emptied: the song's own beats again
        app.apply_tempo()
        assert app.grid().from_song and "tempo" not in app.song_meta and app.tempo_var.get() == "120"
        log("ok: timeline in bars and beats: a click on the time switches; tempo typed in, or the song's own beats")

        # ----- trim, split, remove: only what is heard changes -----
        class Ev:
            def __init__(self, x, y=20, state=0):
                self.x, self.y, self.state = x, y, state
        keep = t.orig.copy()
        x0, x1 = lane._x_of(0), lane._x_of(n)
        at = lambda f: x0 + (x1 - x0) * f
        px = n / (x1 - x0)                          # samples per pixel
        lane._press(Ev(x0 + 1))                     # the left edge, dragged in
        lane._motion(Ev(at(0.25)))
        app.root.update_idletasks()
        assert app.auto_tip is not None and app.auto_tip.winfo_ismapped(), "a tip shows where the edge is"
        lane._release(Ev(at(0.25)))
        lane._press(Ev(x1 - 1))                     # the right edge, dragged in
        lane._motion(Ev(at(0.75)))
        lane._release(Ev(at(0.75)))
        (a, b), = t.segments
        assert abs(a - 0.25 * n) < 2 * px and abs(b - 0.75 * n) < 2 * px, t.segments
        g = t.cut(np.array([0.1 * n, 0.5 * n, 0.9 * n]))
        assert list(g) == [0, 1, 0], g
        lane._hover(Ev(at(0.25)))
        assert str(lane.canvas.cget("cursor")) == "sb_h_double_arrow"
        shot("12-trimmed")
        lane._press(Ev(at(0.25)))                   # dragged back out: all of the beginning again (snaps to it)
        lane._motion(Ev(x0 - 30))
        lane._release(Ev(x0 - 30))
        assert t.segments[0][0] == 0, t.segments
        # Alt: the scissors; a click splits where the mouse is
        lane._hover(Ev(at(0.5), state=editing.ALT_MASK))
        assert app.scissors() != "crosshair" and str(lane.canvas.cget("cursor")).startswith("@"), \
            lane.canvas.cget("cursor")
        assert (engine.DATA_DIR / "scissors.cur").stat().st_size > 4000
        lane._split_click(Ev(at(0.5), state=editing.ALT_MASK))
        assert len(t.segments) == 2 and abs(t.segments[0][1] - 0.5 * n) < 2 * px, t.segments
        g = t.cut(np.arange(int(0.45 * n), int(0.55 * n), 50))
        assert g.min() == 1, "a split alone changes nothing you hear"
        lane._press(Ev(at(0.5)))                    # where the parts meet: to the left trims the left part
        lane._motion(Ev(at(0.4)))
        lane._release(Ev(at(0.4)))
        (a0, b0), (a1, b1) = t.segments
        assert abs(b0 - 0.4 * n) < 2 * px and abs(a1 - 0.5 * n) < 2 * px, t.segments
        lane._press(Ev(at(0.6)))                    # a click on the second part selects it ...
        lane._release(Ev(at(0.6)))
        assert app.cut_sel == (t, 1), app.cut_sel
        shot("13-split")
        app.root.event_generate("<Delete>")         # ... and Delete removes it
        yield 0.1
        assert len(t.segments) == 1 and t.cut(np.array([0.6 * n]))[0] == 0, t.segments
        assert np.array_equal(t.orig, keep), "the audio itself never changes"
        assert len(app.history) == 6, [h[-1] for h in app.history]
        app.root.event_generate("<Control-z>")      # undo: the part is back
        yield 0.1
        assert len(t.segments) == 2
        app.root.event_generate("<Control-y>")      # redo: gone again
        yield 0.1
        assert len(t.segments) == 1
        app.root.event_generate("<Control-Z>")      # Ctrl+Shift+Z is redo too: nothing left to redo
        app.undo()
        edited = list(t.segments)
        assert len(edited) == 2
        # saved with the project, back when it opens
        assert app.save_project()
        path = app.project_path
        app._load_project(path)
        for _ in range(100):
            if app.lanes and app._restore is None:
                break
            yield 0.1
        t2 = app.lanes[0].track
        assert t2 is not t and [(round(a / 44.1), round(b / 44.1)) for a, b in t2.segments] == \
            [(round(a / 44.1), round(b / 44.1)) for a, b in edited], (t2.segments, edited)
        assert app.beats_on() and app.song_meta.get("downbeats") and not app.is_dirty()
        lane = app.lanes[0]
        assert app.history == [] and not app.undo()  # a project that opens starts a new history
        app.remove_lane(lane)
        assert not app.lanes
        app.root.event_generate("<Control-z>")
        yield 0.2
        assert app.lanes and app.lanes[0].track is t2 and len(t2.segments) == 2, \
            "the removed track comes back as it was"
        log("ok: trim from both edges and back, Alt+click splits (scissors), Delete removes a part, Ctrl+Z/Ctrl+Y; "
            "saved with the project; the audio is never changed")

        # ----- Alt+click on a cut joins the parts again -----
        lane = app.lanes[0]
        t = lane.track
        x0, x1 = lane._x_of(0), lane._x_of(n)
        alt = editing.ALT_MASK
        (a0, b0), (a1, b1) = t.segments                       # a gap between the two parts
        assert app.split_at(t, 0.2 * n) and len(t.segments) == 3
        lane._hover(Ev(lane._x_of(0.2 * n), state=alt))
        assert lane.canvas.find_withtag("cuthot"), "Alt over a cut lights it up"
        lane._hover(Ev(lane._x_of(0.3 * n), state=alt))
        assert not lane.canvas.find_withtag("cuthot")
        lane._split_click(Ev(lane._x_of(0.2 * n), state=alt))  # on the cut: joined
        assert t.segments == [(a0, b0), (a1, b1)], t.segments
        lane._split_click(Ev(lane._x_of(b0), state=alt))       # on a cut with a gap: one part, the gap heard
        assert t.segments == [(a0, b1)] and t.cut(np.array([0.45 * n]))[0] == 1, t.segments
        assert app.history[-1][-1] == "Join"
        app.undo()
        assert t.segments == [(a0, b0), (a1, b1)]
        log("ok: Alt+click on a cut joins the parts (also across a gap), undo splits them again")

        # ----- the Time | Beats switch, and Ctrl+click on the ruler -----
        assert app.beats_on()
        app.timeline_btns["time"].invoke()
        assert not app.beats_on() and ":" in app.time_lbl.cget("text")
        app.timeline_btns["beats"].invoke()
        app.root.update_idletasks()
        assert app.beats_on() and app.tempo_box.winfo_ismapped()
        app.seek(0.25)
        app.ruler.event_generate("<Control-Button-1>", x=40, y=10)
        yield 0.1
        assert not app.beats_on(), "Ctrl+click on the ruler shows time"
        assert abs(app.player.position() - 0.25) < 0.02, "Ctrl+click on the ruler moved the playhead"
        app.ruler.event_generate("<Control-Button-1>", x=40, y=10)
        app.ruler.event_generate("<ButtonRelease-1>", x=40, y=10)
        yield 0.1
        assert app.beats_on() and abs(app.player.position() - 0.25) < 0.02
        log("ok: Time | Beats switch in the ruler's corner; Ctrl+click on the ruler switches too")

        # ----- form tags (Verse, Chorus …): add, move, rename, remove; sent to Notbanken on save -----
        SR = engine.SR
        app.player.set_region(None, None)
        if app.player.loop:
            app.toggle_loop()
        app.refresh_region()
        app.sections = []
        app._sections_base = app.sections_sig()
        app.add_section(SR * 1.4, "Verse")              # bar lines here: 1.25, 3.25, 5.25 s
        app.add_section(SR * 3.1, "Chorus")
        app.add_section(SR * 5.6, "Verse")
        got = [(s["label"], s["t"]) for s in app.sections]
        assert got == [("Verse 1", 1.25), ("Chorus", 3.25), ("Verse 2", 5.25)], got
        assert app.sections_to_send() and app.history[-1][0] == "sections"
        app.undo()
        assert [s["label"] for s in app.sections] == ["Verse", "Chorus"]
        app.redo()
        yield 0.1
        rc, sc = app.ruler, app.ruler_scale()
        top = int(5 * sc)
        x_ch = int(app._src_to_x(3.25 * SR)) + 14
        rc.event_generate("<Button-1>", x=x_ch, y=top)               # drag the Chorus earlier (Shift: by beats)
        rc.event_generate("<B1-Motion>", x=int(app._src_to_x(2.8 * SR)), y=top, state=0x0101)
        rc.event_generate("<ButtonRelease-1>", x=int(app._src_to_x(2.8 * SR)), y=top)
        yield 0.1
        assert [s["t"] for s in app.sections] == [1.25, 2.75, 5.25], app.sections
        assert app.history[-1][-1] == "Move section"
        app.undo()
        assert app.sections[1]["t"] == 3.25
        x_ch += 40                                  # (pressed again where it was pressed: a double-click to Tk)
        rc.event_generate("<Button-1>", x=x_ch, y=top)               # a click loops it
        rc.event_generate("<ButtonRelease-1>", x=x_ch, y=top)
        yield 0.1
        r = app.player.region
        assert r and app.player.loop and abs(r[0] / SR - 3.25) < 0.01 and abs(r[1] / SR - 5.25) < 0.01, \
            (r, app.player.loop, x_ch, top, app._section_hits, app._ruler_hit(x_ch), app._name_box)
        texts = [rc.itemcget(i, "text") for i in rc.find_all() if rc.type(i) == "text"]
        assert not any(" – " in x for x in texts), texts                  # no times written in the loop
        app._ruler_double(Ev(x_ch, top))                             # double-click renames
        yield 0.1
        box = app._name_box
        assert box is not None and box.get() == "Chorus"
        box.delete(0, "end")
        box.insert(0, "Bridge")
        box.event_generate("<Return>")
        yield 0.1
        assert [s["label"] for s in app.sections] == ["Verse 1", "Bridge", "Verse 2"], app.sections
        menus = []
        app._popup = lambda items, x, y: menus.append(items)        # (the real menu would wait for a click)
        ev = Ev(x_ch, top)
        ev.x_root, ev.y_root = 0, 0
        app.section_menu(ev)
        names = [m[0] for m in menus[-1] if m]
        assert names == ["Rename", "Loop Bridge", "Remove Bridge", "Add a section here"], names
        dict(m for m in menus[-1] if m)["Remove Bridge"]()
        assert [s["label"] for s in app.sections] == ["Verse 1", "Verse 2"]
        ev = Ev(int(app._src_to_x(6.9 * SR)), int(20 * sc))
        ev.x_root, ev.y_root = 0, 0
        app.section_menu(ev)
        dict(m for m in menus[-1] if m)["Add a section here"][3][1]()   # Chorus, on the nearest bar line
        assert [(s["label"], s["t"]) for s in app.sections][-1] == ("Chorus", 7.25), app.sections
        del app._popup
        # the loop snaps to the beats (Alt: anywhere)
        app.player.set_region(None, None)
        app.refresh_region()
        y = int(20 * sc)
        rc.event_generate("<Button-1>", x=int(app._src_to_x(1.1 * SR)), y=y)
        rc.event_generate("<B1-Motion>", x=int(app._src_to_x(4.4 * SR)), y=y, state=0x0100)
        rc.event_generate("<ButtonRelease-1>", x=int(app._src_to_x(4.4 * SR)), y=y)
        yield 0.1
        r = app.player.region
        assert abs(r[0] / SR - 1.25) < 1e-3 and abs(r[1] / SR - 4.25) < 1e-3, (r[0] / SR, r[1] / SR)
        app.player.set_region(None, None)
        app.refresh_region()
        rc.event_generate("<Button-1>", x=int(app._src_to_x(0.8 * SR)), y=y)
        rc.event_generate("<B1-Motion>", x=int(app._src_to_x(4.4 * SR)), y=y, state=0x0100 | editing.ALT_MASK)
        rc.event_generate("<ButtonRelease-1>", x=int(app._src_to_x(4.4 * SR)), y=y)
        yield 0.1
        r = app.player.region
        assert r and abs(r[0] / SR - 0.8) < 0.05 and abs(r[1] / SR - 4.4) < 0.05, r
        app.player.set_region(None, None)
        if app.player.loop:
            app.toggle_loop()
        app.refresh_region()
        # saved in a Notbanken song folder: asked, and the project says when they were sent
        folder = Path(app.project_path).parent
        nish = folder / "My Song.nish"
        nish.write_text(json.dumps({"id": "x", "sources": {}}), encoding="utf-8")
        asked = []
        app.ask_send_sections = lambda: asked.append(1) or True
        assert app.save_project()
        saved = json.loads(Path(app.project_path).read_text(encoding="utf-8"))
        assert asked and isinstance(saved.get("sections_sent"), int), saved.get("sections_sent")
        assert [s["label"] for s in saved["sections"]] == ["Verse 1", "Verse 2", "Chorus"], saved["sections"]
        assert not app.sections_to_send()
        assert app.save_project() and len(asked) == 1                    # nothing new: not asked again
        app.add_section(SR * 3.3, "Solo")
        app.ask_send_sections = lambda: asked.append(2) and False         # "Only this project"
        sent = saved["sections_sent"]
        assert app.save_project() and asked[-1] == 2
        saved = json.loads(Path(app.project_path).read_text(encoding="utf-8"))
        assert saved["sections_sent"] == sent and len(saved["sections"]) == 4
        del app.ask_send_sections
        nish.unlink()
        log("ok: form tags on the timeline: added on bar lines, dragged (Shift: beats), renamed, removed, undo; "
            "a click loops one; the loop snaps to beats (Alt: free); asked to send them to Notbanken on save")

        # ----- the same in the Lux look -----
        app.apply_theme("lux")
        yield 0.8
        lane = app.lanes[0]
        assert lane.track is t and lane.heard and not all(lane.heard), "the parts are drawn in Lux too"
        assert app.timeline_btns["beats"].winfo_ismapped() and app.tempo_box.winfo_ismapped()
        assert app._hero.get("BPM") == "120", app._hero
        app.speed_slider.set(1.1)
        app.on_speed(1.1)
        yield 0.2
        assert app._hero["BPM"] == "132", app._hero                # the tempo you hear
        shot("14-lux-beats")
        app.timeline_btns["time"].invoke()
        app.root.update_idletasks()
        assert app.tempo_box.winfo_ismapped() and app._hero["BPM"] == "132", app._hero    # always there
        app.speed_slider.set(1.0)
        app.on_speed(1.0)
        app.apply_theme("dark")
        yield 0.6
        log("ok: Lux: Time | Beats, the tempo, BPM in the song header (with the speed), parts drawn")
        section("steady: numbers changing, hovering and clicking move nothing")
        moved = []
        for mode in ("dark", "lux", "light"):
            app.apply_theme(mode)
            yield 1.0
            moved += steady(mode)
        app.apply_theme("dark")
        yield 0.6
        assert not moved, moved[:4]
        section("Windows display scaling 150 % and 125 %: everything on screen, nothing to scroll to")
        yield from at_150()
        app.clear_all()
        yield 0.2
        log("GUI SMOKETEST PASSED")
        app.smoketest_exit = 0

    gen = steps()

    def pump():
        watchdog()
        try:
            delay = next(gen)
            app.root.after(int(delay * 1000), pump)
        except StopIteration:
            watchdog_off()
            app.root.after(300, app.close)
        except Exception:
            watchdog_off()
            log(f"FAILED in section '{current['name']}':\n" + traceback.format_exc())
            try:
                shot("failure")
            except Exception:
                pass
            app.smoketest_exit = 1
            app.root.after(300, app.close)

    pump()


def yt_selftest(url, out_dir):
    """Download one real YouTube video (original only). Informational in the build."""
    import splitter
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    report = out / "yt_selftest.txt"
    try:
        info = splitter.fetch_info(url)
        o = splitter.default_settings()
        o["out"] = {"original": True, "karaoke": False, "stems": False, "stems6": False}
        o["out_root"] = str(out)
        res = splitter.run(url, "", o)
        p = res["files"]["original"]
        report.write_text(f"ok: '{info['title']}' {info['quality']} -> {p.name} "
                          f"({p.stat().st_size // 1024} KB, {engine.probe_seconds(p):.1f} s)\nYT SELFTEST PASSED\n",
                          encoding="utf-8")
        return 0
    except Exception:
        report.write_text("FAILED:\n" + traceback.format_exc(), encoding="utf-8")
        return 1
