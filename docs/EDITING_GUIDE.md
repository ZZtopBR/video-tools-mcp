# Editing guide: from raw talking-head video to a captioned short

This is the method behind the tools in this repo. It was worked out while editing a long run of short vertical videos (Reels, Shorts, TikTok) from talking-head footage, with an AI agent doing the mechanical work and a person approving each step.

The agent can follow it as written: each step says what to run and what to check before going on.

```mermaid
flowchart LR
    A[Raw video] --> B[vt_transcribe<br/>.md + .srt]
    B --> C[Plan the cuts<br/>person approves]
    C --> D[vt_cut_reel]
    D --> E[vt_cut_silence<br/>preview first]
    E --> F[Captions and text<br/>CapCut via VectCutAPI]
    F --> G[Review, speed-up?]
    G --> H[Upload check]
```

## 1. Keep the original

Never rename or overwrite the camera file. Work on copies, and keep every approved version until the next one is approved.

## 2. Transcribe

`vt_transcribe` writes, next to the video:

- `<name>.md`: one line per spoken passage, `[00:01:05 > 00:01:12] text`, with duration, resolution and size on top. This is what the agent reads to plan the cuts.
- `<name>.srt`: the same passages as subtitles, ready for CapCut or for `add_subtitle` in VectCutAPI.

Model choice: `base` is fast; `small` is more accurate; use `medium` for phone recordings or noisy rooms. On long videos, run the transcription in the background: a tool call can time out before Whisper finishes.

## 3. Plan the cuts (the person approves)

For each short the agent proposes: start and end, the hook of the first 3 seconds, the one idea, the close, and why.

Rules that held up:

- **Hook in the first 3 seconds.** A number, a question, a strong claim or a contrast. No greeting.
- **One idea per short.** 15 to 30 s for impact, 30 to 60 s for an explanation with a fact. Over 60 s, split in two.
- **Show, don't declare.** A fact on screen beats an adjective.
- **Whole sentences.** Leave 1 to 2 s of margin and re-encode, so the cut lands exactly.
- **Every fact on screen has a source** the agent checked. No source, no publish.

Nothing is cut before the person approves the plan.

## 4. Cut

`vt_cut_reel` cuts each approved segment into a subfolder named after the source video. Re-encode (the default) for frame-exact cuts; stream copy only when speed matters more than precision.

## 5. Remove the silences, measured on the sound

`vt_cut_silence` removes the gaps between phrases. It measures silence on the audio, not on the transcript: Whisper stretches words over pauses, so its timestamps hide most of them (on one 80 s clip the transcript showed 9.5 s of pauses; the audio had 18.7 s).

What it does:

- keeps 0.18 s in each pause, 0.30 s in pauses of 0.6 s or more, so a sentence keeps its weight;
- starts the video 0.08 s before the first word;
- works in video time and snaps to whole frames, so picture and sound never drift;
- writes `<name>.cuts.json` with the spans kept and removed. Anything you place later (titles, cards) can be timed on the original and converted with `to_cut_time`.

**Send the preview first.** Run it with `preview: true` (fast, 720 px) and let the person listen to the rhythm. Only then render the full-quality version.

## 6. Captions and text in CapCut, through VectCutAPI

[VectCutAPI](https://github.com/sun-guannan/VectCutAPI) builds a CapCut draft from code. The usual sequence:

1. `create_draft(width=1080, height=1920)`: a vertical 9:16 project.
2. `add_video(video_url="<trimmed.mp4>", draft_id=...)`.
3. `add_subtitle(srt_path="<name>.srt", draft_id=..., font_size=8, font_color="#FFFFFF", bold=true, border_width=2, border_color="#000000")`.
4. `add_text(...)` for the title, the handle or a word you want to stress.
5. `save_draft(draft_id=...)`, then open CapCut, review and export at 1080 × 1920.

If silences were removed after transcribing, transcribe the trimmed file again (or shift the SRT with the `.cuts.json` map) so the captions match.

What worked on screen:

- **Something moving from frame 1.** The speaker already talking, the title appearing over them. Never a still card, never a frozen face.
- **Keep the face clear.** Titles above the head, captions in a fixed band below the face.
- **Stress words sparingly.** At most one per sentence, in the brand font and colors, timed to the moment it is said, replacing the caption while it is on screen. No emoji, no bouncing letters.
- **Full-screen graphics only when they explain**, and as late as possible.
- **No music in the edit.** Music under speech hurts. Add a trending track inside the app when publishing, very low.

### CapCut pitfalls we hit

- **Build drafts with CapCut closed**, then open it.
- **Small test first.** Before writing a large project, write a tiny one (one clip, one caption) and confirm it opens.
- **CapCut closes itself on launch.** Try it with the network off. If it stays open, the installation is fine and the problem is the call to its server: block CapCut's outbound traffic in the firewall and it edits offline. Do not reinstall first.
- **Back up the drafts folder** before cleaning anything: on Windows, `%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft`.
- **If the CapCut path fails, render directly** with FFmpeg (and Pillow for text): same assets, no editor in between.

## 7. Speed-up: ask, don't assume

At the end of the edit, ask whether it needs to go faster. If yes, make two samples, 8% and 12% faster, with the pitch preserved, and let the person choose:

```bash
ffmpeg -i final.mp4 -filter_complex "[0:v]setpts=PTS/1.12[v];[0:a]atempo=1.12[a]" \
  -map "[v]" -map "[a]" -c:v libx264 -crf 16 -c:a aac final_x112.mp4
```

Keep the normal-speed base almost lossless (`-crf 12`) so the second compression costs nothing visible. Check the result with `vt_info`, and compare a frame before and after if in doubt.

## 8. Check the file before uploading

Meta's rules for Reels ask for an MP4 with the index at the start; leaving out the edit list avoids upload problems:

```bash
-movflags +faststart+negative_cts_offsets -use_editlist 0
```

Never use `-use_editlist 0` alone: the picture comes out 2 frames late. `vt_cut_silence` already writes files this way.

Also check, for Reels: H.264, 4:2:0, constant frame rate between 23 and 60, AAC audio at 48 kHz or less, up to 25 Mbps, 3 s to 15 min, up to 300 MB.

## 9. Deliver and record

- Final video at 1080 × 1920; a light 720 copy for review on a phone.
- The person approves before publishing. The previous approved version is kept until then.
- Write down what changed and why. The next video starts from the notes, not from memory. [agent-harness-kit](https://github.com/ZZtopBR/agent-harness-kit) is the note-keeping system we use for this.