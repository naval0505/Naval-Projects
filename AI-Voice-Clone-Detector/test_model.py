"""Check that ONNX Runtime can load the model and return a finite logit."""
import time
import numpy as np
from detector import WINDOW, load_model


def main():
    print("[+] VIEH VoiceGuard")
    start = time.perf_counter()
    session = load_model()
    print("[+] Provider:", session.get_providers())
    for item in session.get_inputs():
        print("[+] Input:", item.name, item.shape)
    for item in session.get_outputs():
        print("[+] Output:", item.name, item.shape)
    audio = np.zeros((1, WINDOW), dtype=np.float32)
    value = session.run(["spoof_logit"], {"waveform": audio})[0]
    if value.size != 1 or not np.isfinite(value).all():
        raise SystemExit("Invalid output. Check the model file.")
    print("[+] Inference successful")
    print(f"[+] Total time: {time.perf_counter() - start:.2f} seconds")


if __name__ == "__main__":
    main()
