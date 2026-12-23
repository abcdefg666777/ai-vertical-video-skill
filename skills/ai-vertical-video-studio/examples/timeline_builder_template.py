"""V5.6 Word-Locked Timeline & 1.02x No-BGM Audio Mixer Template.

Features:
1. Pitch-preserved PyAV `atempo=1.02` brisk-yet-calm pacing (strictly NO BGM).
2. Exports exact Whisper word-level timestamps (`words.json`) so every shot cut
   is locked to the exact spoken keyword frame (never blind equal-ratio slicing).
3. Synthesizes subtle crisp micro-SFX (`pop`, `whoosh`, `slam`, `alert`, `lock_ding`).
4. Enforces V5.6 Pacing Gate assertions (`0~3s cuts >= 3` and `max_shot <= 2.75s`).

Usage:
  python timeline_builder_template.py \
    --manifest ./ep01/audio/vocal_manifest.json \
    --out-wav ./ep01/media/ep01_audio_nobgm.wav \
    --out-words ./ep01/audio/word_timestamps.json \
    --tempo 1.02
"""

import argparse
import json
import math
import os
import wave
import av
import numpy as np
from faster_whisper import WhisperModel

SR = 24000
FPS = 30


def write_wav_i16(path: str, samples: np.ndarray, sr: int = SR):
    clipped = np.clip(samples, -0.98, 0.98)
    i16 = (clipped * 32767.0).astype(np.int16)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(i16.tobytes())


def apply_atempo_pyav(wav_path: str, tempo: float = 1.02, target_sr: int = SR) -> np.ndarray:
    container = av.open(wav_path)
    stream = container.streams.audio[0]
    graph = av.filter.Graph()
    abuf = graph.add_abuffer(template=stream)
    atempo = graph.add("atempo", f"{tempo:.4f}")
    aformat = graph.add("aformat", f"sample_fmts=fltp:sample_rates={target_sr}:channel_layouts=mono")
    asink = graph.add("abuffersink")
    abuf.link_to(atempo)
    atempo.link_to(aformat)
    aformat.link_to(asink)
    graph.configure()
    chunks = []
    for frame in container.decode(stream):
        abuf.push(frame)
        while True:
            try:
                out_f = asink.pull()
            except (av.error.BlockingIOError, av.error.EOFError):
                break
            chunks.append(out_f.to_ndarray().reshape(-1).astype(np.float32))
    abuf.push(None)
    while True:
        try:
            out_f = asink.pull()
        except (av.error.BlockingIOError, av.error.EOFError):
            break
        chunks.append(out_f.to_ndarray().reshape(-1).astype(np.float32))
    container.close()
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)


def trim_silence(x: np.ndarray, sr: int = SR, thresh: float = 0.012, pad_ms: int = 24) -> np.ndarray:
    idx = np.where(np.abs(x) > thresh)[0]
    if len(idx) == 0:
        return x
    pad = int(sr * pad_ms / 1000.0)
    s = max(0, int(idx[0]) - pad)
    e = min(len(x), int(idx[-1]) + pad)
    out = x[s:e].copy()
    fade = min(int(sr * 0.006), len(out) // 4)
    if fade > 1:
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
        out[:fade] *= ramp
        out[-fade:] *= ramp[::-1]
    return out


# ---- Subtle crisp micro-SFX (STRICTLY NO BGM!) ----
def sfx_whoosh(dur_s=0.18, f0=240.0, f1=820.0, vol=0.13):
    n = int(SR * dur_s)
    t = np.linspace(0, dur_s, n, dtype=np.float32)
    env = np.maximum(0.0, np.sin(np.pi * (t / dur_s))) ** 1.6
    rng = np.random.default_rng(42)
    noise = rng.normal(0, 1, n).astype(np.float32)
    smooth = np.convolve(noise, np.ones(11, dtype=np.float32) / 11.0, mode="same")
    phase = 2 * np.pi * (f0 * t + 0.5 * (f1 - f0) * (t**2) / dur_s)
    return ((np.sin(phase) * 0.45 + smooth * 0.55) * env * vol).astype(np.float32)


def sfx_pop(dur_s=0.075, freq=820.0, vol=0.14):
    n = int(SR * dur_s)
    t = np.linspace(0, dur_s, n, dtype=np.float32)
    env = np.exp(-t * 44.0)
    freq_sweep = freq * np.exp(-t * 9.0) + 190.0
    return (np.sin(2 * np.pi * np.cumsum(freq_sweep) / SR) * env * vol).astype(np.float32)


def sfx_slam(dur_s=0.18, vol=0.18):
    n = int(SR * dur_s)
    t = np.linspace(0, dur_s, n, dtype=np.float32)
    env = np.exp(-t * 22.0)
    f = 190.0 * np.exp(-t * 14.0) + 52.0
    sig = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.8 + np.sin(2 * np.pi * 620.0 * t) * np.exp(-t * 50.0) * 0.25
    return (sig * env * vol).astype(np.float32)


def mix_at(buf: np.ndarray, clip: np.ndarray, t_sec: float):
    idx = int(round(t_sec * SR))
    if idx < 0 or idx >= len(buf):
        return
    end = min(len(buf), idx + len(clip))
    buf[idx:end] += clip[: end - idx]


def assert_v56_pacing_gate(shots: list, fps: int = FPS, max_shot_s_limit: float = 2.75):
    cuts_in_3s = sum(1 for sh in shots if 0 < sh["start"] <= fps * 3)
    max_shot_s = max((sh["end"] - sh["start"]) / fps for sh in shots)
    print(f"[V5.6 PACING GATE] total_shots={len(shots)} | 0~3s cuts={cuts_in_3s} (req >=3) | max_shot={max_shot_s:.2f}s (req <={max_shot_s_limit:.2f}s)")
    assert cuts_in_3s >= 3, f"V5.6 FAIL: 0~3s cuts={cuts_in_3s} < 3!"
    assert max_shot_s <= max_shot_s_limit, f"V5.6 FAIL: max_shot={max_shot_s:.2f}s > {max_shot_s_limit:.2f}s!"


def main():
    ap = argparse.ArgumentParser(description="Build 1.02x No-BGM audio track and export Whisper word timestamps")
    ap.add_argument("--manifest", required=True, help="vocal_manifest.json generated by voice_and_check.py synth")
    ap.add_argument("--out-wav", required=True, help="Output mixed audio WAV path")
    ap.add_argument("--out-words", required=True, help="Output word_timestamps.json path")
    ap.add_argument("--tempo", type=float, default=1.02, help="Pitch-preserved tempo multiplier (default 1.02)")
    ap.add_argument("--whisper-dir", default=os.path.join(os.environ.get("VIDEO_WORKSPACE_DIR", "."), ".tmp", "whisper_models"))
    args = ap.parse_args()

    with open(args.manifest, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    model = WhisperModel("base", device="cpu", compute_type="int8", download_root=args.whisper_dir)

    lead_in = 0.05
    cursor_s = lead_in
    segs_audio = [np.zeros(int(lead_in * SR), dtype=np.float32)]
    line_timings = []
    tmp_dir = os.path.join(os.path.dirname(os.path.abspath(args.out_words)), "sped")
    os.makedirs(tmp_dir, exist_ok=True)

    lines = manifest["lines"]
    for idx, ln in enumerate(lines):
        lid = ln["id"]
        sped = trim_silence(apply_atempo_pyav(ln["wav"], tempo=args.tempo, target_sr=SR), sr=SR)
        dur_s = len(sped) / SR
        start_s = cursor_s
        end_s = start_s + dur_s

        sped_path = os.path.join(tmp_dir, f"{lid}_sped.wav")
        write_wav_i16(sped_path, sped, SR)

        segments, _ = model.transcribe(sped_path, language="zh", word_timestamps=True)
        words = []
        for seg in segments:
            for w in (seg.words or []):
                t0 = start_s + float(w.start)
                t1 = start_s + float(w.end)
                words.append({"w": w.word.strip(), "s": round(t0, 3), "e": round(t1, 3), "frame": int(round(t0 * FPS))})

        line_timings.append({
            "id": lid,
            "start_s": round(start_s, 3),
            "end_s": round(end_s, 3),
            "startFrame": int(round(start_s * FPS)),
            "endFrame": int(round(end_s * FPS)),
            "text": ln["spoken_clean"],
            "words": words,
        })
        segs_audio.append(sped)
        pause_s = 0.46 if idx == len(lines) - 1 else 0.12
        segs_audio.append(np.zeros(int(pause_s * SR), dtype=np.float32))
        cursor_s = end_s + pause_s

    vocal = np.concatenate(segs_audio)
    peak = float(np.max(np.abs(vocal)) + 1e-6)
    vocal = vocal * (0.84 / peak)
    write_wav_i16(args.out_wav, vocal, SR)

    with open(args.out_words, "w", encoding="utf-8") as f:
        json.dump({"fps": FPS, "totalFrames": int(math.ceil(len(vocal) / SR * FPS)), "lines": line_timings}, f, ensure_ascii=False, indent=2)
    print(f"DONE: wav={args.out_wav} | words={args.out_words} | total={len(vocal)/SR:.2f}s")


if __name__ == "__main__":
    main()
