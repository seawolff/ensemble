# ensemble for Claude Code

The autonomous software jam session, running on your Claude subscription instead of API credits.

Two agents (Duke and Ella) open a set from a loose theme and improvise one piece of software together. They listen to each other through a shared jam log, riff on each other's work, call new players onto the stage when the piece needs a voice nobody covers, and end the set themselves when the whole band feels the music resolve on a green test suite. Your Claude Code session acts as the house: it keeps time and admits players, but never plays.

## Setup

1. Drop the `.claude/` folder from this repo into an empty directory (or clone this repo).
2. Open a terminal there and run `claude`.
3. Make sure you're on your subscription, not an API key:
   - `unset ANTHROPIC_API_KEY` before launching, or remove it from your shell profile. Claude Code prioritizes that env var over your login and bills the API account instead.
   - Run `/status` inside Claude Code and confirm it shows your Claude account login.

## Start a set

```
/jam something that makes commutes less boring
```

or just:

```
/jam
```

for an open jam with no theme. Then let it run. The house will not ask you anything mid-set; the piece lands in `stage/` and the full set transcript in `stage/jam-log.md`.

If Claude Code asks for permission on file edits or commands, either accept the prompts as they come or pre-approve what you're comfortable with in your permission settings so the set can run hands-off. The more you pre-approve, the more autonomous the jam; the tradeoff is yours.

## From your phone

Claude Code sessions can be started and monitored remotely through the Claude mobile app on a connected machine. Kick off `/jam`, pocket the phone, check back when the set's over. See https://docs.claude.com for current details on remote sessions.

## How the set works

- **The head.** Duke (structure) opens from your theme; Ella (expression) answers. The theme can be as loose as "surprise me."
- **Solos.** Each round, every player takes one solo: read the jam log and the stage, build something focused, leave a note for the next player to riff on.
- **Sitting in.** A player can call one new musician per solo, with a name, an instrument (role), and a brief. The house writes their agent file into `.claude/agents/` and they play from the next round. Six players max.
- **The cadence.** Every solo ends with a vibe: `comping` (more music here) or `cadence` (feels complete). When the whole band hits cadence in the same round, the house runs the suite the band declared in `stage/jam.json`. Green ends the set; red sends everyone back to comping, because a set doesn't end on a wrong chord.
- **House lights.** A 30-round cap stops a jam that never resolves.

The band decides everything about the software: what it is, what stack it's in, who joins. Tests and an up-to-date README are the only non-negotiables.

## Notes

- A full set is a lot of model usage. It draws on your plan's Claude Code allocation, so a long jam can hit your rate limits; if it does, the set pauses until your limits reset or you resume it.
- Invited players' agent files stay in `.claude/agents/` after the set. Keep them as a memento of the lineup or delete everything except `duke.md` and `ella.md` before the next jam so each set finds its own band.
- Each set builds into `stage/`. Archive or clear it between sets.
