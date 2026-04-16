# -----------------------------------------------------
# Semantic Matching Implementation
# Owners: James Sharman, Terrence Wesh, Ada Guo, Neal Valdez, Aniya Stanford
# -----------------------------------------------------
# James Sharman:
# - Sentence embedding model selection guidance (MiniLM baseline)
# Terrence Wesh:
# - generate_embedding implementation
# Aniya Stanford:
# - chunking + section embedding helpers
# - lazy model loading for better system performance and processing flow
# -----------------------------------------------------

import numpy as np
from typing import List, Optional
from sentence_transformers import SentenceTransformer


# James Sharman recommendation: fast + CPU-friendly baseline
# Aniya Stanford PERFORMANCE UPDATE:
# - Do not load the embedding model immediately at import time.
# - Load it only when embeddings are actually needed.
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
embedding_model = None


def get_embedding_model() -> SentenceTransformer:
    """
    Lazily create and return the shared sentence embedding model.
    This avoids paying model startup cost before semantic matching is needed.
    """
    global embedding_model
    if embedding_model is None:
        try:
            embedding_model = SentenceTransformer(MODEL_NAME)
        except Exception:
            embedding_model = None
    return embedding_model


def generate_embedding(text: str) -> np.ndarray:
    """
    Terrence Wesh:
    Converts input text into a semantic embedding vector.
    Returns a zero-vector if text is empty.

    Aniya Stanford PERFORMANCE UPDATE:
    - Uses lazy model loading so startup stays lighter until embeddings are needed.
    """
    model = get_embedding_model()
    if model is None:
        return np.array([], dtype=float)

    dim = model.get_sentence_embedding_dimension()

    if not text or not str(text).strip():
        return np.zeros(dim, dtype=float)

    vec = model.encode(str(text), convert_to_numpy=True, normalize_embeddings=True)
    return vec.astype(float)


def _chunk_text(text: str, max_words: int = 220) -> List[str]:
    """
    Aniya Stanford:
    Split long text into smaller chunks before embedding.
    Helps keep section-level matching more stable for longer resume content.
    """
    words = (text or "").split()
    if not words:
        return []
    return [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]


def _embed_text(text: str, model: Optional[SentenceTransformer] = None) -> np.ndarray:
    """
    Aniya Stanford:
    Embed full text by chunking and averaging chunk vectors.

    PERFORMANCE UPDATE:
    - If no model is passed, load the shared model lazily.
    """
    if model is None:
        try:
            model = get_embedding_model()
        except Exception:
            model = None
        
    if model is None:
        return np.array([], dtype=float)

    dim = model.get_sentence_embedding_dimension()

    if not text or not str(text).strip():
        return np.zeros(dim, dtype=float)

    chunks = _chunk_text(str(text), max_words=220)
    if not chunks:
        return np.zeros(dim, dtype=float)

    vecs = model.encode(chunks, convert_to_numpy=True, normalize_embeddings=True)
    if isinstance(vecs, np.ndarray) and vecs.ndim == 1:
        return vecs.astype(float)

    return vecs.mean(axis=0).astype(float)


def _cosine_sim_np(a: np.ndarray, b: np.ndarray) -> float:
    """
    Shared numpy cosine similarity helper.
    """
    if a.size == 0 or b.size == 0:
        return 0.0

    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0

    return float(np.dot(a, b) / denom)