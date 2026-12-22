# PDF Q&A API (v2)

**Live demo:** [Open the PDF Q&A app](https://pdf-qa-tool-v2.onrender.com/)

Upload a PDF and ask questions about it. Answers are generated from the document's own content using RAG + Gemini.

## Features
- PDF upload with text extraction and chunking
- Retrieval using ChromaDB
- Answers from the Anthropic Gemini API
- SQLite chat history per document
- Duplicate upload detection
- X-API-Key authentication
- Mock mode (runs without an API key, for testing)
- Automated tests with pytest

## Tech Stack
Python, FastAPI, ChromaDB, SQLite, PyPDF2, Gemini API, pytest

## Setup
```bash
git clone https://github.com/mahakjangid05-stack/pdf-qa-tool-v2.git
cd pdf-qa-tool-v2
pip install -r requirements.txt
```

Create a `.env` file:
```
ANTHROPIC_API_KEY=your_key_here
API_KEY=your_api_key_here   # <- apne code ke hisaab se naam likho
```

Run:
```bash
uvicorn main:app --reload
```

Docs: http://127.0.0.1:8000/docs

## Endpoints
| Method | Endpoint | Description |
|---|---|---|
| GET | /status/ | Server status and mode |
| GET | /documents/ | List uploaded documents |
| GET | /history/{doc_id} | Chat history of a document |
| POST | /upload-pdf/ | Upload a PDF |
| POST | /ask/ | Ask a question about a document |

## Example
(yahan `/ask/` ka ek real request aur response paste karo)

## Tests
```bash
pytest -v
```

## Demo
Live app: [https://pdf-qa-tool-v2.onrender.com/](https://pdf-qa-tool-v2.onrender.com/)

## Evaluation
Tested with 6 questions on the "The Last Lesson" PDF using evaluation/run_eval.py.
Score: 6/6 questions answered correctly.
To run: start the server, set DOC_ID in evaluation/run_eval.py, then run `python evaluation/run_eval.py`
## Project Demo

[▶ Watch PDF Q&A Tool v2 Demo](https://youtu.be/zPnN4GUSuGM)
