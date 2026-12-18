import asyncio
import hashlib
import io
import json
import os
import re
import secrets
import time
import uuid
from pathlib import Path
from typing import Dict, List
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env", override=False)
from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from google import genai
from google.genai import types
from pydantic import BaseModel
from PyPDF2 import PdfReader
app = FastAPI(title="PDF Q&A Tool v2")

RETRIEVAL_MODE = os.getenv("RETRIEVAL_MODE", "keyword").strip().lower()
if RETRIEVAL_MODE not in ("keyword", "hybrid"):
    raise ValueError(f"Invalid RETRIEVAL_MODE: {RETRIEVAL_MODE}")
print("RETRIEVAL_MODE:", RETRIEVAL_MODE)
def verify_key(x_api_key: str = Header(None)):
    expected = os.getenv("APP_API_KEY")
    if not expected or not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


# ---------- Config ----------
API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_QA_MODEL", "gemini-3.5-flash-lite")
client = genai.Client(
    api_key=API_KEY,
    http_options=types.HttpOptions(
        timeout=20000,
        retry_options=types.HttpRetryOptions(attempts=1),
    ),
) if API_KEY else None
MOCK_MODE = client is None
print("MOCK MODE:", MOCK_MODE, "| GEMINI_API_KEY found:", bool(API_KEY), "| MODEL:", MODEL)



DATA_FILE = Path("data.json")
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
TOP_K = 5

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "of", "in", "on", "to", "and",
    "or", "for", "with", "what", "who", "how", "why", "when", "where", "this",
    "that", "it", "about", "me", "tell", "please", "does", "do", "document",
}

# ---------- Storage ----------
documents: Dict[str, dict] = {}
history: Dict[str, List[dict]] = {}


def save_data() -> None:
    DATA_FILE.write_text(
        json.dumps({"documents": documents, "history": history}, ensure_ascii=False),
        encoding="utf-8",
    )


def load_data() -> None:
    if DATA_FILE.exists():
        try:
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            documents.update(data.get("documents", {}))
            history.update(data.get("history", {}))
        except (json.JSONDecodeError, OSError):
            pass


load_data()


# ---------- Helpers ----------
def chunk_pages(pages: List[str]) -> List[dict]:
    chunks = []
    step = CHUNK_SIZE - CHUNK_OVERLAP
    for page_no, text in enumerate(pages, start=1):
        text = re.sub(r"\s+", " ", text).strip()
        for start in range(0, len(text), step):
            piece = text[start:start + CHUNK_SIZE]
            if piece.strip():
                chunks.append({"page": page_no, "text": piece})
    return chunks


def extract_pdf_chunks(raw: bytes):
    reader = PdfReader(io.BytesIO(raw))
    pages = [(page.extract_text() or "") for page in reader.pages]
    return pages, chunk_pages(pages)


def keyword_search(question: str, chunks: List[dict]) -> List[dict]:
    words = [w for w in re.findall(r"\w+", question.lower()) if w not in STOPWORDS]
    scored = []
    for chunk in chunks:
        text = chunk["text"].lower()
        score = sum(text.count(w) for w in words)
        if score > 0:
            scored.append((score, chunk))
    scored.sort(key=lambda x: x[0], reverse=True)
    top = [c for _, c in scored[:TOP_K]]
    if top:
        return top
    return chunks[:TOP_K]


def relevant_passage(question: str, chunks: List[dict]):
    words = set(re.findall(r"\w+", question.lower())) - STOPWORDS
    if not words:
        return None
    ranked = [
        (len(words & set(re.findall(r"\w+", chunk["text"].lower()))), chunk)
        for chunk in chunks
    ]
    if not ranked:
        return None
    score, chunk = max(ranked, key=lambda item: item[0])
    return chunk if score > 0 else None

async def ask_llm(question: str, context: str) -> str:
    if MOCK_MODE:
        return "[MOCK MODE - no API key set] Most relevant text found:\n\n" + context[:500]

    prompt = f"Context:\n{context}\n\nQuestion: {question}"
    config = types.GenerateContentConfig(
        system_instruction=(
            "You answer questions using ONLY the provided document context. "
            "If the answer is not in the context, say so clearly. " "After each fact, cite its source page as [Page N], using the [Page N] labels in the context. "
            "Reply in the same language as the question."
        ),
        max_output_tokens=450,
    )

    # Bound each user request to one Gemini call; repeated retries across
    # models can make a slow or unavailable provider hold the client for minutes.
    resp = await asyncio.wait_for(
        client.aio.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=config,
        ),
        timeout=12,
    )

    if not resp.text:
        raise ValueError("Empty response from Gemini (maybe blocked)")
    return resp.text

# ---------- Models ----------
class QuestionRequest(BaseModel):
    doc_id: str
    question: str


# ---------- Endpoints ----------
@app.get("/")
def root():
    return FileResponse(Path(__file__).parent / "frontend" / "index.html")


@app.get("/status/")
def status():
    return {"status": "ok", "mock_mode": MOCK_MODE, "documents": len(documents)}


@app.get("/documents/", dependencies=[Depends(verify_key)])
def list_documents():
    return [
        {
            "doc_id": doc_id,
            "filename": d["filename"],
            "pages": d["pages"],
            "chunks": len(d["chunks"]),
        }
        for doc_id, d in documents.items()
    ]


@app.get("/history/{doc_id}", dependencies=[Depends(verify_key)])
def get_history(doc_id: str):
    if doc_id not in documents:
        raise HTTPException(status_code=404, detail="doc_id not found")
    return history.get(doc_id, [])


@app.post("/upload-pdf/", dependencies=[Depends(verify_key)])
async def upload_pdf(file: UploadFile = File(...)):
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only .pdf files are allowed")
    started = time.perf_counter()
    raw = await file.read()
    print(f"[timing] upload read: {time.perf_counter() - started:.2f}s; bytes={len(raw)}")
    file_hash = hashlib.sha256(raw).hexdigest()
    for existing_id, existing in documents.items():
        if existing.get("file_hash") == file_hash:
            return {
                "doc_id": existing_id,
                "filename": existing["filename"],
                "pages": existing["pages"],
                "chunks": len(existing["chunks"]),
                "duplicate": True,
            }

    try:
        started = time.perf_counter()
        pages, chunks = await run_in_threadpool(extract_pdf_chunks, raw)
        print(f"[timing] PDF extract/chunk: {time.perf_counter() - started:.2f}s; pages={len(pages)}; chunks={len(chunks)}")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not read PDF: {e}")

    if not chunks:
        raise HTTPException(
            status_code=400,
            detail="No text found. The PDF may be scanned images (needs OCR).",
        )
    doc_id = uuid.uuid4().hex
    documents[doc_id] = {
        "filename": os.path.basename(file.filename),
        "pages": len(pages),
        "chunks": chunks,
        "file_hash": file_hash,
    }
    history[doc_id] = []
    started = time.perf_counter()
    save_data()
    print(f"[timing] upload save: {time.perf_counter() - started:.2f}s")

    return {
        "doc_id": doc_id,
        "filename": documents[doc_id]["filename"],
        "pages": len(pages),
        "chunks": len(chunks),
        "chars_extracted": sum(len(p) for p in pages),
    }

@app.post("/ask/", dependencies=[Depends(verify_key)])
async def ask(req: QuestionRequest):
    doc = documents.get(req.doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="doc_id not found. Upload the PDF first.")

    search_started = time.perf_counter()
    if RETRIEVAL_MODE == "hybrid":
        from backend.hybrid import hybrid_search

        matched = await run_in_threadpool(
            hybrid_search, req.question, req.doc_id, doc["chunks"], top_k=TOP_K
        )
    else:
        matched = keyword_search(req.question, doc["chunks"])
    print(f"[timing] search ({RETRIEVAL_MODE}): {time.perf_counter() - search_started:.2f}s")
    context = "\n\n".join(f"[Page {c['page']}] {c['text']}" for c in matched)

    llm_started = time.perf_counter()
    try:
        answer = await ask_llm(req.question, context)
        print(f"[timing] Gemini: {time.perf_counter() - llm_started:.2f}s")
    except Exception as e:
        print(f"[timing] Gemini failed after {time.perf_counter() - llm_started:.2f}s: {type(e).__name__}")
        try:
            llm_status = int(getattr(e, "code", None) or getattr(e, "status_code", None))
        except (TypeError, ValueError):
            llm_status = None
        print(f"[timing] Gemini error status: {llm_status}; type={type(e).__name__}")
        error_name = type(e).__name__.lower()
        temporary_failure = (
            llm_status in {429, 500, 502, 503, 504}
            or "timeout" in error_name
            or "connection" in error_name
        )
        if temporary_failure:
            passage = relevant_passage(req.question, matched)
            if passage:
                answer = (
                    "Gemini is temporarily unavailable. Here is a relevant passage "
                    f"from your PDF [Page {passage['page']}]:\n\n{passage['text']}"
                )
                matched = [passage]
            else:
                raise HTTPException(
                    status_code=503,
                    detail="The assistant is temporarily unavailable. Please try again shortly.",
                    headers={"Retry-After": "5"},
                ) from e
        else:
            raise HTTPException(
                status_code=502,
                detail="I couldn't generate an answer right now. Please try again shortly.",
            ) from e

    history.setdefault(req.doc_id, []).append({"question": req.question, "answer": answer})
    started = time.perf_counter()
    save_data()
    print(f"[timing] answer save: {time.perf_counter() - started:.2f}s")

    return {
        "doc_id": req.doc_id,
        "question": req.question,
        "answer": answer,
        "sources": [{"page": c["page"], "preview": c["text"][:150]} for c in matched],
    }
