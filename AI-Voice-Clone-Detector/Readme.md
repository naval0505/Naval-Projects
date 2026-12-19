# VIEH VoiceGuard

**A CPU-based voice deepfake detection lab from VIEH Group**

Compare a known human recording with a synthetic sample of your own voice. A Python command-line tool decodes each file, scores short sections of speech and prints a report. A WhatsApp MP4 with an audio track works directly. No manual conversion is needed for detection.

The detector uses the pretrained [VoiceGuard XLS-R + AASIST Indic model by Hashim Bhagad](https://huggingface.co/Hashim-Bhagad/voiceguard-xlsr-aasist-indic). VIEH VoiceGuard provides the local workflow and reporting code. It does not train a new model, verify a speaker's identity or tell you whether a caller is committing fraud.

> **Before publishing**
> The upstream model is licensed [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Check permission before using it commercially, including in monetized content. The download script fetches weights separately. Keep personal recordings and model files out of Git.

## Contents

- [Requirements](#requirements)
- [Install on Linux](#install-on-linux)
- [Prepare two samples](#prepare-two-samples)
- [Run the comparison](#run-the-comparison)
- [How scoring works](#how-scoring-works)
- [Troubleshooting](#troubleshooting)
- [Publish the repository](#publish-the-repository)

## Requirements

| Component | What you need |
| --- | --- |
| Operating system | Debian, Ubuntu or Kali Linux with a compatible 64-bit Python build |
| CPU and memory | CPU inference with two intra-op threads. The original lab used a VPS with 15 GiB RAM. This is a reference setup, not a measured minimum. |
| Python | Python 3.11 or 3.12 recommended, with pip |
| System tools | FFmpeg for decoding, Git for cloning and OpenSSH client for optional file transfers |
| Python packages | NumPy for waveform processing, ONNX Runtime for CPU inference and huggingface-hub for downloading weights |
| Storage | About 1.26 GB for the model alone. Allow several GB for packages, downloads and recordings. |
| Network | Required to install dependencies and fetch the model. The detector processes local recordings offline after setup. |

No GPU, PyTorch, Ollama, API key or `.env` file is needed to analyze existing audio. The optional hosted Hindi demo runs separately.

## Install on Linux

### 1. Prepare the machine

Run the following commands on the machine that will analyze the files. Use an ordinary user account for Python. If already signed in as root, omit `sudo` from the system package commands.

```bash
sudo apt update
sudo apt install -y python3 python3-pip ffmpeg git openssh-client
python3 --version
ffmpeg -version | head -n 1
nproc
free -h
df -h .
```

### 2. Get the project

For the existing VPS installation, use `cd /opt/vieh-voiceguard` instead. Keep a backup of any local edits before replacing scripts. Copy all three Python files together because the smoke test imports the detector.

| File | Purpose |
| --- | --- |
| [requirements.txt](requirements.txt) | Compatible package ranges |
| [download_model.py](download_model.py) | Fetches the ONNX model into models/ |
| [test_model.py](test_model.py) | Runs a basic CPU inference check |
| [detector.py](detector.py) | Decodes, scores and reports on one file |
| [.gitignore](.gitignore) | Excludes local packages, weights, audio and reports |

### 3. Install dependencies in the project folder

This matches the VPS layout without a virtual environment. Run the commands from the project root.

```bash
mkdir -p models original synthetic reports packages
python3 -m pip install --target="$PWD/packages" -r requirements.txt
export PYTHONPATH="$PWD/packages"
python3 -c 'import numpy, onnxruntime, huggingface_hub; print(onnxruntime.get_available_providers())'
```

Look for `CPUExecutionProvider`. Repeat the export from the project root whenever you start a new terminal session. If the packages already work, skip reinstalling them. The earlier lab also installed soundfile and libsndfile1. This version uses FFmpeg for decoding and needs neither extra package.

### 4. Download and test the model

```bash
python3 download_model.py
ls -lh models/model.onnx
python3 test_model.py
```

If you already have the correct weights in `models/model.onnx`, skip the download. The helper downloads the current upstream revision. For reproducible experiments, record the exact weights and package versions you used.

```bash
sha256sum models/model.onnx > reports/model.sha256
python3 -m pip freeze --path "$PWD/packages" > reports/packages.txt
```

The smoke test sends one zero-filled waveform to the model. A successful run should include these lines.

```text
[+] Provider: ['CPUExecutionProvider']
[+] Input: waveform ['batch', 64600]
[+] Output: spoof_logit ['batch']
[+] Inference successful
```

The original VPS run took 13.64 seconds including model loading. Your time will vary. This check establishes that inference runs. It says nothing about accuracy on speech.

## Prepare two samples

### A. Human recording

Record 10–20 seconds of clear speech in a quiet room. Keep the unedited microphone file if possible. If using a WhatsApp recording, keep a copy of that too. Use only recordings you have permission to process.

For a local installation, copy the recording into `original/`. For the VPS, run the following on your **local computer**. Replace USER and VPS_HOST with your SSH login and hostname. Adjust the destination if you installed elsewhere. The SSH user needs write access to the destination.

```bash
scp "$HOME/Downloads/WhatsApp Audio.mp4" USER@VPS_HOST:/opt/vieh-voiceguard/original/recording.mp4
```

### B. Synthetic recording

If you already have a synthetic recording, skip the hosted demo. For a closer comparison, use the same sentence, speaker and similar duration in both test files. Use a separate short recording as the voice reference.

1. On your own computer, prepare a WAV reference if needed. The following command selects the first audio track and leaves the source intact.

   ```bash
   ffmpeg -n -i "$HOME/Downloads/WhatsApp Audio.mp4" -map 0:a:0 -vn -ac 1 -ar 24000 -c:a pcm_s16le reference.wav
   ```
2. Open [Resemble AI's Chatterbox Hindi demo](https://huggingface.co/spaces/ResembleAI/Chatterbox-Multilingual-TTS-hi). This optional step sends audio to a third party. Review its terms and use only your own voice or a consenting speaker. Skip it when audio must remain private.
3. In **Reference Audio File (Optional)**, select the WAV. Enter a short Hindi sentence under **Text to synthesize**. For example, “आज हम दो आवाज़ों की तुलना करेंगे और देखेंगे कि कंप्यूटर को इनमें क्या अंतर सुनाई देता है।”
4. Leave Exaggeration and CFG/Pace at 0.5. Select **Generate**, preview **Output Audio** and download the sample. Label it as synthetic when sharing.
5. Save the WAV in `synthetic/cloned.wav`. For a VPS, transfer it from the local computer.

```bash
scp "$HOME/Downloads/cloned.wav" USER@VPS_HOST:/opt/vieh-voiceguard/synthetic/cloned.wav
```

If the downloaded file uses another format, keep its actual extension and adjust the command. Renaming a file does not convert the audio.

## Run the comparison

From the project directory on the analysis machine, run each file separately. The commands below use Bash and keep a copy of each report.

```bash
export PYTHONPATH="$PWD/packages"
ls -lh original/ synthetic/
set -o pipefail
python3 detector.py "original/recording.mp4" | tee reports/original.txt
python3 detector.py "synthetic/cloned.wav" | tee reports/synthetic.txt
grep -E '^(File |Duration |Spoof Score |Inference Time|Result )' reports/*.txt
```

You can also run `python3 detector.py "original/WhatsApp Audio.mp4"` for filenames with spaces. The script accepts one local file per run. Common inputs include WAV, MP3, MP4, M4A, OGG and FLAC when supported by your FFmpeg build.

Record the results without assuming which clip will score higher.

| Known source | Spoof score | Result | What to check |
| --- | --- | --- | --- |
| Direct microphone | — | — | Baseline for genuine speech |
| Same recording after WhatsApp | — | — | Does compression change the score? |
| Chatterbox sample | — | — | Did the detector flag the synthetic audio? |

If the genuine clip is compressed and the synthetic clip is clean, the difference may reflect the encoding. For a stronger test, compare both clean files and then both compressed copies. Two successful runs show that the files were processed. Measuring accuracy requires a larger labeled dataset.

## How scoring works

1. **Decode.** FFmpeg selects the first audio stream, drops video and converts the signal to mono 16 kHz float32 samples. All decoded samples are held in memory, so start with short clips.
2. **Split.** The model expects 64,600 samples per input, or 4.0375 seconds. Short clips repeat to fill one window. Longer clips use full consecutive windows. If a remainder exists, the last window ends at the end of the clip and overlaps the previous one.
3. **Infer.** The pretrained XLS-R encoder extracts speech features. The AASIST classifier produces one raw score, called a logit, per window. Larger values indicate more synthetic-sounding audio.
4. **Aggregate.** The script averages the logits, then applies the sigmoid function once. It prints per-window scores separately. The final score is not the mean of the displayed percentages.
5. **Report.** The program assigns a risk label using the unrounded score. The inference timer excludes model loading and FFmpeg decoding.

```text
mean_logit = sum(window_logits) / number_of_windows
spoof_score = 1 / (1 + exp(-mean_logit))
```

| Displayed scale | Label | Interpretation |
| --- | --- | --- |
| Below 5.393% | LOW SPOOF RISK | Below the upstream alert threshold. A clone can still be missed. |
| 5.393% to below 50% | SUSPICIOUS AUDIO | Review the recording and compare with a clean source. |
| 50% and above | HIGH SPOOF RISK | Stronger model signal. Independent verification is still needed. |

The [upstream model card](https://huggingface.co/Hashim-Bhagad/voiceguard-xlsr-aasist-indic#threshold) reports a development threshold of 0.05393. This project adds a second reporting boundary at 0.5. A score of 80% does not establish an 80% probability of fraud. Compression, noise, dialect, unseen generators and limited speech can affect results. A whole-file average can hide a short synthetic passage. Inspect individual windows too.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Audio file not found | Check `pwd` and `ls -lah original/ synthetic/`. Confirm the upload went to the VPS and quote the exact filename. |
| ModuleNotFoundError | From the project root, run `export PYTHONPATH="$PWD/packages"` again. Check that pip and the script use the same Python interpreter. |
| No compatible ONNX Runtime package | Check `python3 --version` and `uname -m`. Try a supported 64-bit Python 3.11 or 3.12 installation. |
| Missing model or incomplete download | Check free space and network access to Hugging Face, then rerun `python3 download_model.py`. |
| FFmpeg reports no audio stream | Run `ffprobe -hide_banner "original/recording.mp4"`. Look for an Audio stream and check that the file plays. |
| High score on genuine speech | Try a clean microphone recording. Re-encoding compressed audio as WAV cannot restore lost information. |
| Slow or killed process | Check `free -h`, test a shorter file and run one analysis at a time. |
| Hosted demo unavailable | Use an existing labeled synthetic sample. The detector works independently of the demo. |

## Publish the repository

Create an empty GitHub repository named `vieh-voiceguard`. For an extracted ZIP without a Git remote, run the following from the project directory. Replace YOUR_USERNAME first. If you cloned an existing repo, skip initialization and adding the remote.

```bash
git init -b main
git add README.md detector.py test_model.py download_model.py requirements.txt .gitignore
git diff --cached --name-only
```

Verify that only the six intended files are staged. Keep model weights, recordings, reports and private server details out of the repository.

```bash
git commit -m "Add VIEH VoiceGuard CPU audio detection lab"
git remote add origin https://github.com/YOUR_USERNAME/vieh-voiceguard.git
git push -u origin main
```

## Credits

- [VoiceGuard Indic](https://huggingface.co/Hashim-Bhagad/voiceguard-xlsr-aasist-indic) by Hashim Bhagad for the model, preprocessing guidance and threshold.
- [Chatterbox Hindi](https://huggingface.co/ResembleAI/Chatterbox-Multilingual-hi) by Resemble AI for the optional synthetic audio experiment.
- [ONNX Runtime](https://onnxruntime.ai/), [FFmpeg](https://ffmpeg.org/) and [NumPy](https://numpy.org/) for local inference and audio processing.

The upstream model license applies to its weights. This package does not grant additional rights to third-party models or recordings.

# JAI SHRI RAM
