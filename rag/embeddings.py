from functools import lru_cache

from sentence_transformers import SentenceTransformer

from backend.config import get_settings


class SentenceTransformerEmbeddingFunction:
    def __init__(self, model_name: str):
        self.model = SentenceTransformer(model_name)

    def __call__(self, input: list[str]) -> list[list[float]]:
        embeddings = self.model.encode(input, normalize_embeddings=True)
        return embeddings.tolist()


@lru_cache
def get_embedding_function() -> SentenceTransformerEmbeddingFunction:
    settings = get_settings()
    return SentenceTransformerEmbeddingFunction(settings.EMBEDDING_MODEL_NAME)
