# kokoro-voiceover

Local, CPU-only voiceover with the open Kokoro-82M model (Apache-2.0) via onnxruntime.
One WAV per script line plus a `timeline.json` (start/duration per line) to sync animations or subtitles to.

```bash
python3.12 -m venv venv && . venv/bin/activate
pip install onnxruntime numpy spacy num2words addict regex
pip install --no-deps misaki==0.9.4
pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
# model + voices (~355 MB) from https://github.com/thewh1teagle/kokoro-onnx/releases
export KOKORO_DIR=$PWD/models
python voiceover.py lines.json out/ --voice am_michael:0.6,am_onyx:0.4 --speed 1.05
```

- `tts.py`: model wrapper. G2P with misaki's lexicon + spaCy, **no espeak-ng fallback** (no GPL dependency); words missing from the lexicon are reported in `unknownWords`. Fix them with inline phonemes: `[Kokoro](/kˈOkəɹO/)`.
- `voiceover.py`: script → WAVs + timeline.
- Voice blends: `name:weight,name:weight` (weighted average of the style vectors).

Measured on a 4-vCPU cloud container (no GPU), 14.6 s of speech: 7.2 s synthesis with 2 threads, 4.6 s with 4 threads (real-time factor 0.49 / 0.31), after model load.
