"""Local ONNX models: one embedder and one cross-encoder reranker, both on CPU."""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from safetensors.numpy import load_file
from tokenizers import Tokenizer

from .config import settings

RERANK_REPO, RERANK_FILE = "cross-encoder/ettin-reranker-17m-v1", "onnx/model_quint8_avx2.onnx"
NLI_REPO, NLI_FILE = "cross-encoder/nli-deberta-v3-xsmall", "onnx/model_quint8_avx2.onnx"


@dataclass(frozen=True)
class EmbedSpec:
    """Everything that differs between embedding models. `dim` is the stored size: a Matryoshka
    model can be cut to fewer dimensions than it produces."""
    repo: str
    file: str
    dim: int
    pooling: str = "cls"                 # cls, mean or last
    query_prefix: str = ""
    passage_prefix: str = ""
    max_tokens: int = 512


BGE_SMALL = EmbedSpec("Xenova/bge-small-en-v1.5", "onnx/model_quantized.onnx", 384, "cls",
                      "Represent this sentence for searching relevant passages: ")
EMBED = BGE_SMALL
EMBED_REPO, EMBED_FILE, QUERY_PREFIX, DIM = EMBED.repo, EMBED.file, EMBED.query_prefix, EMBED.dim
# Trained on lawyer-labelled contract clauses by evals/adapter.py. Applied to questions only.
ADAPTER = Path(__file__).with_name("adapter.npy")
# Both chosen on validation contracts: how much the vector ranking counts against keywords, and how
# much that merged ranking counts against the reranker's.
VECTOR_WEIGHT = 3.0
FIRST_STAGE_WEIGHT = 2.0


def fetch(repo: str, file: str) -> str:
    """A file from a Hugging Face repo, or from a local folder holding an exported model."""
    local = Path(repo) / file
    return str(local) if Path(repo).is_dir() else hf_hub_download(repo, file)


class _Onnx:
    def __init__(self, repo: str, file: str, max_tokens: int):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = settings.threads
        opts.enable_cpu_mem_arena = False
        self.session = ort.InferenceSession(fetch(repo, file), opts, providers=["CPUExecutionProvider"])
        self.inputs = [i.name for i in self.session.get_inputs()]
        self.output = self.session.get_outputs()[0].name
        # Decoder exports take a key/value cache; an empty one means a single plain forward pass.
        self.past = {i.name: i.shape[1:] for i in self.session.get_inputs()
                     if i.name.startswith("past_key_values")}
        self.tok = Tokenizer.from_file(fetch(repo, "tokenizer.json"))
        self.tok.enable_truncation(max_tokens)
        self.tok.enable_padding()
        self.lock = threading.Lock()

    def encode(self, batch: list) -> tuple[np.ndarray, np.ndarray]:
        """Model output and attention mask for a batch of texts or text pairs."""
        enc = self.tok.encode_batch(batch)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        feed = {
            "input_ids": np.array([e.ids for e in enc], dtype=np.int64),
            "attention_mask": mask,
            "token_type_ids": np.array([e.type_ids for e in enc], dtype=np.int64),
            "position_ids": np.maximum(np.cumsum(mask, axis=1) - 1, 0),
        }
        feed = {k: v for k, v in feed.items() if k in self.inputs}
        for name, (heads, _, size) in self.past.items():
            feed[name] = np.zeros((len(batch), heads, 0, size), dtype=np.float32)
        with self.lock:
            out = self.session.run([self.output], feed)[0]
        return out, mask

    def run(self, batch: list) -> np.ndarray:
        return self.encode(batch)[0]


class Embedder(_Onnx):
    def __init__(self, spec: EmbedSpec = EMBED):
        super().__init__(spec.repo, spec.file, spec.max_tokens)
        self.spec = spec

    def _pool(self, hidden: np.ndarray, mask: np.ndarray) -> np.ndarray:
        if hidden.ndim == 2:                                   # the export already pooled
            return hidden
        if self.spec.pooling == "mean":
            m = mask[..., None].astype(np.float32)
            return (hidden * m).sum(1) / np.maximum(m.sum(1), 1)
        if self.spec.pooling == "last":
            return hidden[np.arange(len(hidden)), mask.sum(1) - 1]
        return hidden[:, 0]

    def passages(self, texts: list[str], batch: int = 8, on_progress=None,
                 prefix: str | None = None) -> np.ndarray:
        dim = self.spec.dim
        if not texts:
            return np.zeros((0, dim), dtype=np.float32)
        lead = self.spec.passage_prefix if prefix is None else prefix
        # Similar lengths go together so short passages are not padded to the longest one.
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        out = np.zeros((len(texts), dim), dtype=np.float32)
        for at in range(0, len(order), batch):
            idx = order[at:at + batch]
            vec = self._pool(*self.encode([lead + texts[i] for i in idx]))[:, :dim]
            out[idx] = vec / np.linalg.norm(vec, axis=1, keepdims=True)
            if on_progress:
                on_progress(min(at + batch, len(order)), len(order))
        return out

    def questions(self, texts: list[str], batch: int = 8) -> np.ndarray:
        """Question vectors before the adapter."""
        return self.passages(texts, batch, prefix=self.spec.query_prefix)

    def query(self, text: str) -> np.ndarray:
        return adapt(self.questions([text])[0])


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
            return load_file(fetch(repo, f"{name}/model.safetensors"))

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
