"""The Split popover: a YouTube link or a file on this computer, name, karaoke/stems, Auto 440,
suffixes, progress."""
import os
import subprocess
import sys
import threading
import time
import traceback
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

import engine
import overnight
import splitter
import theme
from widgets import EntryHint
from theme import *  # noqa: F401,F403  (colours follow the light/dark theme)

STEP_TEXT = {"download": "Download the audio", "split": "Split with AI", "tune": "Tune to A = 440 Hz",
             "save": "Save in the song folder", "load": "Open in the player"}


def open_in_folder(result):
    """Show an import's song folder, with its project (or the original) selected."""
    target = result.get("project") or result["files"].get("original") or result["folder"]
    try:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(Path(target).parent)])
    except Exception:
        traceback.print_exc()


def fmt_dur(sec):
    if not sec:
        return ""
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}"


def fmt_left(sec):
    """'3 h 10 min left', '25 min left'"""
    m = max(1, round(sec / 60))
    return f"{m // 60} h {m % 60:02d} min left" if m >= 60 else f"{m} min left"


class OvernightSetup:
    """Downloads the Overnight engine in the background (the sheet may be closed meanwhile)."""

    def __init__(self):
        self.step, self.frac, self.error, self.done, self.cancelled = "download", 0.0, None, False, False
        self.running = True
        self.t0 = self.frac0 = None
        threading.Thread(target=self._work, daemon=True).start()

    def _progress(self, step, frac):
        if step == "download" and self.t0 is None and frac > 0:
            self.t0, self.frac0 = time.monotonic(), frac
        self.step, self.frac = step, frac

    def left(self):
        """Seconds of downloading left, once there is something to go by."""
        if self.step != "download" or self.t0 is None or self.frac - self.frac0 < 0.003:
            return None
        return (time.monotonic() - self.t0) * (1 - self.frac) / (self.frac - self.frac0)

    def _work(self):
        try:
            overnight.install(self._progress, lambda: self.cancelled)
            self.done = True
        except overnight.Cancelled:
            pass
        except Exception as e:
            traceback.print_exc()
            self.error = str(e) or type(e).__name__
        self.running = False


def local_or_known(info, source):
    """Is the artist known before the job starts (a file, or a link that has been looked up)?"""
    return source == "file" or bool(info and not info.get("error") and not info.get("loading"))


class SplitJob:
    """Runs one download/split in the background; reports through the app's event queue."""

    def __init__(self, app, source, name, opts, artist="", into=None):
        self.app, self.source, self.name, self.opts, self.artist = app, source, name, opts, artist
        self.into = into                   # go on in this song folder (an Overnight split that was stopped)
        self.waiting = self.split_from = None
        self.cancelled = False
        self.running = True
        self.result = self.error = None
        self.progress = {"download": 0.0}  # the first step shows as started straight away
        self.steps = ["download"]
        out, tune = splitter.effective(opts, os.path.isfile(source))
        self.night = splitter.model_for(opts, os.path.isfile(source)) == splitter.MODEL_NIGHT
        if splitter.model_for(opts, os.path.isfile(source)):
            self.steps.append("split")
        if tune["original"] or any(tune["stems" if k in splitter.STEM_SETS else k] for k, on in out.items()
                                   if on and k != "original"):
            self.steps.append("tune")
        if len(self.steps) > 1:
            self.steps.append("save")
        if opts["workspace"]:
            self.steps.append("load")
        threading.Thread(target=self._work, daemon=True).start()

    def check_cancel(self):
        if self.cancelled:
            raise splitter.Cancelled()

    def _stage(self, key, frac):
        if self.night and key == "split":
            if frac > 0 and self.split_from is None:
                self.split_from = (time.monotonic(), frac)
            overnight.note_progress(frac)
        self.app.events.put(("split_stage", self, key, frac))

    def _wait(self, why):
        self.waiting = why
        self.app.events.put(("split_stage", self, "split", self.progress.get("split", 0.0)))

    def left(self):
        """Seconds of an Overnight split left: from its own pace, until then from this PC's usual one."""
        f = self.progress.get("split", 0.0)
        t0, f0 = self.split_from or (0, f)
        if f > f0:
            return max(0, (t0 + (time.monotonic() - t0) / (f - f0) * (1 - f0)) - time.monotonic())
        return None

    def _work(self):
        sep = None
        if self.night and not splitter.SEPARATOR:
            def sep(audio, model, on_progress, check):
                return overnight.separate(audio, model, on_progress, check, waiting=self._wait)

        def started(folder, name, artist):
            if self.night:                 # remembered, so a restart of the PC doesn't lose the night's work
                overnight.remember(self.source, name, artist, folder, self.opts)

        try:
            res = splitter.run(self.source, self.name, self.opts, stage=self._stage, separator=sep,
                               check_cancel=self.check_cancel, artist=self.artist, into=self.into, started=started)
            if self.night:
                overnight.forget()
            self.app.events.put(("split_done", self, res, None))
        except splitter.Cancelled:
            self.app.events.put(("split_done", self, None, "Cancelled."))
        except Exception as e:
            traceback.print_exc()
            msg = str(e).strip().splitlines()[-1] if str(e).strip() else type(e).__name__
            self.app.events.put(("split_done", self, None, msg))

    @property
    def local(self):
        return os.path.isfile(self.source)

    def step_text(self, key):
        return "Read the file" if key == "download" and self.local else STEP_TEXT[key]

    def short_status(self):
        words = {"download": "Copying" if self.local else "Downloading", "split": "Splitting", "tune": "Tuning",
                 "save": "Saving", "load": "Loading"}
        for k in self.steps:
            f = self.progress.get(k, 0.0)
            if f < 1.0:
                return f"{words[k]} {int(f * 100)}%" if f > 0 else f"{words[k]}…"
        return "Finishing…"


class SplitPopover:
    W = 540

    def __init__(self, app, anchor):
        self.app = app
        self.root = app.root
        self.anchor = anchor
        self.s = splitter.load_settings()
        self.info = None
        self.info_gen = 0
        self._info_job = None
        self.frame = ctk.CTkFrame(self.root, fg_color=WAVE, border_color=BORDER_POP, border_width=1,
                                  corner_radius=14, width=self.W)
        head = ctk.CTkFrame(self.frame, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(14, 6))
        self.title = ctk.CTkLabel(head, text="Split song", font=font(24 if theme.MODE == "lux" else 16, "bold"),
                                  text_color=TEXT)
        self.title.pack(side="left")
        ctk.CTkButton(head, text="", image=icon("close", MUTED, 13), width=30, height=30,
                      fg_color="transparent", hover_color=BTN_HOVER, command=self.close).pack(side="right")
        avail = max(320, self.root.winfo_height() - 230)      # room for the header and the footer
        self.body = ctk.CTkScrollableFrame(self.frame, fg_color="transparent", width=self.W - 30,
                                           height=min(700, avail), scrollbar_button_color=BORDER2)
        self.body.pack(fill="both", expand=True, padx=(8, 4), pady=(0, 14))
        self._build_setup()
        self._build_suffixes()
        self._build_night()
        self._build_work()
        self.show_info()        # the card's hint and the name field's placeholder, before anything is typed
        self.frame.bind("<Escape>", lambda e: self.close())
        self.show("work" if self.app.split_job else "setup")
        theme.lux_polish(self.frame)      # Lux: JAMM Lux shapes
        self.place()

    # ----- layout helpers -----
    def section(self, parent, text, top=14):
        lbl = ctk.CTkLabel(parent, text=text, font=font(11), text_color=MUTED, height=18, anchor="w")
        lbl.pack(fill="x", pady=(top, 6))
        return lbl

    def place(self):
        r = self.root
        r.update_idletasks()
        bx = self.anchor.winfo_rootx() - r.winfo_rootx()
        x = max(12, bx - 120)            # app.fit_popover keeps it inside the window
        y = self.anchor.winfo_rooty() - r.winfo_rooty() + self.anchor.winfo_height() + 8
        self.app.fit_popover(self.frame, x, y)

    def is_open(self):
        return bool(self.frame.winfo_exists() and self.frame.winfo_ismapped())

    def close(self):
        self.save()
        self.frame.place_forget()

    def show(self, which):
        if which == "setup":   # the library may have been changed in the cogwheel menu meanwhile
            self.s["out_root"] = splitter.load_settings()["out_root"]
        if which == "setup":
            self.foot.pack(fill="x", side="bottom", padx=20, pady=(0, 16), before=self.body._parent_frame)
        else:
            self.foot.pack_forget()
        for name, f in (("setup", self.setup), ("suffixes", self.suf), ("night", self.night),
                        ("work", self.work)):
            if name == which:
                f.pack(fill="x", padx=12)
            else:
                f.pack_forget()
        job = self.app.split_job
        working = ("Splitting…" if job and os.path.isfile(job.source) else "Downloading…") if job and job.running \
            else "Split song"
        self.title.configure(text={"setup": "Split song", "suffixes": "Format and file names",
                                   "night": "Overnight split",
                                   "work": working}[which])
        if which == "work":
            self.refresh_work()
        elif which == "setup":
            self.refresh_setup()
        elif which == "night":
            self.refresh_night()
        self.scroll_top()

    def scroll_top(self):
        """Views have different heights; always start at the top so nothing is out of sight."""
        try:
            self.root.update_idletasks()
            self.body._parent_canvas.yview_moveto(0)
        except Exception:
            pass

    # ----- main setup view -----
    def _build_setup(self):
        p = self.setup = ctk.CTkFrame(self.body, fg_color="transparent")
        # source: a YouTube link or a file on this computer
        seg = ctk.CTkFrame(p, fg_color=FIELD, border_color=BORDER, border_width=1, corner_radius=9)
        seg.pack(fill="x", pady=(4, 10))
        seg.grid_columnconfigure((0, 1), weight=1, uniform="src")
        self.src_btns = {}
        for col, key, text, ic in ((0, "youtube", "YouTube", "youtube"), (1, "file", "File on computer", "file")):
            b = ctk.CTkButton(seg, text=" " + text, height=32, corner_radius=6, border_width=1, compound="left",
                              command=lambda k=key: self.set_source(k))
            b.grid(row=0, column=col, sticky="ew", padx=(4 if col == 0 else 2, 4 if col == 1 else 2), pady=4)
            self.src_btns[key] = (b, ic)
        self.src_anchor = seg
        # YouTube: link + Paste
        row = self.yt_row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", pady=(0, 0))
        self.url_var = tk.StringVar()
        self.url = ctk.CTkEntry(row, textvariable=self.url_var,
                                height=40, font=font(12, mono=True), fg_color=FIELD, border_color=BORDER2,
                                text_color=TEXT)
        self.url.pack(side="left", fill="x", expand=True)
        EntryHint(self.url, self.url_var, "Paste a YouTube link")
        ToolButton(row, "Paste", self.paste, height=40, width=70).pack(side="left", padx=(8, 0))
        self.url_var.trace_add("write", lambda *a: self._url_changed())

        # File: the chosen file + Browse…
        frow = self.file_row = ctk.CTkFrame(p, fg_color="transparent")
        self.file_var = tk.StringVar()
        self.file_entry = ctk.CTkEntry(frow, textvariable=self.file_var,
                                       height=40, font=font(12, mono=True), fg_color=FIELD, border_color=BORDER2,
                                       text_color=TEXT)
        self.file_entry.pack(side="left", fill="x", expand=True)
        EntryHint(self.file_entry, self.file_var, "Choose an audio file")
        ToolButton(frow, "Browse…", self.browse, height=40, width=84).pack(side="left", padx=(8, 0))
        self.file_var.trace_add("write", lambda *a: self._url_changed())

        card = self.card = ctk.CTkFrame(p, fg_color=PANEL, border_color=BORDER, border_width=1, corner_radius=10)
        card.pack(fill="x", pady=(10, 0))
        self.thumb = ctk.CTkLabel(card, text="", image=icon("youtube", DIM, 30), width=56, height=44,
                                  fg_color=THUMB, corner_radius=6)
        self.thumb.pack(side="left", padx=10, pady=10)
        txt = ctk.CTkFrame(card, fg_color="transparent")
        txt.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.info_title = ctk.CTkLabel(txt, text="", font=font(13, "bold"), text_color=TEXT, anchor="w",
                                       height=20)
        self.info_title.pack(fill="x")
        self.info_sub = ctk.CTkLabel(txt, text="", font=font(11, mono=True), text_color=MUTED, anchor="w",
                                     height=18, wraplength=330, justify="left")
        self.info_sub.pack(fill="x")
        self.drop_tip = ctk.CTkLabel(p, text="Tip: you can also drop an audio file onto this window.", font=font(12),
                                     text_color=DIM, anchor="w", height=18)

        # artist (the main folder in the library) and song (its subfolder, and the file names)
        lux = theme.MODE == "lux"
        if lux:     # Lux: Artist and Song side by side
            names = ctk.CTkFrame(p, fg_color="transparent")
            names.pack(fill="x")
            names.grid_columnconfigure((0, 1), weight=1, uniform="names")
            a_col = ctk.CTkFrame(names, fg_color="transparent")
            a_col.grid(row=0, column=0, sticky="ew", padx=(0, 8))
            s_col = ctk.CTkFrame(names, fg_color="transparent")
            s_col.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        a_parent = a_col if lux else p
        self.section(a_parent, "ARTIST")
        self.artist_var = tk.StringVar()
        self.artist_entry = ctk.CTkEntry(a_parent, textvariable=self.artist_var,
                                         height=44 if lux else 40, font=font(13), fg_color=FIELD,
                                         border_color=BORDER2, text_color=TEXT)
        self.artist_entry.pack(fill="x")
        self.artist_hint = EntryHint(self.artist_entry, self.artist_var, "Blank = artist or channel name")
        self.artist_var.trace_add("write", lambda *a: self.refresh_preview())

        s_parent = s_col if lux else p
        self.section(s_parent, "SONG")
        self.name_var = tk.StringVar()
        self.name_entry = ctk.CTkEntry(s_parent, textvariable=self.name_var,
                                       height=44 if lux else 40, font=font(13), fg_color=FIELD,
                                       border_color=BORDER2, text_color=TEXT)
        self.name_entry.pack(fill="x")
        self.name_hint = EntryHint(self.name_entry, self.name_var, "Blank = video title")
        # shown while typing when Artist\Song\ is in the library already (it is never written into)
        self.existing = None
        self.exists_box = ctk.CTkFrame(p, fg_color=AMBER_BG, border_color=AMBER_BORDER, border_width=1,
                                       corner_radius=8)
        self.exists_lbl = ctk.CTkLabel(self.exists_box, text="", font=font(12), text_color=AMBER_TXT, anchor="w",
                                       justify="left", wraplength=330)
        self.exists_lbl.pack(side="left", fill="x", expand=True, padx=(12, 6), pady=7)
        self.exists_open = ToolButton(self.exists_box, "Open location", self.open_existing, height=28, width=110,
                                      font=font(12), fg_color=AMBER_BG, hover_color=AMBER_BADGE,
                                      border_color=AMBER_BORDER, text_color=AMBER_TXT, corner_radius=6)
        self.exists_open.pack(side="right", padx=(0, 8), pady=6)
        self.name_var.trace_add("write", lambda *a: self.refresh_preview())

        # what to make: Original, Karaoke, 4 or 6 stems; each with its own Auto 440 (see split_choices)
        self.make_title = self.section(p, "WHAT TO MAKE")
        import split_choices
        self.choices = split_choices.ChoiceRow(p, on_toggle=self.toggle, on_tune=self.toggle_tune,
                                               on_cog=lambda: self.show("suffixes"), bg=WAVE)
        self.choices.pack(fill="x")
        # Overnight: how long this song takes; and a split that was stopped, to go on with
        self.night_line = ctk.CTkFrame(p, fg_color="transparent")
        self.night_lbl = ctk.CTkLabel(self.night_line, text="", font=font(12), text_color=AMBER_TXT, anchor="w",
                                      justify="left", wraplength=390)
        self.night_lbl.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(self.night_line, text="Details", width=0, height=24, corner_radius=6, font=font(12),
                      fg_color="transparent", hover_color=BTN_HOVER, text_color=ACCENT_SOFT,
                      command=lambda: self.show("night")).pack(side="right")
        self.resume_box = ctk.CTkFrame(p, fg_color=AMBER_BG, border_color=AMBER_BORDER, border_width=1, corner_radius=8)
        self.resume_lbl = ctk.CTkLabel(self.resume_box, text="", font=font(12), text_color=AMBER_TXT, anchor="w",
                                       justify="left", wraplength=270)
        self.resume_lbl.pack(side="left", fill="x", expand=True, padx=(12, 6), pady=7)
        amber = dict(height=28, font=font(12), fg_color=AMBER_BG, hover_color=AMBER_BADGE,
                     border_color=AMBER_BORDER, text_color=AMBER_TXT, corner_radius=6)
        self.resume_drop = ToolButton(self.resume_box, "Forget", self.forget_night, width=64, **amber)
        self.resume_drop.pack(side="right", padx=(0, 8), pady=6)
        self.resume_btn = ToolButton(self.resume_box, "Continue", self.resume_night, width=80, **amber)
        self.resume_btn.pack(side="right", padx=(0, 6), pady=6)

        # where it goes (the library: the same setting as Library in the cogwheel menu) and, folded
        # away until asked for, the exact files
        prev = ctk.CTkFrame(p, fg_color=FIELD, border_color=BORDER, border_width=1, corner_radius=10)
        prev.pack(fill="x", pady=(12, 0))
        where = ctk.CTkFrame(prev, fg_color="transparent")
        where.pack(fill="x", padx=(10, 6), pady=6)
        self.loc_lbl = ctk.CTkLabel(where, text="", image=icon("folder", MUTED, 14), compound="left",
                                    font=font(12, mono=True), text_color=SOFT, anchor="w")
        self.loc_lbl.pack(side="left", fill="x", expand=True)
        self.files_btn = ctk.CTkButton(where, text="", width=0, height=26, corner_radius=6, font=font(12),
                                       fg_color="transparent", hover_color=BTN_HOVER, text_color=ACCENT_SOFT,
                                       command=self.toggle_files)
        self.files_btn.pack(side="right")
        ctk.CTkButton(where, text="Change…", width=0, height=26, corner_radius=6, font=font(12),
                      fg_color="transparent", hover_color=BTN_HOVER, text_color=ACCENT_SOFT,
                      command=self.change_folder).pack(side="right", padx=(0, 2))
        self.files_line = ctk.CTkFrame(prev, fg_color=BORDER, height=1, corner_radius=0)
        self.preview = ctk.CTkLabel(prev, text="", font=font(11, mono=True), text_color=SOFT, justify="left",
                                    anchor="w")

        # the footer stays in sight below the scrolling part (see show())
        foot = self.foot = ctk.CTkFrame(self.frame, fg_color="transparent")
        ctk.CTkFrame(foot, fg_color=SEPARATOR, height=1, corner_radius=0).pack(fill="x", pady=(0, 12))
        row = ctk.CTkFrame(foot, fg_color="transparent")
        row.pack(fill="x")
        when = ctk.CTkFrame(row, fg_color="transparent")
        when.pack(side="left")
        # the song always goes into the player (stems, else karaoke, else the original); asked first
        # when tracks are open. "Open folder when done" is on when no stems are made (set by Stems).
        self.open_folder_var = tk.BooleanVar(value=self.s.get("open_folder", False))
        for text, var in (("Open folder when done", self.open_folder_var),):
            ctk.CTkSwitch(when, text=text, variable=var, font=font(13), text_color=TEXT2,
                          progress_color=ACCENT, button_color=SWITCH_KNOB, button_hover_color=SWITCH_KNOB,
                          fg_color=SWITCH_OFF, switch_width=36, switch_height=20,
                          command=self.save).pack(anchor="w", pady=2)
        self.go = ToolButton(row, "Split song", self.start, primary=True, height=40, width=120)
        self.go.pack(side="right")
        ToolButton(row, "Cancel", self.close, height=40, width=84).pack(side="right", padx=8)

    def source(self):
        return "file" if self.s.get("source") == "file" else "youtube"

    def set_source(self, key):
        if key == self.source():
            return
        self.s["source"] = key
        self.save()
        self.refresh_setup()
        self.lookup()
        (self.file_entry if key == "file" else self.url).focus_set()

    def browse(self):
        start = self.file_var.get().strip().strip('"')
        start = str(Path(start).parent) if start and Path(start).parent.is_dir() else self.app.last_dir
        exts = " ".join("*" + e for e in sorted(engine.AUDIO_EXTS))
        f = filedialog.askopenfilename(parent=self.root, title="Choose a song to split", initialdir=start,
                                       filetypes=[("Audio files", exts), ("All files", "*.*")])
        if f:
            self.set_file(f)

    def set_file(self, path):
        self.s["source"] = "file"
        self.file_var.set(str(Path(path)))
        self.save()
        self.refresh_setup()
        self.lookup()

    def accepts_drop(self, paths):
        """A single audio file dropped while the setup view is open: split that file."""
        audio = [p for p in paths if Path(p).is_file() and Path(p).suffix.lower() in engine.AUDIO_EXTS]
        if len(paths) != 1 or len(audio) != 1 or not self.setup.winfo_ismapped():
            return False
        self.set_file(audio[0])
        return True

    def current_source(self):
        if self.source() == "file":
            return self.file_var.get().strip().strip('"')
        return self.url_var.get().strip().strip('"')

    def refresh_setup(self):
        is_file = self.source() == "file"
        for key, (b, ic) in self.src_btns.items():
            on = key == self.source()
            if theme.MODE == "lux":       # Lux: peach means selected (ink text on it)
                b.configure(fg_color=ACCENT if on else FIELD, border_color=ACCENT if on else FIELD,
                            hover_color=ACCENT_HOVER if on else BTN_HOVER, text_color=ACCENT_TXT if on else SOFT,
                            font=font(13, "bold") if on else font(13),
                            image=icon(ic, ACCENT_TXT if on else DIM, 15))
                continue
            b.configure(fg_color=ACCENT_TINT if on else FIELD, border_color=ACCENT if on else FIELD,
                        hover_color=ACCENT_TINT_HOVER if on else BTN_HOVER, text_color=ACCENT_SOFT if on else SOFT,
                        font=font(13, "bold") if on else font(13), image=icon(ic, ACCENT_SOFT if on else DIM, 15))
        if is_file:
            self.yt_row.pack_forget()
            self.file_row.pack(fill="x", after=self.src_anchor)
            self.drop_tip.pack(fill="x", pady=(6, 0), after=self.card)
        else:
            self.file_row.pack_forget()
            self.drop_tip.pack_forget()
            self.yt_row.pack(fill="x", after=self.src_anchor)
        self.thumb.configure(image=icon("wave" if is_file else "youtube", DIM, 30 if not is_file else 26))
        if self.s["out"].get("stems12") and not overnight.installed():      # the engine was removed
            self.s["out"]["stems12"], self.s["out"]["stems6"] = False, True
            self.s["stems_last"] = "stems6"
        out, tune = splitter.effective(self.s, is_file)
        self.choices.set_state(is_file, out, tune)
        self.refresh_night_line()
        job = overnight.unfinished()
        if job and not (self.app.split_job and self.app.split_job.running):
            self.resume_lbl.configure(text=f"The Overnight split of \u201c{job['name']}\u201d stopped at "
                                           f"{job.get('frac', 0) * 100:.0f}%.")
            self.resume_box.pack(fill="x", pady=(4, 8), before=self.src_anchor)
        else:
            self.resume_box.pack_forget()
        sel = [k for k in ("original", "karaoke", *splitter.STEM_SETS) if out[k]]
        sel += ["tuned"] if tune["original"] else []
        splits = bool(splitter.model_for(self.s, is_file))
        verb = "Split song" if splits else ("Make files" if is_file else "Download")
        self.go.configure(text=verb, state="normal" if sel else "disabled", fg_color=ACTION if sel else CONTROL)
        self.refresh_preview()

    def opts(self):
        o = dict(self.s)
        o["workspace"] = True
        o["open_folder"] = bool(self.open_folder_var.get())
        return o

    def current_name(self):
        n = self.name_var.get().strip()
        if n:
            return splitter.sanitize(n)
        if self.info and not self.info.get("error") and not self.info.get("loading"):
            return splitter.sanitize(self.info["title"])
        return "[File name]" if self.source() == "file" else "[Video title]"

    def current_artist(self):
        """The artist folder's name, as it will be used."""
        a = self.artist_var.get().strip()
        if not a and self.info and not self.info.get("error") and not self.info.get("loading"):
            a = self.info.get("artist") or ""
        return splitter.artist_name(a)

    def known_artist(self):
        """The artist as typed or found; '' when blank. None while a link is still being looked up."""
        a = self.artist_var.get().strip()
        if not a and self.info and not self.info.get("error") and not self.info.get("loading"):
            a = self.info.get("artist") or ""
        return a if (a or local_or_known(self.info, self.source())) else None

    def refresh_exists(self):
        """The notice under Song: is <library>\\<Artist>\\<Song> there already?"""
        artist = self.known_artist()
        name = self.current_name()
        folder = None
        if artist is not None and not name.startswith("["):
            d = splitter.song_dir(self.opts(), artist, name)
            folder = d if d.exists() else None
        self.existing = folder
        if folder:
            new = splitter.free_name(self.opts(), artist, name)
            self.exists_lbl.configure(text=f"Already in your library. This import will be saved as \u201c{new}\u201d.")
            self.exists_box.pack(fill="x", pady=(6, 0), after=self.name_entry)
        else:
            self.exists_box.pack_forget()
        self.name_entry.configure(border_color=AMBER_BORDER if folder else BORDER2)

    def refresh_preview(self):
        self.refresh_exists()
        name = self.current_name()
        if self.existing:                      # what will really be written: 'My Song (2)'
            name = splitter.free_name(self.opts(), self.known_artist() or "", name)
        is_file = self.source() == "file"
        ext = (self.info or {}).get("ext") or ".opus"
        artist = self.current_artist()
        items = [("project", splitter.project_rel(name, artist), "")] + splitter.plan(name, self.opts(), ext,
                                                                                    local=is_file, artist=artist)
        notes = {"project": "project", "original": "original", "tuned": "tuned copy", "karaoke": "karaoke · MP3 320"}
        n_files = len(items)
        self.loc_lbl.configure(text="  " + self._short(f"{splitter.location(self.s)}\\{artist}\\{name}\\", 44))
        self.files_btn.configure(text=("Hide files" if self.s.get("show_files") else f"Show {n_files} files"))
        if self.s.get("show_files"):
            self.files_line.pack(fill="x")
            self.preview.pack(fill="x", padx=12, pady=8)
        else:
            self.files_line.pack_forget()
            self.preview.pack_forget()
        if len(items) == 1:
            self.preview.configure(text="Choose what to make.")
            return
        lines = [f"{self.current_artist()}\\", f"   {name}\\"]
        width = max((len(r) for _, r, _ in items if "/" not in r), default=0) + 3
        folder_shown = False
        for key, rel, _ in items:
            if "/" in rel:
                sub, fn = rel.split("/", 1)
                if not folder_shown:
                    lines.append(f"      {sub}\\")
                    folder_shown = True
                lines.append(f"         {fn}")
            else:
                lines.append(f"      {rel.ljust(width)}{notes.get(key, '')}".rstrip())
        self.preview.configure(text="\n".join(lines))

    @staticmethod
    def _short(path, n=44):
        path = str(path)
        return path if len(path) <= n else "…" + path[-(n - 1):]

    def toggle(self, key):
        """original/karaoke: tick or untick. stems_box: Stems on (with the last 4, 6 or 12) or off.
        stems/stems6/stems12: pick 4, 6 or Overnight's 12 stems (this also ticks Stems)."""
        if key == "original" and self.source() != "file":
            return                                  # YouTube always keeps the original
        if key == "stems12" and not overnight.installed():
            self.show("night")                      # a separate download: what it is, and the warning, first
            return
        out = self.s["out"]
        if key == "stems_box":
            on = splitter.one_stem_set(out)
            if on:
                self.s["stems_last"] = on
                out[on] = False
            else:
                last = self.s.get("stems_last", "stems6")
                out[last if last in splitter.STEM_SETS else "stems6"] = True
        elif key in splitter.STEM_SETS:
            for k in splitter.STEM_SETS:
                out[k] = k == key
            self.s["stems_last"] = key
        else:
            out[key] = not out[key]
        if key == "stems_box" or key in splitter.STEM_SETS:       # no stems: show the folder when done
            self.open_folder_var.set(not splitter.stem_keys(out))
        self.save()
        self.refresh_setup()

    def toggle_files(self):
        self.s["show_files"] = not self.s.get("show_files")
        self.save()
        self.refresh_preview()

    def toggle_tune(self, key):
        k = "stems" if key in splitter.STEM_SETS else key
        self.s["tune"][k] = not self.s["tune"][k]
        self.save()
        self.refresh_setup()

    def change_folder(self):
        d = filedialog.askdirectory(parent=self.root, initialdir=splitter.location(self.s),
                                    title="Choose the NiSH Player library folder")
        if d:
            splitter.set_location(d)                # the library, also shown in the cogwheel menu
            self.s["out_root"] = d
            self.save()
            self.refresh_setup()

    def paste(self):
        try:
            self.url_var.set(self.root.clipboard_get().strip())
        except Exception:
            pass

    def save(self):
        self.s.update(self.opts())
        self.s["out_root"] = splitter.load_settings()["out_root"]   # the cogwheel menu may have changed it
        splitter.save_settings(self.s)

    # ----- video info -----
    def _url_changed(self):
        if self._info_job:
            self.root.after_cancel(self._info_job)
        self._info_job = self.root.after(500, self.lookup)

    def lookup(self):
        self._info_job = None
        src = self.current_source()
        self.info_gen += 1
        gen = self.info_gen
        if not src:
            self.info = None
            self.show_info()
            return
        if self.source() == "file":
            if not os.path.isfile(src):
                self.info = {"error": "That file wasn't found."}
            elif Path(src).suffix.lower() not in engine.AUDIO_EXTS:
                self.info = {"error": "That isn't an audio file NiSH Player can read."}
            else:
                try:
                    dur = engine.probe_seconds(src)
                except Exception:
                    dur = None
                self.info = {"title": Path(src).stem, "duration": dur, "ext": Path(src).suffix.lower(),
                             "artist": engine.probe_tags(src).get("artist", ""),
                             "quality": Path(src).suffix.lstrip(".").upper() + " · from this computer"}
            self.show_info()
            return
        if os.path.isfile(src):          # a file path pasted as a link still works
            self.info = {"title": Path(src).stem, "duration": None, "ext": Path(src).suffix.lower(),
                         "quality": "local file"}
            self.show_info()
            return
        if not splitter.is_url(src):
            self.info = {"error": "That doesn't look like a link."}
            self.show_info()
            return
        self.info = {"loading": True}
        self.show_info()

        def work():
            try:
                info = splitter.fetch_info(src)
            except Exception as e:
                msg = str(e).strip().splitlines()[-1] if str(e).strip() else "Couldn't read that link."
                info = {"error": msg.replace("ERROR: ", ""), "url": src}
            self.app.events.put(("yt_info", self, gen, info))

        threading.Thread(target=work, daemon=True).start()

    def got_info(self, gen, info):
        if gen == self.info_gen:
            self.info = info
            self.show_info()

    def show_info(self):
        i = self.info
        is_file = self.source() == "file"
        if not i:
            self.info_title.configure(text="Choose a song on this computer" if is_file else "Paste a link to a song")
            self.info_sub.configure(text="The original is copied, never changed; karaoke and stems are optional."
                                    if is_file else "The best audio is saved as-is; karaoke and stems are optional.",
                                    text_color=MUTED)
            self.name_hint.set("Blank = file name" if is_file else "Blank = video title")
            self.artist_hint.set("Blank = artist in the file, else Unknown Artist" if is_file
                                 else "Blank = artist or channel name")
        elif i.get("loading"):
            self.info_title.configure(text="Looking up the video…")
            self.info_sub.configure(text="", text_color=MUTED)
        elif i.get("error"):
            self.info_title.configure(text="Can't use this file" if is_file else "Can't use this link")
            self.info_sub.configure(text=i["error"][:160], text_color=AMBER_TXT)
        else:
            self.info_title.configure(text=i["title"][:60])
            q = i.get("quality") or ""
            local = q == "local file" or "from this computer" in q
            bits = [fmt_dur(i.get("duration")), q if local else ("best quality: " + q if q else "")]
            self.info_sub.configure(text=" · ".join(b for b in bits if b), text_color=MUTED)
            self.name_hint.set(f"Blank = {i['title'][:40]}")
            self.artist_hint.set(f"Blank = {i['artist'][:40]}" if i.get("artist")
                                 else f"Blank = {splitter.UNKNOWN_ARTIST}")
        self.refresh_night_line()
        self.refresh_preview()

    # ----- Overnight: 12 stems (a separate download, overnight.py) -----
    def refresh_night_line(self):
        """Under the choices while Overnight is picked: how long this song takes on this PC."""
        if not self.s["out"].get("stems12"):
            self.night_line.pack_forget()
            return
        dur = (self.info or {}).get("duration") or 0
        long = f"This song takes {overnight.words(overnight.estimate(dur))}" if dur else \
            f"A song takes {overnight.words(overnight.estimate(233))}"
        self.night_lbl.configure(text=f"Beta. {long}. Leave the PC on and plugged in.")
        self.night_line.pack(fill="x", pady=(2, 0), after=self.choices)

    def _build_night(self):
        p = self.night = ctk.CTkFrame(self.body, fg_color="transparent")
        self._night_tick = None

        def text(parent, **kw):
            lbl = ctk.CTkLabel(parent, text="", font=font(13), anchor="w", justify="left", wraplength=460, **kw)
            return lbl
        self.night_what = text(p, text_color=TEXT2)
        self.night_what.configure(text="Splits a song into 12 stems with Meta's DeFormer: vocals, drums, bass, piano, "
                                       "acoustic guitar, electric guitar, keyboards, strings, brass & woodwinds, "
                                       "pitched percussion, sitar and sound effects.")
        self.night_what.pack(fill="x", pady=(4, 10))
        warn = ctk.CTkFrame(p, fg_color=AMBER_BG, border_color=AMBER_BORDER, border_width=1, corner_radius=8)
        warn.pack(fill="x")
        self.night_warn = text(warn, text_color=AMBER_TXT)
        self.night_warn.configure(wraplength=440)
        self.night_warn.pack(fill="x", padx=12, pady=10)
        self.night_facts = text(p, text_color=MUTED)
        self.night_facts.pack(fill="x", pady=(10, 0))
        self.night_bar = ctk.CTkProgressBar(p, height=6, progress_color=ACCENT, fg_color=BORDER2)
        self.night_msg = text(p, text_color=MUTED)
        self.night_msg.pack(fill="x", pady=(10, 0))
        foot = self.night_foot = ctk.CTkFrame(p, fg_color="transparent")
        foot.pack(fill="x", pady=(14, 4))
        self.night_go = ToolButton(foot, "Download", self.night_action, primary=True, height=36, width=150)
        self.night_go.pack(side="right")
        self.night_back = ToolButton(foot, "Not now", self.night_leave, height=36, width=90)
        self.night_back.pack(side="right", padx=8)
        self.night_remove = ToolButton(foot, "Remove the engine", self.remove_night, height=36)

    def refresh_night(self):
        """The warning and the download; the same page shows the facts (and Remove) once it is there."""
        if self._night_tick:
            self.root.after_cancel(self._night_tick)
            self._night_tick = None
        setup = getattr(self.app, "night_setup", None)
        ready = overnight.installed()
        problem = None if ready else overnight.problem()
        card = overnight.card() or {}
        hours = overnight.words(overnight.estimate(233))          # a song of 3:53, the one it was measured on
        self.night_warn.configure(text=f"This is a Beta version, and it is slow: {hours} per song on this PC. "
                                       "Start it in the evening, and leave the PC on and plugged in. "
                                       "If it is stopped, it can go on where it was."
                                  if card and not problem else
                                  f"This is a Beta version, and it is slow: {hours} per song on a small graphics "
                                  "card.")
        facts = []
        if problem:
            facts = [problem]
        elif card:
            facts = [f"Graphics card: {card['name']}, {card['mb'] / 1024:.0f} GB."]
        if not ready:
            facts.insert(0, f"It is a separate download of {overnight.size() / 1e9:.1f} GB, once. It takes "
                            f"{overnight.DISK / 1e9:.0f} GB on the disk ("
                            f"{(overnight.size() + overnight.DISK) / 1e9:.0f} GB while installing).")
        facts.append("DeFormer is for non-commercial use only (CC BY-NC 4.0).")
        self.night_facts.configure(text="\n".join(facts))
        self.night_bar.pack_forget()
        self.night_remove.pack_forget()
        self.night_msg.configure(text="", text_color=MUTED)
        if setup and setup.running:
            words = {"download": "Downloading", "unpack": "Unpacking", "check": "Trying it on the graphics card"}
            left = setup.left()
            pct = f" {setup.frac * 100:.0f}%" if setup.step != "check" else ""
            self.night_msg.configure(text="Stopping…" if setup.cancelled else words[setup.step] + pct
                                     + (f" · {fmt_left(left)}" if left else "")
                                     + ". You can close this and keep using the player.")
            self.night_bar.set(setup.frac if setup.step != "check" else 1.0)
            self.night_bar.pack(fill="x", pady=(12, 0), before=self.night_msg)
            self.night_go.configure(text="Stop", state="normal", fg_color=ACCENT)
            self.night_back.configure(text="Back")
        elif ready:
            if setup and setup.done:
                self.night_msg.configure(text="Overnight is ready.", text_color=GREEN_TXT)
            self.night_go.configure(text="Use Overnight", state="normal", fg_color=ACCENT)
            self.night_back.configure(text="Back")
            if not (self.app.split_job and self.app.split_job.running):
                self.night_remove.pack(side="left")
        else:
            if setup and setup.error:
                self.night_msg.configure(text=setup.error, text_color=AMBER_TXT)
            had = overnight.have()
            self.night_go.configure(text=f"Download {(overnight.size() - had) / 1e9:.1f} GB" if not had else
                                    f"Go on ({(overnight.size() - had) / 1e9:.1f} GB left)",
                                    state="disabled" if problem else "normal", fg_color=CONTROL if problem else ACCENT)
            self.night_back.configure(text="Back" if problem else "Not now")
        if setup and setup.running and self.night.winfo_exists():
            self._night_tick = self.root.after(500, self._night_again)

    def _night_again(self):
        self._night_tick = None
        if self.night.winfo_exists() and self.night.winfo_manager():
            self.refresh_night()

    def night_action(self):
        """The main button: Download, Stop, or Use Overnight."""
        setup = getattr(self.app, "night_setup", None)
        if setup and setup.running:
            setup.cancelled = True
        elif overnight.installed():
            for k in splitter.STEM_SETS:
                self.s["out"][k] = k == "stems12"
            self.s["stems_last"] = "stems12"
            self.open_folder_var.set(False)
            self.save()
            self.show("setup")
            return
        else:
            self.app.night_setup = OvernightSetup()
        self.refresh_night()

    def night_leave(self):
        self.show("setup")

    def remove_night(self):
        def answer(yes):
            if yes:
                try:
                    overnight.remove()
                except Exception as e:
                    self.night_msg.configure(text=str(e), text_color=AMBER_TXT)
                    return
                self.app.night_setup = None
                self.refresh_night()
        self.app.ask_choice("Remove the Overnight engine", f"This frees {overnight.DISK / 1e9:.0f} GB. Your songs and "
                            "stems stay. To use Overnight again, it has to be downloaded again.",
                            [("Remove", True, True), ("Cancel", None, False)], answer)

    def resume_night(self):
        job = overnight.unfinished()
        if not job or (self.app.split_job and self.app.split_job.running):
            return
        if not overnight.installed():
            self.show("night")
            return
        opts = splitter.default_settings()
        opts.update({k: v for k, v in job["opts"].items() if k in opts or k == "into"})
        opts["workspace"], opts["into"] = not self.app.lanes, "add"      # tracks are open: only saved
        self.app.split_job = SplitJob(self.app, job["source"], job["name"], opts, artist=job["artist"],
                                      into=job["folder"])
        self.show("work")

    def forget_night(self):
        def answer(yes):
            if yes:
                overnight.forget(windows_too=True)
                self.refresh_setup()
        self.app.ask_choice("Forget this split", "The part that is done is thrown away. The song folder stays.",
                            [("Forget it", True, True), ("Cancel", None, False)], answer)

    # ----- suffix settings (cogwheel) -----
    def _build_suffixes(self):
        p = self.suf = ctk.CTkFrame(self.body, fg_color="transparent")
        ctk.CTkLabel(p, text="Added after the song name, with a space. Karaoke is always a high-quality MP3 "
                              "(320 kbps).",
                     font=font(13), text_color=MUTED, anchor="w", wraplength=420, justify="left").pack(
            fill="x", pady=(4, 10))
        grid = ctk.CTkFrame(p, fg_color="transparent")
        grid.pack(fill="x")
        grid.grid_columnconfigure((1, 3), weight=1)
        self.suf_vars = {}
        keys = ["original", "tune", "karaoke", "vocals", "drums", "bass", "guitar", "piano", "other"]
        names = dict(splitter.LABELS, tune="Auto 440")
        for i, k in enumerate(keys):
            r, c = i // 2, (i % 2) * 2
            ctk.CTkLabel(grid, text=names[k], font=font(12), text_color=TEXT2, width=70,
                         anchor="w").grid(row=r, column=c, sticky="w", padx=(0, 6), pady=4)
            v = tk.StringVar(value=self.s["suffixes"][k])
            ctk.CTkEntry(grid, textvariable=v, height=32, font=font(12, mono=True), fg_color=FIELD,
                         border_color=BORDER2, text_color=TEXT).grid(row=r, column=c + 1, sticky="ew",
                                                                     padx=(0, 12 if c == 0 else 0), pady=4)
            self.suf_vars[k] = v
        self.section(p, "STEMS FOLDER")
        self.folder_var = tk.StringVar(value=self.s["stems_folder"])
        ctk.CTkEntry(p, textvariable=self.folder_var, height=34, font=font(12, mono=True), fg_color=FIELD,
                     border_color=BORDER2, text_color=TEXT).pack(fill="x")
        self.section(p, "FORMAT FOR STEMS & THE AUTO440 COPY")
        self.fmt = ctk.CTkSegmentedButton(p, values=["FLAC", "WAV", "MP3 320", "Opus 256"], height=36,
                                          font=font(13), selected_color=ACCENT_SEL,
                                          selected_hover_color=ACCENT_SEL_HOVER, unselected_color=BTN,
                                          unselected_hover_color=BTN_HOVER, text_color=TEXT)
        self.fmt.pack(fill="x")
        ctk.CTkLabel(p, text="FLAC is lossless and about half the size of WAV – the best default.",
                     font=font(11), text_color=DIM, anchor="w").pack(fill="x", pady=(6, 0))
        btns = ctk.CTkFrame(p, fg_color="transparent")
        btns.pack(fill="x", pady=(16, 4))
        ToolButton(btns, "Reset to defaults", self.reset_suffixes, height=36).pack(side="left")
        ToolButton(btns, "Done", self.suffixes_done, primary=True, height=36, width=80).pack(side="right")
        self._load_suffix_fields()

    def _load_suffix_fields(self):
        for k, v in self.suf_vars.items():
            v.set(self.s["suffixes"][k])
        self.folder_var.set(self.s["stems_folder"])
        self.fmt.set({"MP3": "MP3 320", "OPUS": "Opus 256"}.get(self.s["fmt"], self.s["fmt"]))

    def reset_suffixes(self):
        d = splitter.default_settings()
        self.s["suffixes"], self.s["stems_folder"], self.s["fmt"] = d["suffixes"], d["stems_folder"], d["fmt"]
        self._load_suffix_fields()

    def suffixes_done(self):
        for k, v in self.suf_vars.items():
            self.s["suffixes"][k] = v.get().strip() or splitter.DEFAULTS["suffixes"][k]
        self.s["stems_folder"] = self.folder_var.get().strip() or splitter.DEFAULTS["stems_folder"]
        self.s["fmt"] = {"MP3 320": "MP3", "Opus 256": "OPUS"}.get(self.fmt.get(), self.fmt.get())
        self.save()
        self.show("setup")

    # ----- progress view -----
    def _build_work(self):
        p = self.work = ctk.CTkFrame(self.body, fg_color="transparent")
        self.work_name = ctk.CTkLabel(p, text="", font=font(13), text_color=MUTED, anchor="w")
        self.work_name.pack(fill="x", pady=(4, 8))
        self.step_rows = {}
        for k in ("download", "split", "tune", "save", "load"):
            f = ctk.CTkFrame(p, fg_color="transparent")
            row = ctk.CTkFrame(f, fg_color="transparent")
            row.pack(fill="x")
            dot = ctk.CTkLabel(row, text="", width=22, image=icon("dot", CONTROL2, 12))
            dot.pack(side="left")
            lbl = ctk.CTkLabel(row, text=STEP_TEXT[k], font=font(13), anchor="w")
            lbl.pack(side="left", padx=(6, 0))
            meta = ctk.CTkLabel(row, text="", font=font(11, mono=True), text_color=MUTED)
            meta.pack(side="right")
            bar = ctk.CTkProgressBar(f, height=6, progress_color=ACCENT, fg_color=BORDER2)
            self.step_rows[k] = (f, dot, lbl, meta, bar)
        self.work_msg = ctk.CTkLabel(p, text="", font=font(12), text_color=MUTED, anchor="w", justify="left",
                                     wraplength=420)
        self.work_msg.pack(fill="x", pady=(10, 0))
        foot = ctk.CTkFrame(p, fg_color="transparent")
        foot.pack(fill="x", pady=(12, 4))
        self.work_btn = ToolButton(foot, "Cancel", self.cancel_or_back, height=36, width=90)
        self.work_btn.pack(side="right")
        self.show_btn = ToolButton(foot, "Show folder", self.show_folder, height=36)
        self.again_btn = ToolButton(foot, "Split another", self.add_another, height=36, primary=True)

    def refresh_work(self):
        job = self.app.split_job
        if not job:
            return
        self.work_name.configure(text=job.result["name"] if job.result else (job.name or self.current_name()))
        if self.work.winfo_ismapped():
            self.title.configure(text=("Splitting…" if job.local else "Downloading…") if job.running else "Split song")
        for row in self.step_rows.values():
            row[0].pack_forget()
        for k in job.steps:
            f, dot, lbl, meta, bar = self.step_rows[k]
            f.pack(fill="x", pady=4, before=self.work_msg)
            prog = job.progress.get(k, 0.0)
            if k == "split":
                out, _ = splitter.effective(job.opts, job.local)
                n = len(splitter.stem_keys(out))
                how = "overnight" if job.night else "with AI"
                what = f"{n} stems" + (" + karaoke" if out["karaoke"] else "") if n else "karaoke"
                lbl.configure(text=f"Split {how} ({what})")
            elif k == "download":
                lbl.configure(text=job.step_text(k))
            started = k in job.progress
            done = prog >= 1.0 or (k == "load" and job.result is not None)
            active = started and not done and job.running
            if done:
                dot.configure(image=icon("check", GREEN, 14))
                lbl.configure(text_color=TEXT, font=font(13))
                meta.configure(text="")
                bar.pack_forget()
            elif active:
                dot.configure(image=icon("dot", ACCENT, 12))
                lbl.configure(text_color=TEXT, font=font(13, "bold"))
                left = job.left() if k == "split" and job.night else None
                meta.configure(text=(f"{int(prog * 100)}%" if prog > 0 else "starting…")
                               + (f" · {fmt_left(left)}" if left else ""))
                bar.set(prog)
                bar.pack(fill="x", padx=(28, 0), pady=(4, 0))
            else:
                dot.configure(image=icon("dot", CONTROL2, 12))
                lbl.configure(text_color=DIM, font=font(13))
                meta.configure(text="")
                bar.pack_forget()
        self.show_btn.pack_forget()
        self.again_btn.pack_forget()
        if job.running:
            msg = "You can keep using the player meanwhile. The first split also downloads the AI model once."
            if job.night:
                msg = {"battery": "Waiting: the battery is almost empty. Plug in the charger.",
                       "card": "Waiting: the graphics card's memory is full. Close other programs that use it "
                               "(games, video).",
                       None: "Beta. Leave the PC on and plugged in, and keep NiSH Player open. If it is stopped, "
                             "it can go on where it was."}[job.waiting]
            self.work_msg.configure(text=msg, text_color=AMBER_TXT if job.waiting else MUTED)
            self.work_btn.configure(text="Cancel")
        elif job.error:
            self.work_msg.configure(text=job.error, text_color=AMBER_TXT)
            self.work_btn.configure(text="Back")
        else:
            res = job.result
            n = len(res["files"])
            msg = f"Saved {n} file{'s' if n > 1 else ''} in {self._short(res['folder'], 50)}"
            if res.get("tuning"):
                msg += "\n" + res["tuning"]
            if res.get("quiet"):
                msg += "\nNearly silent, so not opened in the player: " + ", ".join(res["quiet"]) + "."
            self.work_msg.configure(text=msg, text_color=GREEN_TXT)
            self.work_btn.configure(text="Close")
            self.again_btn.pack(side="right", padx=8)
            self.show_btn.pack(side="left")

    def cancel_or_back(self):
        job = self.app.split_job
        if job and job.running:
            job.cancelled = True
            self.work_msg.configure(text="Cancelling…")
            return
        if job and job.error:
            self.app.split_job = None
            self.show("setup")
            return
        self.app.split_job = None
        self.close()

    def add_another(self):
        self.app.split_job = None
        self.url_var.set("")
        self.file_var.set("")
        self.artist_var.set("")
        self.name_var.set("")
        self.show("setup")

    def show_folder(self):
        job = self.app.split_job
        if job and job.result:
            open_in_folder(job.result)

    # ----- start -----
    def _start_after_ask(self, into):
        if into is None:
            return                                       # Cancel: back to the sheet as it was
        if into == "replace" and not self.app.confirm_discard():
            return                                       # unsaved changes: the user cancelled
        self.start(into=into)

    def start(self, into=None):
        src = self.current_source()
        if not src or not (splitter.is_url(src) or os.path.isfile(src)) or \
                (self.source() == "file" and not os.path.isfile(src)):
            self.info = {"error": "Choose an audio file first." if self.source() == "file"
                         else "Paste a YouTube link first."}
            self.show_info()
            return
        if self.app.split_job and self.app.split_job.running:
            return
        if self.app.lanes and into is None:
            n = len(self.app.lanes)
            self.app.ask_choice(
                "Tracks are open", f"There {'is' if n == 1 else 'are'} {n} track{'s' if n != 1 else ''} in the "
                "player. What should happen with the imported song?",
                [("Replace tracks", "replace", True), ("Add to tracks", "add", False),
                 ("Download only", "download", False), ("Cancel", None, False)],
                lambda v: self._start_after_ask(v))
            return
        self.save()
        name = self.name_var.get().strip()
        if not name and self.info and self.info.get("title"):
            name = self.info["title"]
        artist = self.known_artist() or ""
        if name:
            name = splitter.free_name(self.opts(), artist, name)   # 'My Song (2)' when the notice showed
        opts = self.opts()
        opts["workspace"] = into != "download"           # Download only: saved, not opened
        opts["into"] = into or "add"
        self.app.split_job = SplitJob(self.app, src, name, opts, artist=artist)
        self.show("work")

    def open_existing(self):
        folder = self.existing
        if not folder:
            return
        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", str(folder)])   # its parent, with it selected
            else:
                subprocess.Popen(["xdg-open", str(folder.parent)])
        except Exception:
            traceback.print_exc()
