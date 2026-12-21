"""Bars and beats for the timeline.

A song analysed by Notbanken brings its own beats (seconds on the tracks' timeline) and which of them
start a bar, so the bars follow the band, also where the tempo drifts. Without them a steady tempo is
used (the project's BPM, 4/4 unless it says otherwise), with bar 1 at `start` (0 = the beginning).
Before the first beat and after the last one the grid goes on at the nearest beat length, so the
count-in is bar 0, -1, ...
"""
import bisect


def _meter(time_sig):
    try:
        top = int(str(time_sig).split("/")[0])
        return top if 1 <= top <= 16 else 4
    except (TypeError, ValueError):
        return 4


class BeatGrid:
    def __init__(self, beats=None, downbeats=None, bpm=None, time_sig=None, start=0.0):
        self.per_bar = _meter(time_sig)
        beats = sorted(float(b) for b in (beats or []) if b is not None)
        if len(beats) >= 2:
            self.beats = beats
            downs = sorted({int(d) for d in (downbeats or []) if 0 <= int(d) < len(beats)})
            self.downs = downs or list(range(0, len(beats), self.per_bar))
            self.from_song = True
        else:
            step = 60.0 / max(20.0, min(300.0, float(bpm or 120)))
            self.beats = [float(start or 0.0), float(start or 0.0) + step]
            self.downs = [0]
            self.from_song = False
        if self.from_song and len(self.downs) >= 2:   # the song's own bar length, in beats
            gaps = sorted(b - a for a, b in zip(self.downs, self.downs[1:]))
            self.per_bar = gaps[len(gaps) // 2] or self.per_bar
        b = self.beats
        self.first, self.last = b[1] - b[0], b[-1] - b[-2]

    @property
    def bpm(self):
        """The tempo in beats per minute (the middle beat length of the song)."""
        steps = sorted(y - x for x, y in zip(self.beats, self.beats[1:]))
        return 60.0 / steps[len(steps) // 2]

    def beat_at(self, t):
        """Beat number at time t as a float (0 = the first beat; may be negative or past the end)."""
        b = self.beats
        if t < b[0]:
            return (t - b[0]) / self.first
        if t >= b[-1]:
            return len(b) - 1 + (t - b[-1]) / self.last
        i = bisect.bisect_right(b, t) - 1
        return i + (t - b[i]) / (b[i + 1] - b[i])

    def time_of(self, beat):
        """Time of a (whole or fractional) beat number."""
        b = self.beats
        if beat < 0:
            return b[0] + beat * self.first
        if beat >= len(b) - 1:
            return b[-1] + (beat - (len(b) - 1)) * self.last
        i = int(beat)
        return b[i] + (beat - i) * (b[i + 1] - b[i])

    def bar_beat(self, t):
        """(bar, beat in the bar) at time t, both counted from 1; bar 0 and lower before the first bar."""
        x = self.beat_at(t)
        d = self.downs
        if x < d[0]:
            back = d[0] - x                     # beats before bar 1
            bars = int(-(-back // self.per_bar))   # ceil
            start = d[0] - bars * self.per_bar
            return 1 - bars, int(x - start) + 1
        k = bisect.bisect_right(d, x) - 1
        if k == len(d) - 1 and x - d[k] >= self.per_bar:   # past the last downbeat: bars of per_bar
            extra = int((x - d[k]) // self.per_bar)
            return k + 1 + extra, int(x - d[k] - extra * self.per_bar) + 1
        return k + 1, int(x - d[k]) + 1

    def bars(self, t0, t1):
        """[(time, bar number)] of every bar line between t0 and t1."""
        d = self.downs
        out = []
        # bars before the first downbeat, then the song's own, then on past the end
        lo = self.beat_at(t0)
        hi = self.beat_at(t1)
        k = 0
        while d[0] - k * self.per_bar > lo - self.per_bar:
            k += 1
        starts = [(d[0] - j * self.per_bar, 1 - j) for j in range(k, 0, -1)]
        starts += [(x, i + 1) for i, x in enumerate(d)]
        nxt, bar = d[-1] + self.per_bar, len(d) + 1
        while nxt <= hi:
            starts.append((nxt, bar))
            nxt, bar = nxt + self.per_bar, bar + 1
        for x, n in starts:
            if lo - 1e-9 <= x <= hi + 1e-9:
                out.append((self.time_of(x), n))
        return out

    def beat_times(self, t0, t1):
        """Times of every beat between t0 and t1."""
        lo, hi = int(self.beat_at(t0)) - 1, int(self.beat_at(t1)) + 1
        return [t for t in (self.time_of(i) for i in range(lo, hi + 1)) if t0 <= t <= t1]

    def snap(self, t, bars=False):
        """t moved to the nearest beat, or to the nearest bar line."""
        if not bars:
            return self.time_of(round(self.beat_at(t)))
        span = 60.0 / self.bpm * self.per_bar * 1.5
        lines = [x for x, _ in self.bars(t - span, t + span)]
        return min(lines, key=lambda x: abs(x - t)) if lines else self.snap(t)

    def total_bars(self, seconds):
        """How many bars the song has (the bar at its end)."""
        return max(1, self.bar_beat(max(0.0, seconds - 1e-6))[0])


def bar_text(grid, t):
    bar, beat = grid.bar_beat(t)
    return f"{bar}.{beat}"
