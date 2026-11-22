import os
from pathlib import Path
import pytest
from dotenv import load_dotenv

load_dotenv()

@pytest.fixture
def headers():
    return {"X-API-Key": os.getenv("APP_API_KEY", "")}

@pytest.fixture
def sample_pdf():
    content = (Path(__file__).parent / "sample.pdf").read_bytes()
    return {"file": ("sample.pdf", content, "application/pdf")}
