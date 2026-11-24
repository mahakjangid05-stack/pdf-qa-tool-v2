import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

# .env project root mein hai, ye file evaluation/ folder mein hai
load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=True)

BASE_URL = "http://127.0.0.1:8000"
DOC_ID = "PASTE_DOC_ID_HERE"  # Swagger ke /documents/ se copy karke yahan daal
HEADERS = {"X-API-Key": os.getenv("APP_API_KEY", "")}

# (sawaal, answer mein in words mein se koi ek hona chahiye - lowercase mein)
# Apne PDF ke content ke hisaab se badal le.
TESTS = [
    ("Who is Alphonse Daudet?", ["french", "author", "writer", "novelist"]),
    ("Who is the teacher in the story?", ["hamel"]),
    ("What is the name of the boy who goes to school late?", ["franz"]),
    ("Which region is the story set in?", ["alsace"]),
    ("Which city did the order to teach only German come from?", ["berlin"]),
    ("What did M. Hamel write on the blackboard at the end?", ["vive la france"]),
]


def main():
    if DOC_ID == "PASTE_DOC_ID_HERE":
        print("Pehle DOC_ID set kar (Swagger ke /documents/ se copy kar).")
        return
    if not HEADERS["X-API-Key"]:
        print("APP_API_KEY .env mein nahi mila.")
        return

    # Server ka status dikhao, isse pata chalega mock mode on hai ya nahi
    try:
        status = requests.get(f"{BASE_URL}/status/", headers=HEADERS, timeout=10)
        print("STATUS:", status.status_code, status.text[:300])
    except requests.exceptions.ConnectionError:
        print("Server nahi chal raha. Pehle uvicorn chala.")
        return

    passed = 0
    for i, (question, expected) in enumerate(TESTS, start=1):
        try:
            r = requests.post(
                f"{BASE_URL}/ask/",
                headers=HEADERS,
                json={"doc_id": DOC_ID, "question": question},
                timeout=60,
            )
        except requests.exceptions.RequestException as e:
            print(f"{i}. ERROR: {e}")
            continue

        if r.status_code != 200:
            print(f"{i}. FAIL (HTTP {r.status_code}): {r.text[:200]}")
        else:
            data = r.json()
            answer = data["answer"].lower()
            pages = [s["page"] for s in data["sources"]]
            ok = any(word in answer for word in expected)
            passed += ok
            print(f"{i}. {'PASS' if ok else 'FAIL'} | {question} | pages: {pages}")
            if not ok:
                print(f"   answer: {data['answer'][:200]}")

        time.sleep(3)  # Gemini 503 se bachne ke liye

    print(f"\nScore: {passed}/{len(TESTS)}")


if __name__ == "__main__":
    main()


    