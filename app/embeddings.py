import json

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .config import settings


class LocalEmbedder:
    """Offline fallback for dev/tests (char n-gram TF-IDF, L2-normalised). NOT semantic like Titan."""
    name = "local-tfidf-char"
    min_sim = 0.17

    def __init__(self):
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)

    def fit(self, texts):
        self.vec.fit(texts)
        return self

    def embed(self, texts):
        return self.vec.transform(texts).toarray().astype("float32")


class BedrockEmbedder:
    """Amazon Titan Text Embeddings V2 through Bedrock. Calibrate min_sim on your own golden set."""
    name = "bedrock-titan-v2"
    min_sim = 0.30

    def __init__(self):
        import boto3
        self.client = boto3.client("bedrock-runtime", region_name=settings.aws_region)

    def fit(self, texts):
        return self

    def embed(self, texts):
        out = []
        for t in texts:
            r = self.client.invoke_model(
                modelId=settings.bedrock_embed_id,
                body=json.dumps({"inputText": t, "dimensions": 512, "normalize": True}),
            )
            out.append(json.loads(r["body"].read())["embedding"])
        return np.asarray(out, dtype="float32")
