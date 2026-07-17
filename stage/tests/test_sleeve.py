"""The record sleeve: one self-contained page, every claim parsed back.

The sleeve is well-formed XML by design, so the tests read the release
the way a listener would: the audio element's data URI is decoded and
must be byte-for-byte the WAV the band bounced, the engraved chart must
be embedded verbatim, the liner notes must credit exactly the chairs
that played, and the pressing line must recall the exact take.
"""

import base64
import xml.etree.ElementTree as ET

import pytest

from changes import audio, chart
from changes.arrange import arrange
from changes.comp import comp
from changes.dynamics import shape
from changes.head import sing
from changes.progression import compose
from changes.rhythm import swing
from changes.sleeve import default_filename, render, write

RATE = 8000  # a quick pressing: plenty to prove the bytes, kind to the suite


@pytest.fixture(scope="module")
def song():
    return compose("Bb", bars=8, seed=1959)


@pytest.fixture(scope="module")
def band(song):
    return sing(song), swing(song), comp(song)


@pytest.fixture(scope="module")
def sleeve(song, band):
    head, rhythm, cmp = band
    return render(song, head, rhythm, cmp, sample_rate=RATE,
                  dynamics=shape(song))


@pytest.fixture(scope="module")
def performance(song, band):
    head, _, _ = band
    return arrange(song, head)


@pytest.fixture(scope="module")
def arranged_sleeve(performance):
    p = performance
    return render(p.song, p.head, p.rhythm, p.comp,
                  tempo_bpm=p.tempo_bpm, sample_rate=RATE,
                  dynamics=shape(p.song, p.sections),
                  sections=p.sections, feel=p.feel,
                  intro_style=p.intro_style)


def texts(root: ET.Element, tag: str, cls: str) -> list[str]:
    """The text of every `tag` element whose class is exactly `cls`.

    Matching on the (un-namespaced) HTML tag keeps the sleeve's own
    text apart from the engraved SVG's, whose classes may collide.
    """
    return ["".join(el.itertext())
            for el in root.iter(tag) if el.get("class") == cls]


# --- The document itself ---------------------------------------------------

def test_sleeve_is_well_formed_xml(sleeve):
    root = ET.fromstring(sleeve)
    assert root.tag == "html"
    assert root.find(".//main") is not None


def test_pressing_is_deterministic(song, band):
    head, rhythm, cmp = band
    dyn = shape(song)
    once = render(song, head, rhythm, cmp, sample_rate=RATE, dynamics=dyn)
    again = render(song, head, rhythm, cmp, sample_rate=RATE, dynamics=dyn)
    assert once == again


def test_write_round_trips(tmp_path, song, band):
    head, _, _ = band
    path = tmp_path / "release.html"
    assert write(str(path), song, head, sample_rate=RATE) == str(path)
    assert path.read_text(encoding="utf-8") == render(
        song, head, sample_rate=RATE)


def test_default_filename_matches_house_convention(song):
    name = default_filename(song)
    assert name.endswith(f"-{song.seed}.html")
    assert name == name.lower()
    assert " " not in name


def test_sleeve_is_truly_self_contained(sleeve):
    """No src or href on the page points anywhere but a data URI."""
    root = ET.fromstring(sleeve)
    refs = [v for el in root.iter()
            for k, v in el.attrib.items() if k in ("src", "href")]
    assert refs, "the record itself should be on the page"
    assert all(v.startswith("data:") for v in refs)


# --- The front of the sleeve -----------------------------------------------

def test_title_and_subtitle(sleeve, song):
    root = ET.fromstring(sleeve)
    assert texts(root, "h1", "title") == [song.title]
    (subtitle,) = texts(root, "p", "subtitle")
    assert f"{song.key_name} major" in subtitle
    assert f"seed {song.seed}" in subtitle


def test_chart_is_embedded_verbatim(sleeve, song, band):
    head, _, _ = band
    engraving = chart.render(song, head, dynamics=shape(song),
                             tempo_bpm=144)
    assert engraving in sleeve
    svg = ET.fromstring(sleeve).find(".//{http://www.w3.org/2000/svg}svg")
    assert svg is not None


# --- Side A ------------------------------------------------------------------

def test_record_is_the_exact_wav(sleeve, song, band):
    head, rhythm, cmp = band
    root = ET.fromstring(sleeve)
    player = root.find(".//audio")
    assert player is not None
    src = player.get("src")
    assert src.startswith("data:audio/wav;base64,")
    pressed = base64.b64decode(src.split("base64,", 1)[1])
    bounced = audio.render(song, head, rhythm, cmp,
                           sample_rate=RATE, dynamics=shape(song))
    assert pressed == bounced


def test_arranged_record_hears_the_arrangement(arranged_sleeve, performance):
    p = performance
    root = ET.fromstring(arranged_sleeve)
    src = root.find(".//audio").get("src")
    pressed = base64.b64decode(src.split("base64,", 1)[1])
    bounced = audio.render(p.song, p.head, p.rhythm, p.comp,
                           tempo_bpm=p.tempo_bpm, sample_rate=RATE,
                           dynamics=shape(p.song, p.sections))
    assert pressed == bounced


# --- Liner notes -------------------------------------------------------------

def test_personnel_credits_every_chair(sleeve):
    root = ET.fromstring(sleeve)
    (credits,) = [el for el in root.iter()
                  if el.get("class") == "personnel"]
    lines = ["".join(li.itertext()) for li in credits]
    assert any(line.startswith("voice") for line in lines)
    assert any(line.startswith("piano — comping") for line in lines)
    assert any(line.startswith("bass") for line in lines)
    assert any(line.startswith("drums") for line in lines)


def test_trio_night_credits_only_the_piano(song):
    page = render(song, sample_rate=RATE)  # nobody else showed up
    root = ET.fromstring(page)
    (credits,) = [el for el in root.iter()
                  if el.get("class") == "personnel"]
    lines = ["".join(li.itertext()) for li in credits]
    assert lines == ["piano — four-voice pads"]


def test_dyn_line_prints_the_arc(sleeve, song):
    root = ET.fromstring(sleeve)
    (dyn,) = texts(root, "p", "dyn")
    assert dyn == f"dyn: {shape(song).arc()}"


def test_flat_take_has_no_dyn_line(song, band):
    head, _, _ = band
    root = ET.fromstring(render(song, head, sample_rate=RATE))
    assert texts(root, "p", "dyn") == []


def test_pressing_line_recalls_the_take(sleeve, song):
    root = ET.fromstring(sleeve)
    (pressing,) = texts(root, "p", "pressing")
    assert f"python3 -m changes {song.key_name} {len(song.chords)} {song.seed}" in pressing
    assert "--arrange" not in pressing


def test_arranged_pressing_recalls_the_original_form(arranged_sleeve, song):
    """The head section runs the form minus its last bar, so the sleeve
    must recall the form the arranger was handed — not the longer road."""
    root = ET.fromstring(arranged_sleeve)
    (pressing,) = texts(root, "p", "pressing")
    assert f"python3 -m changes {song.key_name} {len(song.chords)} {song.seed} --arrange" in pressing


def test_roadmap_prints_the_bandstand_line(arranged_sleeve, performance):
    root = ET.fromstring(arranged_sleeve)
    (roadmap,) = texts(root, "p", "roadmap")
    assert roadmap == performance.describe()


def test_bare_form_roadmap_names_the_tempo(sleeve):
    root = ET.fromstring(sleeve)
    (roadmap,) = texts(root, "p", "roadmap")
    assert "144 bpm" in roadmap
