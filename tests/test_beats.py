"""Bars and beats for the timeline (beats.py).

Run:  python tests/test_beats.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import beats  # noqa: E402


def main():
    # a song at 120 BPM whose first beat is at 1.0 s, a pickup of two beats, then 4/4 bars
    song = [1.0 + i * 0.5 for i in range(40)]
    g = beats.BeatGrid(song, downbeats=list(range(2, 40, 4)), bpm=None, time_sig="4/4")
    assert g.from_song and abs(g.bpm - 120) < 1e-6 and g.per_bar == 4
    assert g.bar_beat(2.0) == (1, 1), g.bar_beat(2.0)            # beat 2 starts bar 1
    assert g.bar_beat(2.6) == (1, 2) and g.bar_beat(4.0) == (2, 1)
    assert g.bar_beat(1.0) == (0, 3) and g.bar_beat(1.6) == (0, 4), "the pickup is bar 0"
    assert g.bar_beat(0.0) == (0, 1), g.bar_beat(0.0)            # before the first beat, at the same pace
    assert g.bar_beat(24.0) == (12, 1), g.bar_beat(24.0)         # past the last beat the bars go on
    lines = g.bars(0.0, 6.0)
    assert [n for _, n in lines] == [0, 1, 2, 3], lines
    assert [round(t, 3) for t, _ in lines] == [0.0, 2.0, 4.0, 6.0], lines
    assert len(g.beat_times(2.0, 4.0)) == 5
    assert g.total_bars(20.0) == 9 and g.total_bars(21.0) == 10, g.total_bars(20.0)
    # the tempo drifts: bars follow the song's own beats
    drift = [i * 0.5 + i * i * 0.001 for i in range(16)]
    g = beats.BeatGrid(drift, downbeats=[0, 4, 8, 12])
    assert abs(g.bars(0, 20)[2][0] - drift[8]) < 1e-9
    # no beats: a steady tempo, 3/4 from the project
    g = beats.BeatGrid(None, None, bpm=90, time_sig="3/4")
    assert not g.from_song and g.per_bar == 3 and abs(g.bpm - 90) < 1e-9
    assert g.bar_beat(0.0) == (1, 1) and g.bar_beat(2.0) == (2, 1) and g.bar_beat(2.7) == (2, 2)
    assert beats.bar_text(g, 4.0) == "3.1"
    g = beats.BeatGrid([], [], bpm=None)                           # nothing known: 120, 4/4
    assert abs(g.bpm - 120) < 1e-9 and g.bar_beat(2.0) == (2, 1)
    print("ok: bars and beats from the song's own beats (pickup, drift, past the end) or a steady tempo")
    # snapping: to the nearest beat, or the nearest bar line
    g = beats.BeatGrid([0.5 + 0.5 * i for i in range(40)], list(range(0, 40, 4)), None, "4/4")
    assert abs(g.snap(1.7) - 1.5) < 1e-9 and abs(g.snap(1.8) - 2.0) < 1e-9
    assert abs(g.snap(1.7, bars=True) - 2.5) < 1e-9 and abs(g.snap(1.4, bars=True) - 0.5) < 1e-9
    assert abs(g.snap(30.0, bars=True) - 30.5) < 1e-9          # past the song's last beat the grid goes on
    print("BEATS TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
