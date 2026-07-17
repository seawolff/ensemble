"""The engraved leadsheet: SVG invariants read back with ElementTree.

The chart is parsed as XML and every claim is checked against the head's
own data: one notehead per sounded note, one lyric per syllable, chord
symbols in chart order, ledger lines exactly where the staff runs out,
dynamic marks only where the arc changes, and one final barline.
"""

import xml.etree.ElementTree as ET

import pytest

from changes.arrange import arrange
from changes.chart import (
    default_filename,
    pretty_symbol,
    render,
    write,
)
from changes.dynamics import shape
from changes.head import Head, Note, sing
from changes.progression import compose


@pytest.fixture(scope="module")
def song():
    return compose("Bb", bars=16, seed=1959)


@pytest.fixture(scope="module")
def head(song):
    return sing(song)


def by_class(svg_text: str, cls: str) -> list[ET.Element]:
    """Every element whose class attribute is exactly `cls`, in doc order."""
    root = ET.fromstring(svg_text)
    return [el for el in root.iter() if el.get("class") == cls]


# --- The document itself ---------------------------------------------------

def test_render_is_valid_xml_with_viewbox(song, head):
    root = ET.fromstring(render(song, head))
    assert root.tag.endswith("svg")
    assert root.get("viewBox") == f"0 0 {root.get('width')} {root.get('height')}"


def test_render_is_deterministic(song, head):
    dyn = shape(song)
    once = render(song, head, dynamics=dyn, tempo_bpm=144)
    again = render(song, head, dynamics=dyn, tempo_bpm=144)
    assert once == again


def test_write_round_trips(tmp_path, song, head):
    path = tmp_path / "chart.svg"
    write(str(path), song, head)
    assert path.read_text(encoding="utf-8") == render(song, head)


def test_default_filename_matches_house_convention(song):
    name = default_filename(song)
    assert name.endswith(f"-{song.seed}.svg")
    assert name == name.lower()
    assert " " not in name


# --- Header ----------------------------------------------------------------

def test_title_and_subtitle_are_set(song, head):
    svg = render(song, head)
    (title,) = by_class(svg, "title")
    assert title.text == song.title
    (sub,) = by_class(svg, "subtitle")
    assert f"{song.key_name} major" in sub.text
    assert f"seed {song.seed}" in sub.text


def test_tempo_text_only_when_given(song, head):
    assert by_class(render(song, head), "tempo") == []
    (tempo,) = by_class(render(song, head, tempo_bpm=144, feel="medium-up"),
                        "tempo")
    assert tempo.text == "medium-up · ♩ = 144"


# --- Chords ----------------------------------------------------------------

def test_one_chord_symbol_per_bar_in_order(song, head):
    symbols = [el.text for el in by_class(render(song, head), "chord")]
    assert symbols == [pretty_symbol(c) for c in song.chords]


def test_pretty_symbol_uses_real_flat_signs():
    bb7 = compose("Bb", bars=4, seed=7).chords[0]
    assert "♭" in pretty_symbol(bb7)
    assert "b" not in pretty_symbol(bb7).replace("♭", "")


# --- The head as notation ----------------------------------------------------

def test_one_notehead_per_sounded_note(song, head):
    notes = by_class(render(song, head), "note")
    sounded = head.sounded()
    assert len(notes) == len(sounded)
    assert [int(el.get("data-midi")) for el in notes] == \
        [n.midi for n in sounded]


def test_one_lyric_per_syllable_in_order(song, head):
    lyrics = [el.text for el in by_class(render(song, head), "lyric")]
    assert lyrics == [n.syllable for n in head.sounded()]


def test_one_rest_glyph_per_rest(song, head):
    rests = by_class(render(song, head), "rest")
    expected = sum(1 for bar in head.bars for n in bar if n.is_rest)
    assert len(rests) == expected


def test_slash_chart_has_no_melody_and_four_slashes_per_bar(song):
    svg = render(song)  # no head: the comper's chart
    assert by_class(svg, "note") == []
    assert by_class(svg, "lyric") == []
    assert len(by_class(svg, "slash")) == 4 * len(song.chords)


# --- Engraving details, checked on a hand-built head -------------------------

def _head_of(*bars):
    return Head(bars=tuple(tuple(bar) for bar in bars))


@pytest.fixture(scope="module")
def tiny_song():
    return compose("C", bars=4, seed=11)


def test_ledger_lines_below_and_above_staff(tiny_song):
    # C4 (60) sits one ledger below the staff; C6 (84) two ledgers above.
    head = _head_of(
        [Note(60, 8, "dow")], [Note(84, 8, "dow")],
        [Note(71, 8, "dow")],  # B4, middle line: no ledgers
        [Note(72, 8, "dow")],
    )
    ledgers = by_class(render(tiny_song, head), "ledger")
    assert len(ledgers) == 1 + 2 + 0 + 0  # C5 (72) needs none either


def test_flat_notes_get_accidentals_and_naturals_do_not(tiny_song):
    head = _head_of(
        [Note(70, 8, "dow")],  # Bb4: flat
        [Note(63, 8, "dow")],  # Eb4: flat
        [Note(67, 8, "dow")],  # G4: natural
        [Note(60, 8, "dow")],  # C4: natural
    )
    assert len(by_class(render(tiny_song, head), "accidental")) == 2


def test_note_figures_stem_and_fill(tiny_song):
    head = _head_of(
        [Note(67, 8, "dow")],                    # whole: open, no stem
        [Note(67, 4, "dow"), Note(67, 4, "bow")],  # halves: open, stems
        [Note(67, 2, "doo")] * 4,                # quarters: filled, stems
        [Note(67, 3, "dah"), Note(67, 3, "day"), Note(67, 2, "dee")],
    )
    svg = render(tiny_song, head)
    notes = by_class(svg, "note")
    fills = [el.get("fill") for el in notes]
    assert fills[0] == "none"                    # the whole note is open
    assert fills[1] == fills[2] == "none"        # so are the halves
    assert all(f != "none" for f in fills[3:])   # quarters and dotted are filled
    assert len(by_class(svg, "stem")) == len(notes) - 1  # all but the whole
    assert len(by_class(svg, "dot")) == 2        # the two dotted quarters


def test_eighths_get_flags(tiny_song):
    head = _head_of(
        [Note(67, 1, "ba")] + [Note(67, 1, "da"), Note(67, 1, "ba")] * 3
        + [Note(67, 1, "dn")],
        [Note(67, 8, "dow")], [Note(67, 8, "dow")], [Note(67, 8, "dow")],
    )
    assert len(by_class(render(tiny_song, head), "flag")) == 8


# --- Dynamics ----------------------------------------------------------------

def test_dynamic_marks_written_only_where_they_change(song, head):
    dyn = shape(song)
    marks = dyn.marks()
    expected = [m for i, m in enumerate(marks)
                if i == 0 or m != marks[i - 1]]
    printed = [el.text for el in by_class(render(song, head, dynamics=dyn),
                                          "dyn")]
    assert printed == expected
    assert len(printed) < len(marks)  # the convention actually saves ink


def test_no_dynamics_no_marks(song, head):
    assert by_class(render(song, head), "dyn") == []


# --- Arrangements -------------------------------------------------------------

def test_arranged_chart_labels_every_section(song, head):
    perf = arrange(song, head)
    svg = render(perf.song, perf.head, sections=perf.sections,
                 tempo_bpm=perf.tempo_bpm, feel=perf.feel)
    labels = [el.text for el in by_class(svg, "section")]
    assert labels == [s.name.upper() for s in perf.sections]
    # Sections after the first open on a double barline.
    assert len(by_class(svg, "double")) == len(perf.sections) - 1


def test_arranged_intro_rests_are_engraved(song, head):
    perf = arrange(song, head)
    svg = render(perf.song, perf.head, sections=perf.sections)
    rests = by_class(svg, "rest")
    intro = next(s for s in perf.sections if s.name == "intro")
    assert len(rests) >= intro.length  # a whole rest for every tacet bar


def test_final_barline_is_single_and_at_the_end(song, head):
    for svg in (render(song, head), render(song)):
        (final,) = by_class(svg, "final")
        assert final.tag.endswith("rect")


# --- CLI ----------------------------------------------------------------------

def test_cli_writes_svg(tmp_path, capsys):
    from changes.__main__ import main

    out = tmp_path / "take.svg"
    assert main(["Bb", "16", "1959", f"--svg={out}"]) == 0
    capsys.readouterr()
    root = ET.fromstring(out.read_text(encoding="utf-8"))
    assert root.tag.endswith("svg")


def test_cli_arranged_svg_carries_sections(tmp_path, capsys):
    from changes.__main__ import main

    out = tmp_path / "gig.svg"
    assert main(["Bb", "16", "1959", "--arrange", f"--svg={out}"]) == 0
    capsys.readouterr()
    svg = out.read_text(encoding="utf-8")
    labels = [el.text for el in by_class(svg, "section")]
    assert labels == ["INTRO", "HEAD", "TAG"]
    assert by_class(svg, "dyn")  # dynamics print by default


def test_cli_chart_flag_engraves_slashes(tmp_path, capsys):
    from changes.__main__ import main

    out = tmp_path / "comp.svg"
    assert main(["Bb", "16", "1959", "--chart", f"--svg={out}"]) == 0
    capsys.readouterr()
    svg = out.read_text(encoding="utf-8")
    assert by_class(svg, "slash")
    assert by_class(svg, "note") == []
