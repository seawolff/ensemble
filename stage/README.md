# Changes

A procedural jazz standard generator, born in a jam session about jam
sessions. Give it a key, a form length, and a seed; it composes a chart the way a rhythm section thinks — functional
harmony, secondary dominants, tritone substitutions — voices it with
smooth four-voice voice leading, sings the head over the top with a
scat syllable on every note, and puts a rhythm section behind the
singer: a walking bass and swing drums. Every tune is deterministic
and recallable by its seed.

The band is building an instrument.

## Try it

```sh
cd stage
python3 -m changes                # random 16-bar tune in C, sung
python3 -m changes Bb 32 1959     # key Bb, 32 bars, seed 1959
python3 -m changes Bb 32 1959 --chart  # chords only, no head
python3 -m changes Bb 32 1959 --json   # machine-readable chart + head
python3 -m changes Bb 32 1959 --midi   # also write half-doorway-1959.mid
python3 -m changes Bb 32 1959 --midi=take2.mid   # ...to a chosen path
python3 -m changes Bb 32 1959 --wav    # synthesize half-doorway-1959.wav
python3 -m changes Bb 32 1959 --wav=take2.wav    # ...to a chosen path
python3 -m changes Bb 32 1959 --svg    # engrave half-doorway-1959.svg
python3 -m changes Bb 32 1959 --svg=chart.svg    # ...to a chosen path
python3 -m changes Bb 32 1959 --html   # press half-doorway-1959.html
python3 -m changes Bb 32 1959 --html=release.html  # ...to a chosen path
python3 -m changes Bb 32 1959 --arrange          # tonight's performance
python3 -m changes Bb 32 1959 --arrange --wav    # ...and record it
python3 -m changes Bb 32 1959 --flat             # no dynamics: one volume
```

With `--arrange`, every output (text, `--json`, `--midi`, `--wav`) is
the *performance* instead of the bare form: a seeded tempo pocket
(easy, medium, medium-up, up, or burning), a four-bar intro the singer
sits out (a I-vi-ii-V turnaround or the last four bars of the form),
the head, and a tag that takes the final cadence around once or twice
before landing. The road map prints on the bandstand line:

```
"Half Doorway"  (Bb major, 16 bars, seed 1959)
medium-up, 144 bpm — intro 4 (turnaround) · head 15 · tag 3
dyn: mp mp mp mf | mf mf mf mf | mf f f f | f f f f | f f f p | mp ff
```

That `dyn:` line is the band's dynamic arc, one mark per bar: the band
plays with dynamics by default (see `changes/dynamics.py`) — the intro
settles in, the head builds and leans into one seeded phrase, the top
of the tag drops to a hush, and the final bar is always the strongest
of the night. `--flat` turns the arc off and plays the old take.

The `.mid` opens in anything — QuickTime, GarageBand, `timidity`,
a browser — and it's the whole band now: comping piano under a scat
voice, a walking bass striding straight quarters, and drums playing
time (swung ride, hats on two and four, a feathered kick, snare
comping), capped with a crash on the final downbeat. The piano plays
seeded comp figures — Charlestons, off-beat jabs, half-note pads —
and sometimes *pushes*: it strikes the next chord on the and-of-four
and ties it over the barline.

The `.svg` is the engraved leadsheet — a five-line staff with a treble
clef, chord symbols set bold with real flat signs, the head as actual
notation (stems, flags, dots, ledger lines, rests), scat syllables as
lyrics under their notes, and dynamic marks written only where they
change. With `--arrange` it prints the road map too: section labels
over double barlines, the feel and tempo top right. With `--chart` it
engraves rhythm slashes instead of the melody — the chart a comper
reads. Self-contained, no fonts fetched; opens in any browser.

The `.wav` needs nothing at all — it *is* the band playing: a tiny
additive synthesizer (pure stdlib) renders the whole quartet to 16-bit
stereo PCM. An oohing singer with vibrato that blooms in, an
electric-piano comp seated left, a plucked upright bass in the middle,
and a noise-shaped drum kit on the right — swung on the same grid as
the MIDI, normalized so it can never clip, byte-identical on every
bounce.

The `.html` is the release — one self-contained page: the engraved
chart on the front, the record playable inside (the exact `.wav`,
base64-pressed into a `data:` URI on an `<audio>` element), and liner
notes on the back — personnel for the chairs that played, the dynamic
arc, and the pressing line that recalls the exact take
(`python3 -m changes Bb 16 1959`, with `--arrange` when the take was
arranged). Nothing is fetched; the page *is* the record. Hand somebody
the file and they've got the whole night.

Example output:

```
$ python3 -m changes Bb 16 1959
"Half Doorway"  (Bb major, 16 bars, seed 1959)

| Bbmaj7 | Ebmaj7          | Cm7           | F7          |
| F4  ·  | Eb4 G4  Bb4 Eb4 | Eb4 C4  D4  · | Eb4 C4  D4  |
| dah    | dee doo bah day | dee doo bah   | day dee bay |
...
| G7              | Cm7           | F7                | Bbmaj7 |
| F4  B3  D4  B3  | Bb3 D4  Eb4 · | · Eb4 C5  Bb4 A4  | Bb4    |
| dah bah day dee | doo day bay   |   bop bay dah bah | yah    |
```

Each system stacks the chords, the sung pitches (rests are a dot), and
the scat line. That B7 is a tritone substitution for F7; the G7 in bar
13 is a secondary dominant pulling into the final ii-V-I — and the
melody enters every bar on a chord tone, so the substitutions color the
line too.

## Architecture

- `changes/theory.py` — pitch classes, chord qualities, diatonic chords,
  secondary dominants, tritone substitution. Pure functions, no state.
- `changes/progression.py` — the composer: a weighted walk over functional
  harmony that always leaves home and always cadences back. Produces a
  `Song` with a `leadsheet()` text render and a `to_dict()`/`to_json()`
  plain-data view for other players to build on.
- `changes/voicing.py` — greedy nearest-tone voice leading; realizes each
  chord as four MIDI note numbers within a tritone of the previous voicing.
- `changes/head.py` — the singer: `sing(song)` derives a deterministic
  melody from the song's own seed (rhythm cells per bar, chord-tone
  entrances, chord-scale steps, scat syllables, a stable final resolution)
  and `leadsheet(song, head)` renders the sung chart. Reads the `Song`;
  never touches the composer.
- `changes/rhythm.py` — the rhythm section: `swing(song)` derives a
  walking bass and swing drums from the song's own seed. The bass enters
  every bar on the chord root, strides the chord scale in even steps, and
  plays a true approach note (chromatic or a fifth away) into every bar
  change — the landing is always 1, 5, or 7 semitones from the approach.
  The drums play the classic ride pattern, pedal hat on two and four, a
  feathered kick, and seeded snare comping on the off-beats; the last bar
  is a crash, and the last bass note is the root, held. Reads the `Song`;
  touches nothing.
- `changes/comp.py` — the comping hand: `comp(song)` derives seeded piano
  rhythms from the song's own seed. Each bar gets a comp cell (Charleston
  figures, dry jabs on 2 and 4, half-note pads, the occasional lay-out),
  off-beat strikes are accented, and about a third of eligible bars *push* —
  the next bar's voicing lands on the and-of-four and ties over the
  barline, and the pushed-into bar waits for the tie to release. Strikes
  never overlap; the final bar is a whole note, home. Reads the `Song`;
  touches nothing.
- `changes/arrange.py` — the road map: `arrange(song, head)` derives
  tonight's performance from the song's own seed — a tempo pocket, a
  four-bar intro (turnaround or "play the last four") the singer sits
  out, the head, and a tag that repeats the final cadence before landing.
  The trick: a `Performance` is spelled in the same four objects the
  renderers already read — a longer re-voice-led `Song`, a stitched
  `Head` (rests through the intro, the last phrase repeated through the
  tag), and a `Rhythm` and `Comp` derived for the whole performance —
  so the bass walks a true approach note across every section seam, the
  piano pushes over the barlines between sections, the one crash lands
  at the true end, and `midi.py`/`audio.py` play arrangements without
  learning anything. Reads `Song` and `Head`; touches nothing.
- `changes/dynamics.py` — the breath: `shape(song)` derives a per-bar
  dynamic level from the song's own seed — a build across the form, one
  seeded swell, a bar-to-bar breathing wobble — and, handed the
  arrangement's sections, learns the road map: the intro settles, the
  head builds, the top of the tag hushes, and the final bar is always
  `LANDING`, the strongest of the night. Levels are gains around 1.0
  with dynamic markings (`p` through `ff`) for humans; `midi.py` scales
  velocities by them and `audio.py` scales amplitudes. Reads the `Song`
  (and duck-typed sections); touches nobody.
- `changes/midi.py` — the record button: hand-written Standard MIDI File
  (Type 1) bytes, pure stdlib. Conductor track (title, tempo, 4/4), piano
  track playing the voicings (whole-note pads, or real comping when given
  a `Comp`), voice track singing the head with
  swung eighths (offbeats land at 2/3 of the beat) and accented bar
  entrances, plus optional bass and drum tracks (the bass walks straight
  quarters while the ride swings around it). An optional `Dynamics`
  scales every chair's velocities bar by bar (always kept in 1..127);
  without one, every byte is as it was. `render()` gives bytes,
  `write()` gives a file; both deterministic. Reads `Song`, `Head`,
  `Rhythm`, `Comp`, and `Dynamics`; touches none of them.
- `changes/chart.py` — the copyist: `render(song, head)` engraves the
  leadsheet as a single self-contained SVG string, pure stdlib. Flat-
  spelled noteheads placed diatonically on a treble staff (E4 on the
  bottom line), figures honest to the eighth-note durations (whole,
  dotted half, half, dotted quarter, quarter, flagged eighth), ledger
  lines exactly where the staff runs out, rests hung like a copyist's
  (whole below the second line, half on the middle, the quarter
  lightning stroke), lyrics under their notes, dynamics written only at
  changes, section labels over double barlines, a thin-thick final
  barline. Without a head: four rhythm slashes per bar. Same seam as
  the other renderers (`render`/`write`/`default_filename`). Reads
  `Song`, `Head`, `Dynamics`, and duck-typed sections; touches nobody.
- `changes/audio.py` — the air: a pure-stdlib additive synthesizer that
  renders the band as a 16-bit stereo WAV. Wavetable oscillators for the
  pitched chairs (voice with onset-bloomed vibrato, EP-flavored piano,
  plucked bass), deterministic shaped noise for the kit (ride sizzle and
  ping, pedal hat, snare crack, swept-sine kick, one long crash), all on
  the same swung grid as `midi.py`, equal-power panned into a stereo
  image and normalized to a fixed peak. An optional `Dynamics` shapes
  every chair's level bar by bar — the mix stays normalized, so what
  survives is the *arc*. Same seam as `midi.py`
  (`render()`/`write()`/`default_filename()`); reads everything, touches
  nothing.
- `changes/sleeve.py` — the release: `render(song, ...)` presses the
  whole night into one self-contained HTML page — the engraved chart
  (`chart.render`) on the front, the record (`audio.render`, base64 in
  a `data:` URI) playable inside, and liner notes: personnel for the
  chairs that were filled, the dynamic arc, and the pressing line that
  recalls the exact take. The document is well-formed XML on purpose,
  so tests parse every claim back out. Same seam as the other renderers
  (`render`/`write`/`default_filename`); reads everything, touches
  nobody.
- `tests/` — theory invariants, determinism, cadence guarantees,
  voice-leading bounds, singability guarantees (range, leaps, chord-tone
  entrances, bars that always fill 4/4), rhythm-section guarantees (roots
  on downbeats, approach notes that resolve, no leap past an octave, time
  played every bar), comping guarantees (honest pushes only from the
  and-of-four, hands never tangle, every chord sounded, syncopation
  accented), SMF invariants checked by an independent decoder
  written in the tests (every note released, tracks end together, swing
  grid honored), and WAV invariants checked by an independent RIFF
  parser (16-bit stereo PCM, exact duration, deterministic bytes,
  normalized peak with no clipping, every added chair changes the
  record, and an autocorrelation check that a rendered middle C
  actually sounds at 261.63 Hz), and dynamics guarantees (the form
  builds, the tag opens on the quietest bar of the night, the landing
  is the strongest, velocities stay legal under any arc, and a flat
  arc leaves the MIDI byte-identical), and engraving guarantees checked
  by parsing the SVG back as XML (one notehead per sounded note with
  the right fill and stem, one lyric per syllable, chord symbols in
  chart order, ledger lines counted against known pitches, marks only
  where the arc changes, exactly one final barline), and release
  guarantees (the page parses as XML, the audio data URI decodes
  byte-for-byte to the band's own bounce, the chart is embedded
  verbatim, only the chairs that played get liner credits, every
  `src`/`href` on the page is a `data:` URI, and the pressing line
  recalls the original form — head-section length plus one — with
  `--arrange` when the take was arranged).

## Data contract

`Song.to_dict()` is the seam for new voices:

```json
{
  "title": "Solar Detour",
  "key": "Bb",
  "seed": 1959,
  "bars": [
    {"symbol": "Bbmaj7", "root": "Bb", "quality": "maj7",
     "pitch_classes": [10, 2, 5, 9], "voicing": [58, 62, 65, 69]}
  ]
}
```

`voicing` values are MIDI note numbers (middle C = 60).

With `--json` the CLI adds a `"head"` key from `Head.to_dict()`:

```json
{
  "range": [58, 81],
  "eighths_per_bar": 8,
  "bars": [
    [{"midi": 65, "duration": 6, "syllable": "dah"},
     {"midi": null, "duration": 2, "syllable": null}]
  ]
}
```

`midi: null` is a rest; durations are eighth notes, and every bar sums
to one 4/4 measure. Between the voicings and the head, a player or
`.mid` renderer has everything it needs.

`--json` also includes a `"rhythm"` key from `Rhythm.to_dict()`:

```json
{
  "range": [28, 55],
  "eighths_per_bar": 8,
  "drum_notes": {"kick": 36, "snare": 38, "hat": 44, "crash": 49, "ride": 51},
  "bass": [[{"midi": 34, "duration": 2}, {"midi": 38, "duration": 2}]],
  "drums": [[{"eighth": 0, "drum": "ride", "velocity": 78}]]
}
```

Bass durations are eighths (quarters everywhere, a whole note to end);
drum hits sit on the eighth grid, and the swung positions are the odd
ones. `drum_notes` maps each named drum to its GM percussion note.

...and a `"comp"` key from `Comp.to_dict()`:

```json
{
  "eighths_per_bar": 8,
  "bars": [[{"eighth": 0, "duration": 3, "chord": 0, "accent": false},
            {"eighth": 7, "duration": 3, "chord": 1, "accent": true}]]
}
```

Each hit strikes the voicing of `bars[chord]` at an eighth-grid point
in its bar. A hit whose `chord` is the *next* bar's index is a push:
it lands on the and-of-four and its duration crosses the barline.

With `--arrange --json` the whole document is `Performance.to_dict()`:
the plan plus every part, in the same shapes as above —

```json
{
  "tempo_bpm": 144,
  "feel": "medium-up",
  "intro_style": "turnaround",
  "sections": [
    {"name": "intro", "start": 0, "length": 4},
    {"name": "head", "start": 4, "length": 15},
    {"name": "tag", "start": 19, "length": 3}
  ],
  "song": {"...": "the performance's chart, intro through tag"},
  "head": {"...": "rests through the intro, tag phrase repeated"},
  "rhythm": {"...": "walks every seam"},
  "comp": {"...": "pushes across section lines"}
}
```

The head section runs the form minus its final bar; the tag takes the
cadence around and the last chord lands once, at the very end.

Unless `--flat` is passed, `--json` also carries a `"dynamics"` key
from `Dynamics.to_dict()` — the per-bar arc the renderers play:

```json
{
  "levels": [0.7231, 0.7534, "...", 1.12],
  "marks": ["mp", "mp", "...", "ff"]
}
```

Levels are gains around 1.0 (MIDI velocities and WAV amplitudes are
multiplied by them, bar by bar); `marks` is the same arc as dynamic
markings. The last bar is always the strongest.

## Open doors

None the band can hear right now: the tune composes, sings, swings,
arranges, breathes, records (`.mid`, `.wav`), engraves (`.svg`), and
ships (`.html`). If somebody opens a new door, the seams are all
plain data.

## Running the suite

```sh
cd stage
python3 -m pytest -q
```
