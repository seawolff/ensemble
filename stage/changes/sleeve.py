"""The record sleeve: the release, as one self-contained page.

`render(song, ...)` presses everything the band played into a single
HTML file a listener opens with zero tooling: the engraved chart on
the front, the record itself inside (the WAV, base64-pressed into a
`data:` URI on an `<audio>` element), and liner notes on the back —
personnel, the dynamic arc, and the pressing line that recalls the
exact take (`python3 -m changes Bb 16 1959`). Nothing is fetched; the
page *is* the record.

The document is deliberately well-formed XML, like the chart, so the
tests can parse every claim straight back out of it. Same seam as the
other renderers (`render`/`write`/`default_filename`). Reads `Song`,
`Head`, `Rhythm`, `Comp`, `Dynamics`, and duck-typed sections;
touches nobody.
"""

from __future__ import annotations

import base64
from typing import Iterable
from xml.sax.saxutils import escape

from changes import audio, chart
from changes.comp import Comp
from changes.dynamics import Dynamics
from changes.head import Head
from changes.midi import DEFAULT_TEMPO
from changes.progression import Song
from changes.rhythm import Rhythm

_IMPRINT = "CHANGES RECORDS"

_STYLE = """
body{margin:0;padding:48px 16px;background:#14120e;
  font-family:Georgia,'Times New Roman',serif;color:#e8e2d2}
main.sleeve{max-width:1080px;margin:0 auto}
header{text-align:center;margin-bottom:28px}
.imprint{font-size:11px;letter-spacing:6px;color:#9a917c;
  font-family:'Helvetica Neue',Helvetica,Arial,sans-serif;margin:0 0 14px}
h1.title{font-size:44px;font-style:italic;font-weight:normal;margin:0}
.subtitle{font-size:15px;color:#c9c1ab;margin:10px 0 0}
.roadmap{font-size:14px;color:#9a917c;font-style:italic;margin:6px 0 0}
section.record{text-align:center;margin:26px 0}
audio{width:100%;max-width:640px}
figure.chart{margin:26px 0;background:#fdfbf4;border-radius:3px;
  box-shadow:0 10px 40px rgba(0,0,0,0.55);overflow:hidden}
figure.chart svg{display:block;width:100%;height:auto}
section.liner{max-width:640px;margin:34px auto 0;font-size:14px;
  line-height:1.7;color:#c9c1ab}
section.liner h2{font-size:12px;letter-spacing:4px;font-weight:normal;
  color:#9a917c;font-family:'Helvetica Neue',Helvetica,Arial,sans-serif}
ul.personnel{list-style:none;padding:0;margin:0 0 16px}
p.dyn{font-style:italic;letter-spacing:1px}
p.pressing code{font-family:Menlo,Consolas,monospace;font-size:13px;
  color:#e8e2d2;background:#26221a;padding:2px 7px;border-radius:3px}
""".strip()


def default_filename(song: Song) -> str:
    """A recallable filename: slugged title plus the seed."""
    slug = "-".join(song.title.lower().split())
    return f"{slug}-{song.seed}.html"


def _roadmap(sections, tempo_bpm: int, feel: str | None,
             intro_style: str | None) -> str:
    """The bandstand line, exactly as the arranger calls it."""
    if sections is None:
        return f"{tempo_bpm} bpm — the form, top to bottom"
    bits = []
    for s in sections:
        label = f"{s.name} {s.length}"
        if s.name == "intro" and intro_style:
            label += f" ({intro_style})"
        bits.append(label)
    front = f"{feel}, {tempo_bpm} bpm" if feel else f"{tempo_bpm} bpm"
    return front + " — " + " · ".join(bits)


def _personnel(head: Head | None, rhythm: Rhythm | None,
               comp: Comp | None) -> list[str]:
    """Who played on the record — only the chairs that were filled."""
    chairs = []
    if head is not None:
        chairs.append("voice — the head, scat")
    if comp is not None:
        chairs.append("piano — comping (Charlestons, jabs, pushes)")
    else:
        chairs.append("piano — four-voice pads")
    if rhythm is not None:
        chairs.append("bass — walking")
        chairs.append("drums — time (ride, hats, feathered kick)")
    return chairs


def _pressing(song: Song, sections) -> str:
    """The CLI command that recalls this exact take.

    With sections, the head section runs the form minus its final bar
    (the tag takes the cadence home), so the original form length is
    the head section's length plus one — and the take needs --arrange.
    """
    form = len(song.chords)
    arranged = False
    if sections is not None:
        head_sec = next((s for s in sections if s.name == "head"), None)
        if head_sec is not None:
            form = head_sec.length + 1
            arranged = True
    cmd = f"python3 -m changes {song.key_name} {form} {song.seed}"
    if arranged:
        cmd += " --arrange"
    return cmd


def render(song: Song, head: Head | None = None,
           rhythm: Rhythm | None = None,
           comp: Comp | None = None, *,
           tempo_bpm: int = DEFAULT_TEMPO,
           sample_rate: int = audio.SAMPLE_RATE,
           dynamics: Dynamics | None = None,
           sections: Iterable | None = None,
           feel: str | None = None,
           intro_style: str | None = None) -> str:
    """Press the release: chart, record, and liner notes in one page.

    The WAV is `audio.render(...)` base64-pressed into a data URI; the
    chart is `chart.render(...)` inlined; both hear the same dynamics,
    tempo, and sections, so the sleeve can never disagree with itself.
    Same inputs, same bytes — the pressing is deterministic.
    """
    sections = tuple(sections) if sections is not None else None

    wav = audio.render(song, head, rhythm, comp, tempo_bpm, sample_rate,
                       dynamics)
    side_a = base64.b64encode(wav).decode("ascii")
    engraving = chart.render(song, head, dynamics=dynamics,
                             sections=sections, tempo_bpm=tempo_bpm,
                             feel=feel)

    title = escape(song.title)
    subtitle = escape(
        f"{song.key_name} major · {len(song.chords)} bars · seed {song.seed}")
    roadmap = escape(_roadmap(sections, tempo_bpm, feel, intro_style))
    chairs = "".join(f"<li>{escape(c)}</li>"
                     for c in _personnel(head, rhythm, comp))
    pressing = escape(_pressing(song, sections))

    liner = [f'<h2>LINER NOTES</h2><ul class="personnel">{chairs}</ul>']
    if dynamics is not None:
        liner.append(f'<p class="dyn">dyn: {escape(dynamics.arc())}</p>')
    liner.append(
        '<p class="pressing">Every note on this record — the changes, the '
        f"head, the walk, the comp, the arc — was derived from seed "
        f"{song.seed}. Press it again: <code>{pressing}</code></p>")

    return (
        "<html>"
        f'<head><meta charset="utf-8"/><title>{title}</title>'
        f"<style>{_STYLE}</style></head>"
        "<body>"
        '<main class="sleeve">'
        "<header>"
        f'<p class="imprint">{_IMPRINT}</p>'
        f'<h1 class="title">{title}</h1>'
        f'<p class="subtitle">{subtitle}</p>'
        f'<p class="roadmap">{roadmap}</p>'
        "</header>"
        '<section class="record">'
        f'<audio class="side-a" controls="controls" '
        f'src="data:audio/wav;base64,{side_a}"></audio>'
        "</section>"
        f'<figure class="chart">{engraving}</figure>'
        f'<section class="liner">{"".join(liner)}</section>'
        "</main>"
        "</body>"
        "</html>"
    )


def write(path: str, song: Song, head: Head | None = None,
          rhythm: Rhythm | None = None,
          comp: Comp | None = None, *,
          tempo_bpm: int = DEFAULT_TEMPO,
          sample_rate: int = audio.SAMPLE_RATE,
          dynamics: Dynamics | None = None,
          sections: Iterable | None = None,
          feel: str | None = None,
          intro_style: str | None = None) -> str:
    """Press the release straight to a file and return the path."""
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(song, head, rhythm, comp, tempo_bpm=tempo_bpm,
                       sample_rate=sample_rate, dynamics=dynamics,
                       sections=sections, feel=feel,
                       intro_style=intro_style))
    return path
