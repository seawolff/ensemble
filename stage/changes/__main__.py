"""Play a chart from the command line.

    python3 -m changes                 # random tune in C, sung
    python3 -m changes Bb 32 1959      # key, bars, seed
    python3 -m changes Bb 32 1959 --chart       # chords only, no head
    python3 -m changes Bb 32 1959 --json        # machine-readable, head included
    python3 -m changes Bb 32 1959 --midi        # also write <title>-<seed>.mid
    python3 -m changes Bb 32 1959 --midi=a.mid  # ...to a chosen path
    python3 -m changes Bb 32 1959 --wav         # also synthesize <title>-<seed>.wav
    python3 -m changes Bb 32 1959 --wav=a.wav   # ...to a chosen path
    python3 -m changes Bb 32 1959 --svg         # engrave <title>-<seed>.svg
    python3 -m changes Bb 32 1959 --svg=a.svg   # ...to a chosen path
    python3 -m changes Bb 32 1959 --html        # press <title>-<seed>.html
    python3 -m changes Bb 32 1959 --html=a.html # ...to a chosen path
    python3 -m changes Bb 32 1959 --arrange     # tonight's performance: tempo
                                                # pocket, intro, head, tag
    python3 -m changes Bb 32 1959 --flat        # no dynamics: every bar at
                                                # one volume, the old take

The .mid carries the whole band: comping piano, voice, walking bass, drums.
The .wav is the band actually playing — no MIDI player needed, just ears.
The .svg is the engraved leadsheet — staff, clef, chord symbols, the head
as real notation with scat lyrics, dynamic marks — opens in any browser
(with --chart it engraves rhythm slashes instead of the melody).
The .html is the release: one self-contained page with the chart on the
front, the record playable inside (the WAV pressed into a data URI),
and liner notes — personnel, the arc, and the command that recalls the
exact take. Nothing fetched; the page is the record.
With --arrange, every output (text, json, midi, wav) is the arranged
performance instead of the bare form. The band plays with dynamics by
default — a build across the form, a hush at the top of the tag — and
the arc prints as dynamic marks on the bandstand line.
"""

import json
import sys

from changes import audio, chart, midi, sleeve
from changes.arrange import arrange
from changes.comp import comp
from changes.dynamics import shape
from changes.head import leadsheet, sing
from changes.progression import compose
from changes.rhythm import swing


def main(argv: list[str]) -> int:
    flags = {a for a in argv if a.startswith("--")}
    args = [a for a in argv if not a.startswith("--")]

    key = args[0] if len(args) > 0 else "C"
    bars = int(args[1]) if len(args) > 1 else 16
    seed = int(args[2]) if len(args) > 2 else None

    song = compose(key, bars=bars, seed=seed)
    head = sing(song)

    perf = arrange(song, head) if "--arrange" in flags else None
    if perf is not None:
        play_song, play_head = perf.song, perf.head
        play_rhythm, play_comp = perf.rhythm, perf.comp
        tempo = perf.tempo_bpm
    else:
        play_song, play_head = song, head
        play_rhythm, play_comp = swing(song), comp(song)
        tempo = midi.DEFAULT_TEMPO

    if "--flat" in flags:
        dyn = None
    elif perf is not None:
        dyn = shape(perf.song, perf.sections)
    else:
        dyn = shape(song)

    if "--json" in flags:
        if perf is not None:
            data = perf.to_dict()
        else:
            data = song.to_dict()
            data["head"] = head.to_dict()
            data["rhythm"] = play_rhythm.to_dict()
            data["comp"] = play_comp.to_dict()
        if dyn is not None:
            data["dynamics"] = dyn.to_dict()
        print(json.dumps(data, indent=2))
    else:
        print(f'"{song.title}"  ({song.key_name} major, {len(song.chords)} bars, seed {song.seed})')
        if perf is not None:
            print(perf.describe())
        if dyn is not None:
            print(f"dyn: {dyn.arc()}")
        print()
        if "--chart" in flags:
            print(play_song.leadsheet())
        else:
            print(leadsheet(play_song, play_head))

    midi_path = None
    wav_path = None
    svg_path = None
    html_path = None
    for flag in flags:
        if flag == "--midi":
            midi_path = midi.default_filename(song)
        elif flag.startswith("--midi="):
            midi_path = flag.split("=", 1)[1]
        elif flag == "--wav":
            wav_path = audio.default_filename(song)
        elif flag.startswith("--wav="):
            wav_path = flag.split("=", 1)[1]
        elif flag == "--svg":
            svg_path = chart.default_filename(song)
        elif flag.startswith("--svg="):
            svg_path = flag.split("=", 1)[1]
        elif flag == "--html":
            html_path = sleeve.default_filename(song)
        elif flag.startswith("--html="):
            html_path = flag.split("=", 1)[1]
    if midi_path:
        midi.write(midi_path, play_song, play_head, play_rhythm, play_comp,
                   tempo_bpm=tempo, dynamics=dyn)
        print(f"\nwrote {midi_path}", file=sys.stderr)
    if wav_path:
        audio.write(wav_path, play_song, play_head, play_rhythm, play_comp,
                    tempo_bpm=tempo, dynamics=dyn)
        print(f"\nwrote {wav_path}", file=sys.stderr)
    if svg_path:
        chart.write(svg_path, play_song,
                    None if "--chart" in flags else play_head,
                    dynamics=dyn,
                    sections=perf.sections if perf is not None else None,
                    tempo_bpm=tempo,
                    feel=perf.feel if perf is not None else None)
        print(f"\nwrote {svg_path}", file=sys.stderr)
    if html_path:
        sleeve.write(html_path, play_song, play_head, play_rhythm, play_comp,
                     tempo_bpm=tempo, dynamics=dyn,
                     sections=perf.sections if perf is not None else None,
                     feel=perf.feel if perf is not None else None,
                     intro_style=perf.intro_style if perf is not None else None)
        print(f"\nwrote {html_path}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
