import json
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from scripts.classify_keywords import classify
from fastapi.responses import FileResponse

from archive_api import router as archive_router

app = FastAPI(title="Medical Document Organizer")
app.include_router(archive_router)
PROCESSED_DIR = Path(__file__).resolve().parent / "data" / "processed"


@app.get("/api/classify/{pmcid}")
def classify_paper(pmcid: str) -> dict:
    pmcid = pmcid.upper()
    if not re.fullmatch(r"PMC[0-9]+", pmcid):
        raise HTTPException(status_code=400, detail="Enter a valid PMCID.")

    path = PROCESSED_DIR / f"{pmcid}.json"
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404, detail="This paper is not in the demo corpus."
        ) from exc

    return {"title": document["title"], **classify(document)}

@app.get("/", include_in_schema=False)
def demo_page():
    page = Path(__file__).resolve().parent / "demo" / "index.html"
    return FileResponse(page)