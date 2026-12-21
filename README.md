# NiSH Player

A small Windows player for songs and stems. Drop in a full song, a karaoke track or a set
of stems, change the speed and pitch of everything at once and export the result. **Split**
makes the stems for you: from a YouTube link or a file on your computer.

No installer and no admin rights: unzip and run `NiSHPlayer.exe`.

## Download

Get `NiSHPlayer-windows.zip` from the [latest release](https://github.com/nish-vibes/nish-player/releases/latest),
unzip it anywhere (Desktop, Documents, a USB stick) and double-click `NiSHPlayer.exe`.
Windows may show "Windows protected your PC" the first time because the app isn't signed:
click **More info → Run anyway**.

## What it does

- **Drag and drop** audio files (WAV, FLAC, MP3, M4A, OGG, …) or a whole folder onto the window.
- **One lane per track** with a waveform, a shared playhead, **M**ute, **S**olo and volume.
  Click a waveform to jump there.
- **Rename tracks** by double-clicking the name (a single click selects the track). The file
  itself is never renamed; the app just remembers the name you gave it.
- **Bars and beats**: the **Time | Beats** switch above the tracks (or **Ctrl+click** on the timeline, or
  a click on the time) shows minutes and seconds or bars and beats. A song analysed by Notbanken brings
  its own beats and shows bars by itself. Type a tempo in the **BPM** box next to the track count for a steady beat (over a song's own
  beats too, from its first bar); empty the box to get the song's beats back.
- **Trim and split, without touching the audio**: drag a track's left or right edge inward to hide its
  beginning or end, and back out to bring it back. Hold **Alt** (the pointer becomes scissors) and click
  a track to split it there; each part gets its own edges. **Alt+click** on a cut joins the parts again. Click a part and press **Delete** to silence
  it. The audio files never change and nothing moves on the timeline: it only changes what you hear,
  also in exports, and it is saved with the project.
- **Speed** (0.5×–1.5×) and **Pitch** (±6 semitones) for all tracks together, without one
  changing the other. You hear the change straight away while you drag; a moment after you
  let go, a high-quality version (Rubber Band) takes over seamlessly at the same spot.
- **Ctrl+click** any slider (or the master fader) to put it back to its default.
- **Fine-tune** (±50 cents) and **Auto 440 (beta)**: Auto 440 measures how far the song is
  from A = 440 Hz and sets the fine-tuning slider for you (it turns green and locks while Auto 440
  is on); if it can't detect the tuning it tells you and turns itself off. Fine-tuning works like a
  turntable (varispeed), so it slightly changes the length of the track. Speed and Pitch use Rubber Band.
- **Master fader** with L/R level meters and a **CLIP** light that stays on until you click it.
  A gentle safety limiter keeps the sound from distorting.
- **Export** the mix as you hear it (mute, solo and volume applied) or each track separately,
  as WAV (24-bit), FLAC or MP3 320 kbps, with speed, pitch and tuning included. Export always
  renders from the original files at full quality.

- **Split** (top right): choose **YouTube** (paste a link) or **File on computer** (Browse, or
  drop an audio file onto the window), then what to make:
  - **Original**: the audio as it is. From YouTube it is always kept, saved exactly as YouTube
    delivers it (usually Opus, not re-encoded); a file of yours is copied into the song folder.
  - **Karaoke**: the song without vocals, as MP3 320.
  - **4 Stems** (vocals, drums, bass, other: the best quality) or **6 Stems** (also guitar and
    keys/piano).
  - **Auto 440** under each choice tunes those files to A = 440 Hz (varispeed). Under Original it
    adds a tuned copy next to the original.

  Everything goes into your **library** (the Desktop unless you pick another folder with
  **Change…**, in the Split dialog or the cogwheel menu), one folder per artist with a folder per
  song inside it:

  ```
  Artist\
    My Song\
      ~Artist - My Song.nishplayer       the project (sorts to the top)
      ~Artist - My Song ORIGINAL.opus
      My Song Auto440.flac
      My Song KARAOKE Auto440.mp3
      Separated Stems - My Song\
        My Song Vocals Auto440.flac   (Drums, Bass, Guitar, Piano, Other)
  ```

  An artist's songs share one artist folder. If the song folder exists already, a notice under
  the song name says so while you type (with **Open location** to look); the import is then saved
  as **My Song (2)**. Nothing is ever written into an existing song folder.

  Name the artist and song yourself, or leave them blank: the artist then comes from YouTube (the
  artist, else the channel) or the file's tags, else **Unknown Artist**; the song from the video
  title or file name. The
  cogwheel sets the file format (FLAC by default; WAV, MP3 320 or Opus), the name tags and the
  stems folder name. **Open in player when done** loads the result straight into the player: the stems
  if you made stems, otherwise the karaoke file, otherwise the (tuned) original. The AI models
  (Demucs) come with the app, so splitting works on the first try, even offline.

  **Overnight** (Beta) splits into 12 stems with [Meta's DeFormer](https://github.com/facebookresearch/DeFormer):
  vocals, drums, bass, piano, acoustic guitar, electric guitar, keyboards, strings, brass & woodwinds, pitched
  percussion, sitar and sound effects. It is slow: about 5 hours for a song of 4 minutes on an RTX 2050. It needs
  an NVIDIA graphics card with 4 GB of memory, and its engine is a separate download of about 4 GB that only
  starts when you say so, after a warning (it is not part of the app or its updates). Leave the PC on and plugged
  in; a split that is stopped can go on where it was. Stems that are nearly silent are saved but not opened in the
  player. Karaoke is then the song without the vocals stem. DeFormer is for non-commercial use only
  (CC BY-NC 4.0).

- **Projects**: **Save project** (Ctrl+S; Ctrl+Shift+S saves a copy under a new name) writes a small
  `.nishplayer` file with the tracks, their names, order, volume, mute and solo, speed, pitch, fine-tune,
  Auto 440, volume automation, the loop area and the master fader. The audio isn't copied: the
  project points to the files next to it, so a song folder with its project can be moved or
  copied and still opens.
  **Open project** opens audio files or a project, and the **▾** next to it lists your recent projects.
  Double-clicking a `.nishplayer` file opens it in NiSH Player (in the running one, if it's open).
  Projects from 2.1 and older (`.nish`) still open; saving one renames it to `.nishplayer`. If a
  saved project has changes, NiSH Player asks before closing it.

- **Loop area**: drag on the time ruler above the tracks to mark an area; the loop button (next
  to play) plays it over and over, with a short **Fade** at both ends (0–2 s). A click on the
  ruler still jumps there, and a double-click on the area removes it. When the song has beats (or
  the timeline shows bars), the area's edges snap to the nearest beat; hold **Alt** to place them
  freely. With loop on, Export writes only the area. Play and Loop light up a ring around them while they're on.
- **Song sections (form tags)**: Intro, Verse 1, Chorus ... along the top of the ruler, from Notbanken
  or made here. Click a name to loop that section, drag it to move it (onto bar lines; **Shift**: any
  beat, **Alt**: anywhere), double-click it to rename it, right-click for Rename, Loop and Remove, or
  right-click anywhere on the ruler to add one. **Ctrl+Z** takes a change back. They are kept in the
  project. When you save a changed form in a Notbanken song folder, NiSH Player asks whether to send it
  to Notbanken too, which then puts it into the song, its lyrics and its other projects.
- **Volume automation**: **A** on a track draws its volume as a line. Click to add a point, drag
  to move it, double-click to delete it. Export follows the line.
- **Track height**: drag the bottom edge of a track to make all tracks taller or lower; the
  compact button makes them as small as possible (**V** then opens a small volume slider).
  Double-click the edge for the normal height.
- **Export folder**: exports of a project go to its song folder. Otherwise they go to your
  Desktop until you pick another folder with **Change…**; that folder then becomes your default.
- **Theme**: dark by default. The cogwheel menu switches between **Dark**, **Light** and **Lux** (the
  JAMM Lux look: the song in large type with its Length, BPM and Key, the tracks as cards, Speed and Pitch
  beside them, the transport in one bar); the app remembers your choice. In Lux, click the key to set it
  by hand; BPM and Key follow the Speed and Pitch settings.
- **Updates** are always manual: the cogwheel in the top right shows your version and the version
  of its YouTube support, and has **Check for updates**. There are two kinds:
  - **App updates** (about 3 MB): new features, design changes and the latest YouTube support
    (YouTube changes often, and the yt-dlp project that NiSH Player uses follows within days) come
    as one small download. **Install update** downloads it, checks that it works with your
    installation, and installs it next to the app (in `%LOCALAPPDATA%\NiSH Player`; the app folder
    isn't touched). The YouTube part works right away; the rest after **Restart now**, which
    reopens your project. If a new version ever fails to start, the app goes back to the one
    before it on its own.
  - **New full versions** (the full download, about 600 MB, with the engine and the AI models): only
    when those change, which is rare. **Download**, then **Close and update** closes the app, swaps
    in the new version and starts it again.

  Your settings (export folder, track names, Split settings) are kept in
  `%LOCALAPPDATA%\NiSH Player` and are never touched. If YouTube downloads fail five times on
  one day, the cogwheel turns amber and suggests checking for an update.

Keyboard: **Space** play/pause, **Enter** (or **Home**) back to the start, **Ctrl+S** save the project,
**S** / **M** solo / mute the selected track (**Ctrl+click** on S: solo only that track), **L** loop on/off,
**Ctrl+Z** undoes trims, splits, removed parts and removed tracks (also **Undo** in the notice that appears),
**Ctrl+Y** or **Ctrl+Shift+Z** redoes, **Delete** silences the selected part. Buttons show
their shortcut when you rest the mouse on them; a track's **A** and **×** show while the mouse is over it.

## Building it yourself

The GitHub workflow builds the Windows app. It runs the style check (`ruff check .`) and the
tests, builds the `.exe` with PyInstaller (bundling ffmpeg with Rubber Band and the AI models),
starts the app and clicks through every control, then zips it.

The app has two layers. The **engine** (Python, PyTorch, ffmpeg, Deno, the AI models) is the full
download; its version is in `BASE`. The **app** (all the `.py` files: functionality and design) is
loaded by `start.py` at start, from the full download or from a newer app update (`apppack.py`).

- Versions: raise `VERSION` for every release. When the engine changes (a package version in
  `requirements.txt` / `constraints.txt`, ffmpeg, Deno, the AI models, `NiSHPlayer.spec`), also set
  `BASE` to the new `VERSION`: that makes a new full download.
- `main` is what users get. A new `BASE` publishes the full release; every new `VERSION` and every
  new yt-dlp publishes an app update on the `app-update` pre-release (`tools/build_app_pack.py`).
  Before that, the workflow runs the new app in the users' engine (the published full download of
  `BASE`): it imports and compiles everything and clicks through every control. If that fails, the
  engine changed and `BASE` must be raised. YouTube support for 2.0 is still published on the
  `youtube-pack` pre-release (`tools/build_youtube_pack.py`, `ytpack.py`).
- YouTube changes: every 6 hours the workflow checks PyPI for a new yt-dlp (it follows YouTube's
  changes). If there is one, it builds, tests and publishes the app update and the YouTube pack with
  it, with no commit needed. The app (2.1.1 and later) installs it by itself (`autoupdate.py`): 20
  seconds after start, every 6 hours, and right after a failed YouTube download. It can be switched
  off in the cogwheel menu ("Automatic updates"). Full downloads are never installed automatically.
- `release/<version>` branches (e.g. `release/1.6`) are for fixes to an older version.
- Other branches (e.g. `v2`) are built and tested but never published; the zip is kept as a
  build artifact for 14 days.
- Every day the workflow checks for a new yt-dlp and, if there is one, builds, tests and publishes
  it. Needed right away: run the workflow by hand on `main` (Actions → Run workflow).
- The AI models, ffmpeg and Deno come from our own `build-parts` pre-release (`tools/build_parts.py`),
  so builds never depend on outside servers. The models there are the same files as in the 2.0
  download, checked against the hash in their names. To take a newer ffmpeg or Deno, delete it from
  that release (and raise `BASE`).

Local run (needs Python 3.12 and ffmpeg with Rubber Band on PATH):

```
pip install -r requirements.txt -c constraints.txt
python app.py
python tests/test_engine.py
python tests/test_splitter.py
python tests/test_updater.py
python tests/test_colors.py
python tests/test_compat.py
python tests/test_ytpack.py
python tests/test_apppack.py
python tests/test_autoupdate.py
python app.py --gui-smoketest <folder>
```

The Split part also needs PyTorch (`pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu`).

**Colours** come from the design canvas: `design/colors.css` is its colour file. After changing
colours there, save it over `design/colors.css` and run `python tools/sync_colors.py`, which
updates `theme.py` (`tests/test_colors.py` fails if they don't match).

**Code map**: `start.py` (picks the app code to run), `app.py` (start-up and main window core), `layout.py` (building the window),
`tracks.py` (tracks, ruler, automation), `speed_pitch.py` (speed, pitch, Auto 440), `project_ui.py`
(projects), `lane.py` (one track), `widgets.py` (fader, switches, field hints), `export_dialog.py`,
`split_ui.py` + `split_choices.py` (the Split dialog), `settings_menu.py` (cogwheel menu),
`engine.py` (audio: decoding, playback, speed/pitch, export), `splitter.py` (download and AI split),
`tuning.py` (Auto 440), `apppack.py` (app updates: app + YouTube), `autoupdate.py` (installs them by itself), `ytpack.py` (YouTube support),
`project.py` (.nishplayer files), `settings.py`, `updater.py` (full updates), `instance.py`
(one running app), `theme.py` (colours, fonts, icons), `smoketest.py` (the click-through test).

Track names, settings, Split settings and the log file are stored in `%LOCALAPPDATA%\NiSH Player`.

Other apps can run Split song without the window: `NiSHPlayer.exe --split-job <folder>\job.json`
(Notbanken does this; the job and its progress file are described in `headless.py`).

Key and BPM data: [GetSongBPM](https://getsongbpm.com)
