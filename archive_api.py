"""Upload and download interface for the local archive organizer."""

import base64
import io
import json
import re
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path, PureWindowsPath
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError

from scripts.organize_documents import DATA_DIR, SUPPORTED, load_folders, organize

router = APIRouter(prefix="/archive")
TAXONOMY = DATA_DIR / "taxonomy.csv"
MAX_FILES = 20
MAX_FILE_BYTES = 1024 * 1024
MAX_PDF_BYTES = 5 * MAX_FILE_BYTES
MAX_REQUEST_BYTES = 8 * 1024 * 1024


class Upload(BaseModel):
    name: str
    content: str


class Batch(BaseModel):
    files: list[Upload]
    assignments: dict[str, str] = Field(default_factory=dict)


@router.get("", include_in_schema=False)
def page():
    return FileResponse(Path(__file__).with_name("archive_demo.html"))


@router.get("/folders")
def folders():
    return {key: path.as_posix() for key, path in load_folders(TAXONOMY).items()}


def process(batch: Batch, download: bool):
    if not 1 <= len(batch.files) <= MAX_FILES:
        raise ValueError(f"Choose between 1 and {MAX_FILES} files.")

    with tempfile.TemporaryDirectory(prefix="archive-demo-") as work:
        root = Path(work)
        inputs = root / "inputs"
        inputs.mkdir()
        output = root / "Medical Documents"
        names = set()
        for upload in batch.files:
            name = upload.name
            if (
                not name or len(name) > 180 or name.rstrip(" .") != name
                or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
                or PureWindowsPath(name).is_reserved() or Path(name).suffix.lower() not in SUPPORTED
            ):
                raise ValueError("Use valid, plain filenames ending in PDF, TXT, XML, or JSON.")
            if name.casefold() in names:
                raise ValueError(f"Duplicate filename: {name}")
            names.add(name.casefold())
            data = base64.b64decode(upload.content, validate=True)
            suffix = Path(name).suffix.lower()
            limit = MAX_PDF_BYTES if suffix == ".pdf" else MAX_FILE_BYTES
            if not data or len(data) > limit:
                raise ValueError(f"{name} must be nonempty and at most {limit // MAX_FILE_BYTES} MiB.")
            if suffix == ".xml":
                # This upload format is restricted to plain UTF-8 JATS without DTDs.
                xml = data.decode("utf-8-sig")
                if "\x00" in xml or re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", xml, re.I):
                    raise ValueError(f"{name} contains unsupported XML declarations.")
            (inputs / name).write_bytes(data)

        manifest = organize(inputs, output, TAXONOMY, batch.assignments)
        if not download:
            return JSONResponse(manifest, headers={"Cache-Control": "no-store"})

        bundle = io.BytesIO()
        with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as archive:
            for path in sorted(output.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(root).as_posix())
        return Response(
            bundle.getvalue(), media_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="medical-documents.zip"',
                "Cache-Control": "no-store",
            },
        )


@router.post("/organize")
async def organize_uploads(request: Request, download: bool = False):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_REQUEST_BYTES:
            raise HTTPException(413, "Batch is too large. Select fewer files.")
        body.extend(chunk)
    try:
        batch = Batch.model_validate_json(body)
    except ValidationError as error:
        raise HTTPException(422, "Invalid upload request.") from error
    try:
        return await run_in_threadpool(process, batch, download)
    except (ValueError, ET.ParseError) as error:
        raise HTTPException(400, str(error)) from error
    except (KeyError, TypeError, AttributeError, RecursionError) as error:
        raise HTTPException(400, "A file or review assignment could not be processed. Check the format and try again.") from error
