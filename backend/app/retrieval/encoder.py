"""One local CPU encoder with the same input policy on both sides of search."""

import hashlib
import json
from importlib.metadata import version
from time import perf_counter

import numpy as np

from .evidence import OVERLAP, Budget, Tokens
from .weights import DIRECTORY, MANIFEST, verify_model

DIMENSION = 384
BATCH_SIZE = 8


class MiniLM:
    def __init__(self) -> None:
        verify_model()
        import torch
        from sentence_transformers import SentenceTransformer

        torch.set_num_threads(1)
        start = perf_counter()
        self.model = SentenceTransformer(
            str(DIRECTORY),
            device="cpu",
            local_files_only=True,
            trust_remote_code=False,
            model_kwargs={"use_safetensors": True},
        )
        self.load_ms = (perf_counter() - start) * 1000
        limit = min(self.model.max_seq_length, self.model.tokenizer.model_max_length)
        if (
            self.model.get_embedding_dimension() != DIMENSION
            or limit != 256
            or self.model[1].pooling_mode != "mean"
            or self.model.default_prompt_name is not None
        ):
            raise ValueError("Unexpected MiniLM dimension, pooling, prompt or token limit.")
        self.budget = Budget(self._tokens, limit)
        self.batch_size = BATCH_SIZE
        self._settings = {
            "model": MANIFEST["model"],
            "revision": MANIFEST["revision"],
            "packages": {
                k: version(k)
                for k in ("sentence-transformers", "transformers", "tokenizers", "torch", "numpy")
            },
            "tokenizer": "BertTokenizer, uncased WordPiece, special tokens included",
            "limit": limit,
            "overlap": OVERLAP,
            "dimensions": DIMENSION,
            "input": "char-v1 normalized passage or trimmed query, no prompt, windows-v1",
            "pooling": "attention-mask mean",
            "normalization": "L2",
            "backend": "torch-cpu-float32",
        }
        self.document_calls = self.query_calls = 0

    @property
    def settings(self) -> dict:
        return {**self._settings, "batch_size": self.batch_size}

    @property
    def signature(self) -> str:
        config = json.dumps([MANIFEST, self.settings], sort_keys=True)
        return hashlib.sha256(config.encode()).hexdigest()

    def _tokens(self, text: str) -> Tokens:
        data = self.model.tokenizer(
            text,
            add_special_tokens=True,
            truncation=False,
            padding=False,
            return_offsets_mapping=True,
            return_special_tokens_mask=True,
            verbose=False,
        )
        ids = data["input_ids"]
        offsets = tuple(
            (a, b)
            for (a, b), special in zip(
                data["offset_mapping"], data["special_tokens_mask"], strict=True
            )
            if not special
        )
        return Tokens(len(ids), offsets, ids.count(self.model.tokenizer.unk_token_id))

    def _encode(self, texts: list[str]) -> np.ndarray:
        if not 1 <= len(texts) <= self.batch_size <= BATCH_SIZE:
            raise ValueError("Invalid batch size.")
        for text in texts:
            tokens = self._tokens(text)
            if not tokens.offsets or tokens.count > self.budget.limit:
                raise ValueError("Refusing blank or over-budget encoder input.")
        return np.ascontiguousarray(
            self.model.encode(
                texts,
                batch_size=self.batch_size,
                convert_to_numpy=True,
                show_progress_bar=False,
                normalize_embeddings=True,
                precision="float32",
            ),
            dtype=np.float32,
        )

    def documents(self, texts: list[str]) -> np.ndarray:
        vectors = self._encode(texts)
        self.document_calls += 1
        return vectors

    def query(self, value: str) -> np.ndarray:
        vector = self._encode([self.budget.query(value)])
        self.query_calls += 1
        return vector
