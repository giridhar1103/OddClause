"""Local ONNX models: one embedder and one cross-encoder reranker, both on CPU."""

from __future__ import annotations

import math
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from safetensors.numpy import load_file
from tokenizers import Tokenizer

from .config import settings

EMBED_REPO, EMBED_FILE = "Xenova/bge-small-en-v1.5", "onnx/model_quantized.onnx"
RERANK_REPO, RERANK_FILE = "cross-encoder/ettin-reranker-17m-v1", "onnx/model_quint8_avx2.onnx"
NLI_REPO, NLI_FILE = "cross-encoder/nli-deberta-v3-xsmall", "onnx/model_quint8_avx2.onnx"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
DIM = 384
# Trained on lawyer-labelled contract clauses by evals/adapter.py. Applied to questions only.
ADAPTER = Path(__file__).with_name("adapter.npy")
# Both chosen on validation contracts: how much the vector ranking counts against keywords, and how
# much that merged ranking counts against the reranker's.
VECTOR_WEIGHT = 3.0
FIRST_STAGE_WEIGHT = 2.0


class _Onnx:
    def __init__(self, repo: str, file: str, max_tokens: int):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = settings.threads
        opts.enable_cpu_mem_arena = False
        self.session = ort.InferenceSession(
            hf_hub_download(repo, file), opts, providers=["CPUExecutionProvider"])
        self.inputs = [i.name for i in self.session.get_inputs()]
        self.tok = Tokenizer.from_file(hf_hub_download(repo, "tokenizer.json"))
        self.tok.enable_truncation(max_tokens)
        self.tok.enable_padding()
        self.lock = threading.Lock()

    def run(self, batch: list) -> np.ndarray:
        enc = self.tok.encode_batch(batch)
        feed = {
            "input_ids": np.array([e.ids for e in enc], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64),
            "token_type_ids": np.array([e.type_ids for e in enc], dtype=np.int64),
        }
        with self.lock:
            return self.session.run(None, {k: v for k, v in feed.items() if k in self.inputs})[0]


class Embedder(_Onnx):
    def __init__(self, repo: str = EMBED_REPO, file: str = EMBED_FILE):
        super().__init__(repo, file, 512)

    def passages(self, texts: list[str], batch: int = 8, on_progress=None) -> np.ndarray:
        if not texts:
            return np.zeros((0, DIM), dtype=np.float32)
        # Similar lengths go together so short passages are not padded to the longest one.
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        out = np.zeros((len(texts), DIM), dtype=np.float32)
        for at in range(0, len(order), batch):
            idx = order[at:at + batch]
            cls = self.run([texts[i] for i in idx])[:, 0]
            out[idx] = cls / np.linalg.norm(cls, axis=1, keepdims=True)
            if on_progress:
                on_progress(min(at + batch, len(order)), len(order))
        return out

    def query(self, text: str) -> np.ndarray:
        return adapt(self.passages([QUERY_PREFIX + text])[0])


@lru_cache(1)
def _adapter() -> np.ndarray:
    return np.load(ADAPTER)


def adapt(vec: np.ndarray) -> np.ndarray:
    """Move a question vector towards the clauses that answer questions like it."""
    out = vec @ _adapter()
    return out / np.linalg.norm(out, axis=-1, keepdims=True)


class Reranker(_Onnx):
    """The ONNX file holds the encoder only, so the published scoring head is applied here."""

    def __init__(self, repo: str = RERANK_REPO, file: str = RERANK_FILE):
        super().__init__(repo, file, 512)

        def part(name: str) -> dict[str, np.ndarray]:
            return load_file(hf_hub_download(repo, f"{name}/model.safetensors"))

        self.dense = part("2_Dense")["linear.weight"].T
        norm, out = part("3_LayerNorm"), part("4_Dense")
        self.scale, self.shift = norm["norm.weight"], norm["norm.bias"]
        self.out, self.bias = out["linear.weight"][0], float(out["linear.bias"][0])

    def _head(self, cls: np.ndarray) -> np.ndarray:
        x = cls @ self.dense
        x = x * 0.5 * (1 + _erf(x / math.sqrt(2)))                         # GELU
        x = (x - x.mean(1, keepdims=True)) / np.sqrt(x.var(1, keepdims=True) + 1e-5)
        return (x * self.scale + self.shift) @ self.out + self.bias

    def scores(self, query: str, texts: list[str], batch: int = 8) -> np.ndarray:
        out = np.zeros(len(texts), dtype=np.float32)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for at in range(0, len(order), batch):
            idx = order[at:at + batch]
            out[idx] = self._head(self.run([(query, texts[i]) for i in idx])[:, 0])
        return out


_erf = np.vectorize(math.erf, otypes=[np.float32])


class Contradiction(_Onnx):
    """DeBERTa-v3 trained on natural language inference. Scores how likely two sentences contradict."""

    def __init__(self, repo: str = NLI_REPO, file: str = NLI_FILE):
        super().__init__(repo, file, 160)

    def scores(self, pairs: list[tuple[str, str]], batch: int = 16) -> np.ndarray:
        out = np.zeros(len(pairs), dtype=np.float32)
        order = sorted(range(len(pairs)), key=lambda i: len(pairs[i][0]) + len(pairs[i][1]))
        for at in range(0, len(order), batch):
            idx = order[at:at + batch]
            z = self.run([pairs[i] for i in idx])
            z = np.exp(z - z.max(axis=1, keepdims=True))
            out[idx] = z[:, 0] / z.sum(axis=1)
        return out


@lru_cache(1)
def contradiction() -> Contradiction:
    return Contradiction()


@lru_cache(1)
def embedder() -> Embedder:
    return Embedder()


@lru_cache(1)
def reranker() -> Reranker:
    return Reranker()


def release() -> None:
    """Drop the loaded models. ONNX Runtime can abort the process if a session is torn down while Python is exiting."""
    import gc
    for f in (embedder, reranker, contradiction):
        getattr(f, "cache_clear", lambda: None)()
    gc.collect()
