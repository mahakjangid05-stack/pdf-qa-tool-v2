# PDF Q&A frontend and Render setup

The `frontend/index.html` page talks to the FastAPI service on the same origin. It asks the user for the app API key and keeps it only in the current tab; do not put `APP_API_KEY` or `GEMINI_API_KEY` in frontend JavaScript.

## Render setup

1. Add `frontend/index.html`, the root-page `FileResponse` change, and `render.yaml` to the project repository.
2. Connect the repository to Render and create the web service from the blueprint.
3. In the service's Environment settings, set `GEMINI_API_KEY` to the Gemini secret and set a private, random `APP_API_KEY`. Do not put either value in Git.
4. Open the resulting `onrender.com` URL, enter the app key, upload a PDF, and ask a question.

The blueprint uses Render's free plan. It has no persistent disk, so uploaded PDFs, chat history, and the Chroma index can be lost when the service restarts or redeploys. Long-term use needs persistent storage and a paid service plan, or a database/object-storage migration. The app's current in-memory document map also does not support multiple worker processes.
