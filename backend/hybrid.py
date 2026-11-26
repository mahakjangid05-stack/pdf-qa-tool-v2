
import re
from pathlib import Path

import chromadb
from rank_bm25 import BM25Okapi

CHROMA_PATH = str(Path(__file__).resolve().parent.parent / "chroma_data")
_col = None


def _get_col():
    global _col
    if _col is None:
        client = chromadb.PersistentClient(path=CHROMA_PATH)
        _col = client.get_or_create_collection(
            name="hybrid_chunks", metadata={"hnsw:space": "cosine"}
        )
    return _col


def _tokenize(text):
    return re.findall(r"\w+", text.lower())


def _ensure_indexed(doc_id, chunks):
    col = _get_col()
    have = col.get(where={"doc_id": doc_id}, include=[])["ids"]
    if len(have) == len(chunks):
        return
    if have:
        col.delete(ids=have)
    indexed = list(enumerate(chunks))
    for s in range(0, len(indexed), 100):
        part = indexed[s:s + 100]
        col.add(
            ids=[f"{doc_id}_c{i}" for i, _ in part],
            documents=[c["text"] for _, c in part],
            metadatas=[{"doc_id": doc_id, "idx": i, "page": int(c.get("page", 0))} for i, c in part],
        )


def hybrid_search(question, doc_id, chunks, top_k=5, pool=15, rrf_k=60):
    if not chunks:
        return []

    bm25 = BM25Okapi([_tokenize(c["text"]) for c in chunks])
    scores = bm25.get_scores(_tokenize(question))
    order = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)[:pool]
    bm25_rank = [i for i in order if scores[i] > 0]
    vec_rank = []
    try:
        _ensure_indexed(doc_id, chunks)
        res = _get_col().query(
            query_texts=[question],
            n_results=min(pool, len(chunks)),
            where={"doc_id": doc_id},
        )

        vec_rank = [m["idx"] for m in res["metadatas"][0]]
    except Exception as e:
        print("[hybrid] vector search failed, using BM25 only:", e)

    fused = {}
    for ranking in (bm25_rank, vec_rank):
        for pos, idx in enumerate(ranking):
            fused[idx] = fused.get(idx, 0) + 1 / (rrf_k + pos + 1)

    top = sorted(fused, key=fused.get, reverse=True)[:top_k]
    return [chunks[i] for i in top] if top else chunks[:top_k]
