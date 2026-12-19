"""VIEH VoiceGuard CPU detector for local, prerecorded audio."""
import argparse
import math
from pathlib import Path
import subprocess
import time

import numpy as np
import onnxruntime as ort

MODEL = Path(__file__).resolve().parent / "models" / "model.onnx"
RATE = 16000
WINDOW = 64600
THRESHOLD = 0.05393


def load_model():
    if not MODEL.is_file():
        raise SystemExit("Missing models/model.onnx. Run python3 download_model.py first.")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(MODEL), sess_options=options,
                                providers=["CPUExecutionProvider"])


def decode(path):
    if not path.is_file():
        raise SystemExit(f"Audio file not found: {path.resolve()}")
    try:
        raw = subprocess.check_output([
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(path.resolve()),
            "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"
        ])
    except FileNotFoundError:
        raise SystemExit("Install ffmpeg and ensure it is on PATH.")
    except subprocess.CalledProcessError:
        raise SystemExit("FFmpeg could not decode the first audio track.")
    audio = np.frombuffer(raw, dtype="<f4")
    if not audio.size or not np.isfinite(audio).all():
        raise SystemExit("Empty or invalid audio.")
    if not np.any(audio):
        raise SystemExit("Digital silence. Choose a clip containing speech.")
    return audio


def windows(audio):
    if audio.size < WINDOW:
        yield np.resize(audio, WINDOW)
        return
    for offset in range(0, audio.size - WINDOW + 1, WINDOW):
        yield audio[offset:offset + WINDOW]
    if audio.size % WINDOW:
        yield audio[-WINDOW:]


def sigmoid(x):
    return 1 / (1 + math.exp(-x)) if x >= 0 else math.exp(x) / (1 + math.exp(x))


def classify(score):
    if score >= 0.5:
        return "HIGH SPOOF RISK"
    if score >= THRESHOLD:
        return "SUSPICIOUS AUDIO"
    return "LOW SPOOF RISK"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path, help="Local audio or video file")
    path = parser.parse_args().audio
    print("VIEH VoiceGuard v1.0")
    audio = decode(path)
    print("[*] Loading AI model...")
    session = load_model()
    scores = []
    start = time.perf_counter()
    for i, segment in enumerate(windows(audio), 1):
        waveform = segment.reshape(1, WINDOW).astype(np.float32)
        logit = float(session.run(None, {"waveform": waveform})[0].item())
        if not math.isfinite(logit):
            raise SystemExit("Model returned an invalid score.")
        scores.append(logit)
        print(f"[*] Segment {i}: Spoof score {sigmoid(logit):.3%}")
    score = sigmoid(float(np.mean(scores)))
    print("\nANALYSIS REPORT")
    print(f"File          : {path}")
    print(f"Duration      : {audio.size / RATE:.2f}s")
    print(f"Audio segments: {len(scores)}")
    print(f"Spoof Score   : {score:.3%}")
    print(f"Inference Time: {time.perf_counter() - start:.2f}s")
    print(f"Result        : {classify(score)}")
    print("Experimental signal only. This cannot establish identity or intent.")


if __name__ == "__main__":
    main()
