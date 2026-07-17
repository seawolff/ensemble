"""The copyist: an engraved SVG leadsheet, pure stdlib.

For four rounds the chart lived as monospace text. `render(song, head)`
engraves it the way a fake book would: a five-line staff per system,
a treble clef, chord symbols set bold above each bar, the head as real
notation — flat-spelled noteheads with stems, flags, dots, and ledger
lines, rests where the singer breathes — scat syllables as lyrics under
their notes, dynamic marks written only where they change (the oldest
copyist convention), and section labels over double barlines when the
band plays an arrangement. Without a head it engraves rhythm slashes,
four to the bar, the chart a comper actually reads.

The output is a single self-contained SVG string: no fonts fetched, no
scripts, opens in any browser. Same song in, same bytes out. Reads
`Song`, `Head`, `Dynamics`, and (duck-typed) the arrangement's
sections; touches nobody's module.
"""

from __future__ import annotations

from typing import Iterable
from xml.sax.saxutils import escape

from changes.dynamics import Dynamics
from changes.head import Head
from changes.progression import Song
from changes.theory import note_name

# --- Geometry (px). One diatonic step is half a staff space. -----------------

STEP = 4                 # vertical distance of one letter name
SPACE = 2 * STEP         # one staff space
STAFF_HEIGHT = 4 * SPACE # five lines
WIDTH = 1040
MARGIN = 40
HEADER = 96
SYSTEM_HEIGHT = 140      # staff plus chords above, lyrics and marks below
_CHORD_DY = 34           # chord baseline, from system top
_SECTION_DY = 14         # section label baseline, from system top
_STAFF_DY = 48           # top staff line, from system top
_LYRIC_DY = 22           # lyric baseline, below bottom staff line
_DYN_DY = 40             # dynamic mark baseline, below bottom staff line

_PAD_LEFT = 18           # room inside a bar before beat one (accidentals)
_PAD_RIGHT = 10
_CLEF_PAD = 26           # extra indent in a system's first bar, past the clef

_STEM = 26               # stem length
_LEDGER = 14             # ledger line width

_INK = "#1c1913"
_PAPER = "#fdfbf4"

# Flat-leaning spellings, matching theory.NOTE_NAMES: pitch class ->
# (letter index C=0..B=6, needs a flat sign).
_PC_SPELLING = {
    0: (0, False), 1: (1, True), 2: (1, False), 3: (2, True),
    4: (2, False), 5: (3, False), 6: (4, True), 7: (4, False),
    8: (5, True), 9: (5, False), 10: (6, True), 11: (6, False),
}

_BOTTOM_LINE = 30        # diatonic number of E4, the treble staff's floor
_MIDDLE_LINE = 34        # B4: stems flip here
_TOP_LINE = 38           # F5


def _fmt(v: float) -> str:
    """Compact coordinate text: 12.0 -> '12', 12.34 -> '12.3'."""
    return f"{round(v, 1):g}"


def _diatonic(midi: int) -> tuple[int, bool]:
    """(diatonic number, flat?) for a MIDI note, spelled with flats.

    Diatonic numbers count letter names: C0 = 7, one per staff step.
    E4 (the treble staff's bottom line) is 30.
    """
    letter, flat = _PC_SPELLING[midi % 12]
    octave = midi // 12 - 1
    return octave * 7 + letter, flat


def pretty_symbol(chord) -> str:
    """A chord symbol set like a copyist would: real flat signs."""
    return note_name(chord.root).replace("b", "♭") + \
        chord.quality.replace("b5", "♭5")


# --- Note figures: duration in eighths -> engraving --------------------------

def _figure(duration: int) -> tuple[bool, bool, bool, bool]:
    """(open head, stem, flag, dot) for a duration in eighth notes."""
    if duration >= 8:
        return True, False, False, False       # whole
    if duration >= 6:
        return True, True, False, True         # dotted half
    if duration >= 4:
        return True, True, False, False        # half
    if duration == 3:
        return False, True, False, True        # dotted quarter
    if duration == 2:
        return False, True, False, False       # quarter
    return False, True, True, False            # eighth


class _SVG:
    """A tiny element sink; everything gets a class so tests can read it."""

    def __init__(self) -> None:
        self.parts: list[str] = []

    def line(self, x1, y1, x2, y2, cls, width=1.1) -> None:
        self.parts.append(
            f'<line class="{cls}" x1="{_fmt(x1)}" y1="{_fmt(y1)}" '
            f'x2="{_fmt(x2)}" y2="{_fmt(y2)}" stroke="{_INK}" '
            f'stroke-width="{_fmt(width)}"/>'
        )

    def rect(self, x, y, w, h, cls, fill=_INK) -> None:
        self.parts.append(
            f'<rect class="{cls}" x="{_fmt(x)}" y="{_fmt(y)}" '
            f'width="{_fmt(w)}" height="{_fmt(h)}" fill="{fill}"/>'
        )

    def text(self, x, y, s, cls, anchor="start", **data) -> None:
        extra = "".join(f' data-{k}="{escape(str(v))}"' for k, v in data.items())
        self.parts.append(
            f'<text class="{cls}" x="{_fmt(x)}" y="{_fmt(y)}" '
            f'text-anchor="{anchor}"{extra}>{escape(s)}</text>'
        )

    def path(self, d, cls, fill="none", width=0.0, **data) -> None:
        stroke = f' stroke="{_INK}" stroke-width="{_fmt(width)}"' if width else ""
        extra = "".join(f' data-{k}="{escape(str(v))}"' for k, v in data.items())
        self.parts.append(
            f'<path class="{cls}" d="{d}" fill="{fill}"'
            f'{stroke} stroke-linecap="round"{extra}/>'
        )

    def ellipse(self, cx, cy, rx, ry, angle, cls, fill, **data) -> None:
        extra = "".join(f' data-{k}="{escape(str(v))}"' for k, v in data.items())
        stroke = "" if fill != "none" else f' stroke="{_INK}" stroke-width="1.6"'
        self.parts.append(
            f'<ellipse class="{cls}" cx="0" cy="0" rx="{_fmt(rx)}" '
            f'ry="{_fmt(ry)}" fill="{fill}"{stroke}{extra} '
            f'transform="translate({_fmt(cx)} {_fmt(cy)}) rotate({angle})"/>'
        )


def _draw_clef(svg: _SVG, x: float, top: float) -> None:
    """A hand-drawn treble clef, simplified but unmistakable."""
    mid = top + 2 * SPACE
    d = (
        f"M {_fmt(x)},{_fmt(top - 8)} "
        f"C {_fmt(x + 7)},{_fmt(top - 2)} {_fmt(x + 6)},{_fmt(top + 8)} "
        f"{_fmt(x - 1)},{_fmt(top + 15)} "
        f"C {_fmt(x - 7)},{_fmt(top + 21)} {_fmt(x - 7)},{_fmt(mid + 6)} "
        f"{_fmt(x + 1)},{_fmt(mid + 7)} "
        f"C {_fmt(x + 7)},{_fmt(mid + 8)} {_fmt(x + 9)},{_fmt(mid + 1)} "
        f"{_fmt(x + 4)},{_fmt(mid - 2)} "
        f"C {_fmt(x - 1)},{_fmt(mid - 4)} {_fmt(x - 3)},{_fmt(mid + 2)} "
        f"{_fmt(x + 1)},{_fmt(mid + 3)} "
        f"M {_fmt(x + 1)},{_fmt(top - 8)} "
        f"L {_fmt(x + 1)},{_fmt(top + STAFF_HEIGHT + 5)} "
        f"C {_fmt(x + 1)},{_fmt(top + STAFF_HEIGHT + 9)} "
        f"{_fmt(x - 5)},{_fmt(top + STAFF_HEIGHT + 9)} "
        f"{_fmt(x - 5)},{_fmt(top + STAFF_HEIGHT + 5)}"
    )
    svg.path(d, "clef", width=1.9)


def _draw_note(svg: _SVG, x: float, bottom: float, midi: int,
               duration: int) -> None:
    """One notehead with its accidental, ledgers, stem, flag, and dot."""
    dnum, flat = _diatonic(midi)
    y = bottom - (dnum - _BOTTOM_LINE) * STEP
    open_head, stem, flag, dot = _figure(duration)

    # Ledger lines, below the staff and above it.
    ld = _BOTTOM_LINE - 2
    while ld >= dnum:
        svg.line(x - _LEDGER / 2, bottom + (_BOTTOM_LINE - ld) * STEP,
                 x + _LEDGER / 2, bottom + (_BOTTOM_LINE - ld) * STEP, "ledger")
        ld -= 2
    ld = _TOP_LINE + 2
    while ld <= dnum:
        svg.line(x - _LEDGER / 2, bottom - (ld - _BOTTOM_LINE) * STEP,
                 x + _LEDGER / 2, bottom - (ld - _BOTTOM_LINE) * STEP, "ledger")
        ld += 2

    if flat:
        svg.text(x - 8.5, y + 3.5, "♭", "accidental", anchor="end")

    fill = "none" if open_head else _INK
    svg.ellipse(x, y, 4.6, 3.4, -18, "note", fill, midi=midi, dur=duration)

    if stem:
        if dnum < _MIDDLE_LINE:   # stem up, right side
            sx, sy1, sy2 = x + 4.1, y - 1, y - _STEM
        else:                     # stem down, left side
            sx, sy1, sy2 = x - 4.1, y + 1, y + _STEM
        svg.line(sx, sy1, sx, sy2, "stem", width=1.3)
        if flag:
            droop = 1 if dnum < _MIDDLE_LINE else -1
            d = (f"M {_fmt(sx)},{_fmt(sy2)} "
                 f"C {_fmt(sx + 6)},{_fmt(sy2 + 5 * droop)} "
                 f"{_fmt(sx + 8)},{_fmt(sy2 + 11 * droop)} "
                 f"{_fmt(sx + 3.5)},{_fmt(sy2 + 17 * droop)}")
            svg.path(d, "flag", width=1.6)

    if dot:
        dot_y = y - STEP if dnum % 2 == 0 else y  # dots live in spaces
        svg.parts.append(
            f'<circle class="dot" cx="{_fmt(x + 8)}" cy="{_fmt(dot_y)}" '
            f'r="1.7" fill="{_INK}"/>'
        )


def _draw_rest(svg: _SVG, x: float, top: float, duration: int) -> None:
    """A rest sized to its duration, hung on the staff like a copyist's."""
    mid = top + 2 * SPACE
    if duration >= 8:      # whole: hangs below the second line
        svg.rect(x - 5, top + SPACE, 10, 3.4, "rest")
    elif duration >= 4:    # half: sits on the middle line
        svg.rect(x - 5, mid - 3.4, 10, 3.4, "rest")
    elif duration >= 2:    # quarter: the lightning stroke
        d = (f"M {_fmt(x - 3)},{_fmt(mid - 9)} L {_fmt(x + 3)},{_fmt(mid - 2)} "
             f"L {_fmt(x - 3)},{_fmt(mid + 3)} L {_fmt(x + 3)},{_fmt(mid + 10)}")
        svg.path(d, "rest", width=2.4, dur=duration)
        if duration == 3:  # dotted quarter rest (rare, but honest)
            svg.parts.append(
                f'<circle class="dot" cx="{_fmt(x + 7)}" cy="{_fmt(mid - 4)}" '
                f'r="1.7" fill="{_INK}"/>'
            )
    else:                  # eighth: a dot and a slash
        svg.parts.append(
            f'<circle class="rest" cx="{_fmt(x - 2)}" cy="{_fmt(mid - 4)}" '
            f'r="2" fill="{_INK}"/>'
        )
        svg.line(x + 2, mid - 4, x - 2, mid + 8, "rest-tail", width=1.6)


def default_filename(song: Song) -> str:
    """A recallable filename: slugged title plus the seed."""
    slug = "-".join(song.title.lower().split())
    return f"{slug}-{song.seed}.svg"


def render(song: Song, head: Head | None = None, *,
           dynamics: Dynamics | None = None,
           sections: Iterable | None = None,
           tempo_bpm: int | None = None,
           feel: str | None = None,
           bars_per_line: int = 4) -> str:
    """Engrave the leadsheet as a self-contained SVG string.

    With a `head`, the melody is real notation with lyrics; without one,
    each bar gets four rhythm slashes. `dynamics` adds marks where they
    change; `sections` (duck-typed: name/start/length) adds labels and
    double barlines; `tempo_bpm`/`feel` set the top-right tempo text.
    """
    nbars = len(song.chords)
    nsystems = (nbars + bars_per_line - 1) // bars_per_line
    height = HEADER + nsystems * SYSTEM_HEIGHT + 20
    bar_w = (WIDTH - 2 * MARGIN) / bars_per_line

    starts: dict[int, str] = {}
    if sections is not None:
        starts = {s.start: s.name for s in sections}
    marks = dynamics.marks() if dynamics is not None else None

    svg = _SVG()
    svg.rect(0, 0, WIDTH, height, "paper", fill=_PAPER)

    # -- Header -----------------------------------------------------------
    svg.text(WIDTH / 2, 42, song.title, "title", anchor="middle")
    svg.text(MARGIN, 74,
             f"{song.key_name} major · {nbars} bars · seed {song.seed}",
             "subtitle")
    if tempo_bpm is not None:
        tempo = f"♩ = {tempo_bpm}"
        if feel:
            tempo = f"{feel} · {tempo}"
        svg.text(WIDTH - MARGIN, 74, tempo, "tempo", anchor="end")

    # -- Systems ----------------------------------------------------------
    for bar in range(nbars):
        system, col = divmod(bar, bars_per_line)
        sys_top = HEADER + system * SYSTEM_HEIGHT
        staff_top = sys_top + _STAFF_DY
        staff_bottom = staff_top + STAFF_HEIGHT
        x0 = MARGIN + col * bar_w

        if col == 0:
            for i in range(5):  # the staff itself, drawn once per system
                y = staff_top + i * SPACE
                bars_in_system = min(bars_per_line, nbars - bar)
                svg.line(MARGIN, y, MARGIN + bars_in_system * bar_w, y, "staff")
            _draw_clef(svg, MARGIN + 12, staff_top)

        # Barline opening this bar (the final barline is drawn after the loop).
        svg.line(x0, staff_top, x0, staff_bottom, "barline")
        if bar in starts and bar != 0:
            svg.line(x0 - 4, staff_top, x0 - 4, staff_bottom, "double")

        if bar in starts:
            svg.text(x0 + 2, sys_top + _SECTION_DY, starts[bar].upper(),
                     "section")

        svg.text(x0 + 4, sys_top + _CHORD_DY, pretty_symbol(song.chords[bar]),
                 "chord")

        if marks is not None and (bar == 0 or marks[bar] != marks[bar - 1]):
            svg.text(x0 + 4, staff_bottom + _DYN_DY, marks[bar], "dyn")

        pad_left = _PAD_LEFT + (_CLEF_PAD if col == 0 else 0)
        span = bar_w - pad_left - _PAD_RIGHT

        if head is None:
            for beat in range(4):  # rhythm slashes: the comper's chart
                x = x0 + pad_left + (beat * 2 / 8) * span
                mid = staff_top + 2 * SPACE
                svg.line(x - 3.5, mid + 5.5, x + 3.5, mid - 5.5, "slash",
                         width=2.4)
            continue

        eighth = 0
        for note in head.bars[bar]:
            x = x0 + pad_left + (eighth / 8) * span
            if note.midi is None:
                _draw_rest(svg, x, staff_top, note.duration)
            else:
                _draw_note(svg, x, staff_bottom, note.midi, note.duration)
                if note.syllable:
                    svg.text(x, staff_bottom + _LYRIC_DY, note.syllable,
                             "lyric", anchor="middle")
            eighth += note.duration

    # -- Final barline: thin then thick, the end of the tune. -------------
    last_col = (nbars - 1) % bars_per_line
    last_top = HEADER + ((nbars - 1) // bars_per_line) * SYSTEM_HEIGHT + _STAFF_DY
    x_end = MARGIN + (last_col + 1) * bar_w
    svg.line(x_end - 6, last_top, x_end - 6, last_top + STAFF_HEIGHT, "barline")
    svg.rect(x_end - 3.2, last_top, 3.2, STAFF_HEIGHT, "final")

    style = (
        "text{fill:" + _INK + ";font-family:Georgia,'Times New Roman',serif}"
        ".title{font-size:27px;font-style:italic}"
        ".subtitle,.tempo{font-size:13px}"
        ".chord{font-size:15px;font-weight:bold;"
        "font-family:'Helvetica Neue',Helvetica,Arial,sans-serif}"
        ".lyric{font-size:11px;font-style:italic}"
        ".dyn{font-size:14px;font-weight:bold;font-style:italic}"
        ".section{font-size:11px;font-weight:bold;letter-spacing:2px;"
        "font-family:'Helvetica Neue',Helvetica,Arial,sans-serif}"
        ".accidental{font-size:13px}"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" '
        f'height="{height}" viewBox="0 0 {WIDTH} {height}">'
        f"<style>{style}</style>" + "".join(svg.parts) + "</svg>"
    )


def write(path: str, song: Song, head: Head | None = None, *,
          dynamics: Dynamics | None = None,
          sections: Iterable | None = None,
          tempo_bpm: int | None = None,
          feel: str | None = None,
          bars_per_line: int = 4) -> None:
    """Engrave the leadsheet straight to a file."""
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(song, head, dynamics=dynamics, sections=sections,
                       tempo_bpm=tempo_bpm, feel=feel,
                       bars_per_line=bars_per_line))
