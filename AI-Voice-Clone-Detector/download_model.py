"""Download the pretrained VoiceGuard Indic weights into this project."""
from pathlib import Path
from huggingface_hub import hf_hub_download

if __name__ == "__main__":
    path = hf_hub_download(
        repo_id="Hashim-Bhagad/voiceguard-xlsr-aasist-indic",
        filename="model.onnx",
        local_dir=str(Path(__file__).resolve().parent / "models"),
    )
    print("Model downloaded:", path)
