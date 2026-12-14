"""Embedding backends and protocol contract for dense policy retrieval."""

import json
from collections.abc import Sequence
from typing import Any, Protocol, Self, runtime_checkable

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .config import settings


@runtime_checkable
class Embedder(Protocol):
    """Structural interface shared by offline and Bedrock embedding providers."""

    name: str
    min_sim: float

    def fit(self, texts: Sequence[str]) -> Self:
        """Fit any corpus-dependent state on policy clause texts."""
        ...

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """Encode texts into a 2D float32 array of embedding vectors."""
        ...


class LocalEmbedder:
    """Offline fallback for dev/tests (char n-gram TF-IDF, L2-normalised). NOT semantic like Titan."""

    name: str = "local-tfidf-char"
    min_sim: float = 0.17

    def __init__(self) -> None:
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)

    def fit(self, texts: Sequence[str]) -> Self:
        """Fit character n-gram TF-IDF vocabulary on policy clauses."""
        self.vec.fit(texts)
        return self

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """Transform input texts into L2-normalized dense float32 vectors."""
        return self.vec.transform(texts).toarray().astype("float32")


class BedrockEmbedder:
    """Amazon Titan Text Embeddings V2 through Bedrock. Calibrate min_sim on your own golden set."""

    name: str = "bedrock-titan-v2"
    min_sim: float = 0.30

    def __init__(self, client: Any | None = None) -> None:
        if client is None:
            import boto3

            client = boto3.client("bedrock-runtime", region_name=settings.aws_region)
        self.client = client

    def fit(self, texts: Sequence[str]) -> Self:
        """No-op for pretrained Bedrock embeddings."""
        return self

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """Invoke Bedrock Titan Embed v2 for each text and return a float32 matrix."""
        out: list[list[float]] = []
        for text in texts:
            response = self.client.invoke_model(
                modelId=settings.bedrock_embed_id,
                body=json.dumps({"inputText": text, "dimensions": 512, "normalize": True}),
            )
            out.append(json.loads(response["body"].read())["embedding"])
        return np.asarray(out, dtype="float32")
