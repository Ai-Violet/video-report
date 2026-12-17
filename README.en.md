# Video-Report

<p align="center">
  <a href="./README.md">中文</a> ·
  <a href="./LICENSE">MIT</a>
</p>

Turn a video into a one-page illustrated note you can finish in minutes — understand it now, find it later.

This is a skill for AI assistants. Once installed, send the assistant a video link: it watches the whole video for you, writes a well-laid-out speed-read report, files it into your note library, and stamps the collection date on the video shelf. When the details fade, one keyword search brings you back to the exact thing that video explained.

It fits tutorials, explainers and educational videos — anything with substance. Music-only or pure-entertainment videos with no narration and no on-screen information are beyond its help.

**Not tied to one assistant.** It is a standard `SKILL.md` plus plain Python scripts, so Claude Code, Codex, Cursor, Gemini CLI, DeepSeek Harness and any other skill-capable assistant run the same flow. Nothing requires a vendor service, and when there are no subtitles it stops and asks you for a transcript instead of quietly downloading gigabytes (the one exception: with a local engine or a cloud key already set up, it downloads only the smallest audio track — typically around 15 MB for 30 minutes — to transcribe). **No Obsidian required either**: drop `--vault` and the one-page report and note land in whatever folder you name.

---

## Install

**Option 1 · Run a command**

```bash
npx skills add Ai-Violet/video-report --skill video-report
```

**Option 2 · Hand it to your AI assistant**

Send this line to any assistant that supports skills:

```text
Install this skill for me: https://github.com/Ai-Violet/video-report
```

Then type `/video-report`, paste the video link and press enter:

<p align="center">
  <img src="./assets/readme/usage.gif" width="100%" alt="Typing /video-report in an assistant input box, then a pasted video link producing progress and an archived result">
</p>

---

## What you get

One video in, three things out, each with a job:

| Artifact | Its job |
| --- | --- |
| A one-page report | Understand it now: the conclusion up front, details below |
| A note | Filed by category, with keywords and a one-line blurb |
| A row on the video shelf | Find it later: filter by category, search by keyword, dated on collection |

**The first screen carries one conclusion.** No need to read from the top — one glance tells you what the video actually said and what you should do.

<p align="center">
  <img src="./assets/readme/detail-thesis.png" width="800" alt="Report opening: a one-line conclusion in white on black, the key judgement highlighted in yellow, three situation-to-action rows beneath">
</p>

**Want to verify? Click a timecode to jump back.** The report follows the video's own order, chapter by chapter, each stamped with its minute and second in the original. One click and the video jumps to that exact second — every line can be checked at the source, not taken on hearsay. Quote cards and the author's own slides work the same way — the whole card is one link, and it lifts slightly when you hover.

<p align="center">
  <img src="./assets/readme/detail-chapters.png" width="800" alt="Four chapter rows: a timecode block on the left, the chapter name and a one-line summary on the right">
</p>

**Every video you've processed lives on one video shelf.** Filter by category, search by keyword; each book carries its collection date in the corner. When the details fade, two pages get you back to the exact thing that video explained.

<p align="center">
  <img src="./assets/readme/detail-shelf.png" width="300" alt="A shelf card: title, runtime, the collection date in the corner, a one-line conclusion and a few keywords">
</p>

---

## How it works

```text
You paste a video link
        ↓
It watches the whole video, noting every line and when it was said
        ↓
Distils one conclusion first, then organises chapters in the video's own order
        ↓
Generates a one-page report + a note
        ↓
Files them by category; the shelf gains a book, stamped with the collection date
        ↓
The dashboard's counts, category table, tags and video list grow along with it
```

Two design commitments:

- **Conclusion first, without losing the argument.** The report doesn't compress a video into three sentences. It gives you the answer first, then keeps "how the video reasoned its way there". Readers in a hurry stop at the first screen; curious readers keep scrolling.
- **Every line has a source.** Quotes must be words the video actually said, and timecodes must match. Better one line fewer than one line invented.
- **A transcript you keep.** The transcript of each processed video stays in the library; redoing the same video (new title, new layout) reuses it instead of waiting for transcription again.

---

## Longer video, thicker report

A 9-minute video shouldn't get the same thin note as a 1-minute clip. The report's length follows the video:

| Video length | Roughly how long the report is |
| --- | --- |
| Under 4 minutes | A few minutes to read: the conclusion and the easiest traps |
| 4–8 minutes | Adds verbatim quotes and sections you can expand for depth |
| 8–30 minutes | A full chapter map, the argument, and comparison tables |
| Over 30 minutes | Split into volumes, each readable on its own |

What a long video adds is "how it moved from the problem to the conclusion" — not longer sentences to pad the count.

---

## Videos without subtitles work too

Not every video has subtitles. It switches approach by situation:

- **Subtitles exist**: fetched straight from the platform in seconds; if unavailable, transcribed instead.
- **Speech only, no subtitles**: transcribe first, then organise. It downloads only the smallest audio track (around 15 MB for 30 minutes, never the full video) and transcribes it if a local engine or a cloud transcription key is already set up. Without either, it stops and asks you for a transcript — it never installs anything or downloads models. The transcription is never quoted as "the author's words" — a word the machine misheard doesn't count as something the author said.
- **Pictures only** (screen recordings, code demos, silent cuts): read the text on screen. Whatever the screen says becomes the body text. It does not flip through every frame — it grabs one only when the screen changes to a new page, drops near-duplicates, then lines each up with what was being said. When there are many frames, they are tiled into a nine-grid overview sheet first, and single frames are opened only where detail is needed.

Slides, architecture diagrams and code screenshots the author put on screen are not skipped either. Each figure is first "copied down" — which blocks it contains, what words are written on it — then explained in one line: "what this figure shows". A figure copied without an explanation never enters the report.

<p align="center">
  <img src="./assets/readme/detail-figures.png" width="860" alt="Two figure-reading cards: a timecode and type label on the left; on the right, what is on screen first, then a bold line explaining what it means">
</p>

When a frame is itself a structure — a box-and-arrow diagram, a slide of bullet points, a set of numbers, a comparison table — it redraws that frame into the report in the same colours and heavy outlines as the rest of the page: boxes with arrows, highlighted bullets, number bars, a comparison table. No screenshots are embedded; it opens offline and stays sharp on a phone.

When the picture and the speech disagree, the picture wins — but the report notes "the speech says X, the screen shows Y", never quietly rewriting the author. Anything unreadable is written as "unreadable", never guessed.

---

## Reading on a phone: the "long image" button

An HTML file is awkward to open on a phone, so every report has a button in the bottom-right corner. One tap turns the whole page into a single image saved to the device — readable from top to bottom on a phone, and easy to forward.

<p align="center">
  <img src="./assets/readme/snap-export.gif" width="780" alt="Tapping the long-image button in the corner: it turns into a progress state, then yields one complete long image">
</p>

- No plugin, no network, no dependency behind the button
- Rendered at 2× the screen resolution so text stays sharp; a 4,000-pixel-tall report comes out around 2880×7948
- Collapsed "deep dive" sections are opened first, then closed again — the page itself is untouched
- If a browser refuses to draw the canvas (older Safari), it falls back to printing: save as PDF on desktop, save to Files on a phone, with the same content
- The button and side navigation are stripped out, so the image holds only the content

No third-party library is involved; the feature adds roughly 6 KB to a report, which stays a single file that opens offline.

---

## How to use it

Once installed, just talk to your assistant:

| You say | It does |
| --- | --- |
| `archive + video link` | The full run: report, note and shelf updated together |
| `report only + video link` | Just the one-page report; your library stays untouched |
| `I once watched a video about XX` | Finds which video it was, and at which minute it covered that |
| `send it to my phone` / `export as image` | Turns the report into a long image or PDF, readable on a phone |
| `rebuild the shelf` | Reorganises the whole shelf |

The lookup request needs no page opened first: it searches titles, tags, keywords, section names, the one-line summary, descriptions and channel names, then answers "how many hits, where they matched, which report to open" — and says so plainly when there is nothing.

---

## What it insists on

- **No inventing.** Quotes come word-for-word from the video, timecodes match; anything uncertain is left out.
- **No guessing.** Unreadable frames are marked "unreadable"; proper nouns the machine may have misheard are flagged for a human to check.
- **No impersonating.** Anything the organiser adds is labelled "editor's addition, not from the video".
- **No screenshots.** On-screen information becomes text; structural frames are redrawn as vector diagrams in the same house style, never embedded bitmaps, so the report opens offline.
- **Near-verbatim is good enough.** Machine transcripts often miss a character or two; quotes may differ by a hair, hand-fixed ones are marked as such, and anything further off is still flagged.
- **The original title, kept.** The report carries the video's own title rather than a rewrite — that's how you find it by searching. An overlong description is condensed into one quiet line that never upstages the conclusion.
- **No padding.** Blocks the video never covered are left out; nothing is invented to fill a quota, and before delivery every claim is checked for a foothold in the original.

<details>
<summary><strong>What's in the repository</strong></summary>

- `SKILL.md`: the full workflow and rules the AI assistant follows
- `references/`: the details — how thick a report should be, how to read each kind of frame, how the note library is organised
- `scripts/`: a few small tools — one command from a link to subtitles and an outline (no full-video download, nothing installed), checking what this machine is missing, tidying transcripts, grabbing keyframes when the screen changes, checking what a report missed, drawing frame redraws, refreshing the shelf; one command runs the whole chain. Only keyframe grabbing needs PyAV (falls back to ffmpeg if absent); everything else is Python standard library, nothing to install
- `assets/`: the single layout template and examples, so every report looks the same

</details>

---

## License

[MIT](./LICENSE)