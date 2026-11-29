"""Turn a script into one WAV per line plus a timeline.json you can sync visuals to.

    python voiceover.py lines.json out/ --voice am_michael:0.6,am_onyx:0.4 --speed 1.05 --gap 0.35

lines.json: [{"id": "l1", "text": "...", "gap": 0.6}, ...]   (gap = silence after the line, optional)
Needs: Python 3.12 (misaki 0.9.4 does not install on 3.13), onnxruntime, numpy, misaki, spacy + en_core_web_sm,
and the Kokoro v1.0 ONNX model + voices from github.com/thewh1teagle/kokoro-onnx releases in $KOKORO_DIR.
"""
import argparse
import json
import os
import wave

import numpy as np

import tts  # tts.py next to this file


def write_wav(path: str, audio: np.ndarray) -> None:
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(tts.SR)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("lines")
    ap.add_argument("out")
    ap.add_argument("--voice", default="am_michael")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--gap", type=float, default=0.35, help="default silence after each line (s)")
    ap.add_argument("--threads", type=int, default=os.cpu_count())
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    k = tts.Kokoro(threads=a.threads)
    t, timeline = 0.4, []  # small lead-in before the first line
    for ln in json.load(open(a.lines, encoding="utf-8")):
        audio = tts.trim(k.synth(ln["text"], voice=a.voice, speed=a.speed))
        write_wav(os.path.join(a.out, ln["id"] + ".wav"), audio)
        dur = round(len(audio) / tts.SR, 3)
        timeline.append({"id": ln["id"], "start": round(t, 3), "dur": dur, "text": ln["text"]})
        t += dur + ln.get("gap", a.gap)

    result = {"voice": a.voice, "speed": a.speed, "duration": round(t + 0.6, 3),
              "unknownWords": sorted(k.unknown), "lines": timeline}
    json.dump(result, open(os.path.join(a.out, "timeline.json"), "w"), indent=1, ensure_ascii=False)
    print(json.dumps({"duration": result["duration"], "unknownWords": result["unknownWords"]}))


if __name__ == "__main__":
    main()
