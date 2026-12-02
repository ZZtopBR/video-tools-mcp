"""Remove the silent gaps of a talking-head video, measured on the SOUND.

Why the sound and not the transcript: Whisper stretches words over the pauses, so its
timestamps hide most of the silence. On one 80-second clip the transcript showed
9.5 s of pauses; the audio had 18.7 s.

How it measures: audio at 16 kHz with a 90 Hz high-pass, loudness every 10 ms. "Speech
level" is the loudness that 85% of the chunks stay under; silence is anything 21 dB
below that for 0.25 s or more.

How it cuts: each pause keeps 0.18 s (0.30 s for pauses of 0.6 s or more, so a sentence
keeps its weight); the start moves to 0.08 s before the first word. Cuts are in VIDEO
time (the audio track can start a little after the picture) and snapped to whole frames,
so picture and sound never drift apart.
"""

import array
import json
import math
import os
import subprocess
import tempfile
import wave

FFMPEG = os.environ.get("FFMPEG_PATH", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE_PATH", "ffprobe")

# Upload-safe MP4: index at the start, no edit list. Never use "-use_editlist 0" without
# "negative_cts_offsets": the picture comes out 2 frames late.
MP4_FLAGS = ["-movflags", "+faststart+negative_cts_offsets", "-use_editlist", "0"]


def _probe(video):
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "stream=codec_type,start_time,r_frame_rate",
         "-of", "json", video],
        capture_output=True, text=True, timeout=60, check=True).stdout
    streams = json.loads(out).get("streams", [])
    start = {}
    fps = 30.0
    for s in streams:
        kind = s.get("codec_type")
        if kind in ("video", "audio") and kind not in start:
            try:
                start[kind] = float(s.get("start_time", 0) or 0)
            except ValueError:
                start[kind] = 0.0
        if kind == "video" and "/" in str(s.get("r_frame_rate", "")):
            n, d = s["r_frame_rate"].split("/")
            if float(d):
                fps = float(n) / float(d)
    return round(start.get("audio", 0.0) - start.get("video", 0.0), 3), fps


def loudness(video):
    """Loudness in dB every 10 ms (index 0 is the first audio sample)."""
    tmp = os.path.join(tempfile.gettempdir(), f"vt_env_{os.getpid()}.wav")
    subprocess.run([FFMPEG, "-y", "-v", "error", "-i", video, "-vn", "-ac", "1", "-ar", "16000",
                    "-af", "highpass=f=90", "-c:a", "pcm_s16le", tmp], check=True, timeout=600)
    try:
        with wave.open(tmp, "rb") as w:
            samples = array.array("h")
            samples.frombytes(w.readframes(w.getnframes()))
    finally:
        os.remove(tmp)
    db = []
    for i in range(0, len(samples) - 160, 160):
        energy = sum(v * v for v in samples[i:i + 160])
        db.append(10 * math.log10(energy / 160 + 1e-9))
    return db


def find_silences(db, threshold, min_len):
    out, start = [], None
    for i, v in enumerate(db + [999.0]):
        if v < threshold and start is None:
            start = i
        if v >= threshold and start is not None:
            if (i - start) * 0.01 >= min_len:
                out.append((start * 0.01, i * 0.01))
            start = None
    return out


def silence_map(video, speech_end=None, below_db=21.0, min_silence=0.25, keep=0.18,
                keep_long=0.30, long_pause=0.60, lead=0.08):
    """Plan the cuts. Returns a dict with the spans to cut and to keep, in video time."""
    offset, fps = _probe(video)
    db = loudness(video)
    if not db:
        raise ValueError("no audio found")
    speech = sorted(db)[int(len(db) * 0.85)]
    threshold = speech - below_db
    duration = len(db) * 0.01
    speech_end = duration if speech_end is None else speech_end

    def snap(t):
        return round(round(t * fps) / fps, 4)

    silences = [(s, e) for s, e in find_silences(db, threshold, min_silence) if e <= speech_end + 0.2]
    cuts = []
    for s, e in silences:
        if s < 0.05:  # silence at the very start: cut up to just before the first word
            a, b = 0.0, snap(e - lead + offset)
        else:
            k = keep_long if (e - s) >= long_pause else keep
            a, b = snap(s + k * 0.55 + offset), snap(e - k * 0.45 + offset)
        if b - a >= 2.0 / fps - 1e-6:
            cuts.append((a, b))
    end = snap(min(speech_end + 0.55 + offset, duration + offset))
    keep_spans, t = [], 0.0
    for a, b in cuts:
        if a > t:
            keep_spans.append((t, a))
        t = b
    keep_spans.append((t, end))
    return {
        "video": video, "fps": round(fps, 3), "audio_offset": offset,
        "speech_db": round(speech, 1), "threshold_db": round(threshold, 1),
        "silences": len(silences), "silence_total": round(sum(e - s for s, e in silences), 2),
        "cuts": cuts, "keep": keep_spans,
        "removed": round(sum(b - a for a, b in cuts), 2),
        "new_duration": round(sum(b - a for a, b in keep_spans), 2),
    }


def to_cut_time(plan, t):
    """Original video time -> time in the trimmed video (to place titles and cards)."""
    gone = 0.0
    for a, b in plan["cuts"]:
        if t >= b:
            gone += b - a
        elif t > a:
            gone += t - a
    return t - gone


def render(plan, output, preview=False):
    """Write the trimmed video. preview=True: 720 px wide and fast, just to hear the rhythm."""
    # One trim per kept span, then concat: picture and sound are cut at the same instants.
    parts, pads = [], []
    for i, (a, b) in enumerate(plan["keep"]):
        parts.append(f"[0:v]trim=start={a:.4f}:end={b:.4f},setpts=PTS-STARTPTS[v{i}];"
                     f"[0:a]atrim=start={a:.4f}:end={b:.4f},asetpts=PTS-STARTPTS[a{i}];")
        pads.append(f"[v{i}][a{i}]")
    scale = ",scale=720:-2" if preview else ""
    graph = ("".join(parts) + "".join(pads) +
             f"concat=n={len(plan['keep'])}:v=1:a=1[vc][a];[vc]fps={plan['fps']}{scale}[v]")
    script = os.path.join(tempfile.gettempdir(), f"vt_filter_{os.getpid()}.txt")
    with open(script, "w", encoding="utf-8") as f:
        f.write(graph)
    quality = ["-preset", "veryfast", "-crf", "27"] if preview else ["-preset", "slow", "-crf", "16"]
    try:
        subprocess.run([FFMPEG, "-y", "-v", "error", "-i", plan["video"], "-filter_complex_script", script,
                        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", *quality, "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", *MP4_FLAGS, output], check=True, timeout=1800)
    finally:
        os.remove(script)
    return output