"""Kokoro-82M text-to-speech on CPU via onnxruntime.

G2P uses misaki (lexicon + spaCy) WITHOUT the espeak-ng fallback, so no GPL code is loaded.
Words missing from the lexicon are reported; give them explicit phonemes with misaki's
inline syntax, e.g. "[Kokoro](/kˈOkəɹO/)".
"""

from __future__ import annotations

import json
import os
import re

import numpy as np

SR = 24000
MODEL_DIR = os.environ.get('KOKORO_DIR', '/models')
_VOCAB = json.load(open(os.path.join(os.path.dirname(__file__), 'kokoro_vocab.json'), encoding='utf-8'))


class Kokoro:
    def __init__(self, model: str | None = None, voices: str | None = None, threads: int | None = None):
        import onnxruntime as ort
        opts = ort.SessionOptions()
        if threads:
            opts.intra_op_num_threads = threads
        self.sess = ort.InferenceSession(model or os.path.join(MODEL_DIR, 'kokoro-v1.0.onnx'), opts,
                                         providers=['CPUExecutionProvider'])
        self.inputs = {i.name: i for i in self.sess.get_inputs()}
        self.tok_name = 'input_ids' if 'input_ids' in self.inputs else 'tokens'
        self.voices = np.load(voices or os.path.join(MODEL_DIR, 'voices-v1.0.bin'))
        self._g2p = {}
        self.unknown: set[str] = set()

    def g2p(self, british: bool):
        if british not in self._g2p:
            from misaki import en
            self._g2p[british] = en.G2P(trf=False, british=british, fallback=None, unk='')
        return self._g2p[british]

    def voice(self, spec: str) -> np.ndarray:
        """'am_michael' or a blend like 'am_michael:0.7,am_onyx:0.3'."""
        parts = [p.split(':') for p in spec.split(',') if p.strip()]
        total, acc = 0.0, None
        for p in parts:
            w = float(p[1]) if len(p) > 1 else 1.0
            v = self.voices[p[0].strip()] * w
            acc = v if acc is None else acc + v
            total += w
        return acc / total

    def phonemize(self, text: str, british: bool) -> str:
        g2p = self.g2p(british)
        ps, tokens = g2p(text)
        for t in tokens:
            if t.phonemes in (None, '') and re.search(r'[A-Za-z0-9]', t.text or ''):
                self.unknown.add(t.text)
        return ps

    def synth(self, text: str, voice: str = 'am_michael', speed: float = 1.0) -> np.ndarray:
        first = voice.split(',')[0].strip()
        ps = self.phonemize(text, british=first.startswith('b'))
        style_pack = self.voice(voice)
        out = []
        # split long phoneme strings at sentence/clause punctuation, max 500 tokens per pass
        for piece in _split(ps, 500):
            ids = [_VOCAB[c] for c in piece if c in _VOCAB]
            if not ids:
                continue
            style = style_pack[min(len(ids), len(style_pack)) - 1]
            feeds = {self.tok_name: np.array([[0, *ids, 0]], dtype=np.int64),
                     'style': np.asarray(style, dtype=np.float32).reshape(1, -1),
                     'speed': np.array([speed], dtype=np.float32)}
            if self.inputs['speed'].type == 'tensor(int32)':
                feeds['speed'] = np.array([round(speed)], dtype=np.int32)
            audio = self.sess.run(None, feeds)[0]
            out.append(np.asarray(audio, dtype=np.float32).reshape(-1))
        return np.concatenate(out) if out else np.zeros(0, dtype=np.float32)


def _split(ps: str, limit: int) -> list[str]:
    if len(ps) <= limit:
        return [ps]
    chunks, cur = [], ''
    for part in re.split(r'(?<=[.!?;:,])\s+', ps):
        if cur and len(cur) + len(part) + 1 > limit:
            chunks.append(cur)
            cur = part
        else:
            cur = f'{cur} {part}'.strip()
    if cur:
        chunks.append(cur)
    return [c[i:i + limit] for c in chunks for i in range(0, len(c), limit)]


def trim(audio: np.ndarray, thresh: float = 0.01, pad: int = int(0.05 * SR)) -> np.ndarray:
    idx = np.where(np.abs(audio) > thresh)[0]
    if not len(idx):
        return audio
    return audio[max(0, idx[0] - pad): idx[-1] + pad]
