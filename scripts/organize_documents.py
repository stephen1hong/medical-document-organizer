"""Classify local documents and copy them into a browsable folder tree."""

import argparse
import csv
import json
import re
import shutil
import tempfile
from pathlib import Path, PureWindowsPath

if __package__:
    from .classify_keywords import classify
    from .parse_jats import parse_jats
else:
    from classify_keywords import classify
    from parse_jats import parse_jats

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
SUPPORTED = {".json", ".xml", ".txt", ".pdf"}
QUEUES = {"needs_review": "Needs review", "out_of_scope": "Out of scope"}


def load_folders(path: Path) -> dict[str, Path]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    by_id = {row["folder_id"]: row for row in rows}
    if not rows or len(rows) != len(by_id) or "" in by_id:
        raise ValueError("Taxonomy must contain unique, nonempty folder IDs.")

    folders = {}
    for folder_id in by_id:
        names = []
        seen = set()
        current = folder_id
        while current:
            if current in seen or current not in by_id:
                raise ValueError(f"Invalid taxonomy parent chain for {folder_id}.")
            seen.add(current)
            row = by_id[current]
            name = row["name"]
            if (
                not name or name in {".", ".."} or name.rstrip(" .") != name
                or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
                or PureWindowsPath(name).is_reserved()
            ):
                raise ValueError(f"Invalid folder name: {name!r}")
            names.append(name)
            current = row["parent_id"]
        if names[-1].casefold() in {queue.casefold() for queue in QUEUES.values()}:
            raise ValueError(f"Taxonomy conflicts with a review queue: {names[-1]}")
        folders[folder_id] = Path(*reversed(names))

    if len({path.as_posix().casefold() for path in folders.values()}) != len(folders):
        raise ValueError("Taxonomy contains duplicate folder paths.")
    return folders


def load_pdf(path: Path) -> dict:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        with path.open("rb") as source:
            reader = PdfReader(source)
            if reader.is_encrypted:
                raise ValueError(f"{path.name}: unlock the PDF before uploading.")
            metadata_title = (reader.metadata.title or "").strip() if reader.metadata else ""
            pages = [(i, page.extract_text().strip()) for i, page in enumerate(reader.pages, 1)]
    except (PyPdfError, NotImplementedError) as error:
        raise ValueError(f"{path.name}: the PDF could not be read.") from error

    pages = [(i, text) for i, text in pages if any(char.isalnum() for char in text)]
    if not pages:
        raise ValueError(f"{path.name}: no searchable text. Run OCR and upload the PDF again.")

    # If metadata lacks a title, use the top lines to accommodate wrapped titles.
    heading = " ".join(line.strip() for line in pages[0][1].splitlines()[:3] if line.strip())
    title = heading if metadata_title.casefold() in {"", "untitled", "untitled document"} else metadata_title
    return {
        "pmcid": path.stem,
        "title": title,
        "abstract": "",
        "paragraphs": [
            {"paragraph_id": f"{path.stem}:page{i:04d}", "section_path": [f"Page {i}"], "text": text}
            for i, text in pages
        ],
    }


def load_document(path: Path) -> dict:
    suffix = path.suffix.lower()
    if suffix == ".json":
        return json.loads(path.read_text(encoding="utf-8-sig"))
    if suffix == ".xml":
        return parse_jats(path)
    if suffix == ".pdf":
        return load_pdf(path)

    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
    text = text.strip()
    if not text:
        raise ValueError(f"{path.name} is empty.")
    title, _, body = text.partition("\n")
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", body) if part.strip()]
    return {
        "pmcid": path.stem,
        "title": title.strip(),
        "abstract": "",
        "paragraphs": [
            {"paragraph_id": f"{path.stem}:p{i:04d}", "section_path": [], "text": text}
            for i, text in enumerate(paragraphs, start=1)
        ],
    }


def organize(input_dir: Path, output: Path, taxonomy: Path, assignments: dict | None = None) -> list[dict]:
    folders = load_folders(taxonomy)
    assignments = {} if assignments is None else assignments
    if not isinstance(assignments, dict):
        raise ValueError("Review assignments must be an object mapping filenames to folder IDs.")
    sources = sorted(
        (p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED),
        key=lambda p: p.name.casefold(),
    )
    names = {p.name for p in sources}
    if not sources or len({name.casefold() for name in names}) != len(sources):
        raise ValueError("Provide supported input files with unique names.")
    if assignments.keys() - names:
        raise ValueError(f"Unknown review filenames: {', '.join(sorted(assignments.keys() - names))}")
    if output.exists() or output.is_symlink():
        raise ValueError(f"Output already exists. Choose a new output directory: {output}")

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".organize-", dir=output.parent) as temp:
        stage = Path(temp) / "archive"
        stage.mkdir()
        manifest = []
        for source in sources:
            doc = load_document(source)
            decision = classify(doc)
            status = decision["status"]
            folder = decision["primary_folder_id"]
            candidates = decision["candidate_folder_ids"]
            if not doc["title"].strip():
                raise ValueError(f"{source.name} has no title.")
            if len(set(candidates)) > 1:
                status, folder = "needs_review", None
            if source.name in assignments:
                if (status != "needs_review" or not isinstance(assignments[source.name], str)
                        or assignments[source.name] not in folders):
                    raise ValueError(f"Invalid review assignment for {source.name}.")
                status, folder = "filed", assignments[source.name]

            destination = folders[folder] if status == "filed" else Path(QUEUES[status])
            relative = destination / source.name
            path = stage / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, path)
            manifest.append({
                "source": source.name,
                "title": doc["title"],
                "status": status,
                "folder_id": folder,
                "relative_path": relative.as_posix(),
                "candidates": candidates,
                "user_confirmed": source.name in assignments,
                "evidence_ids": {
                    key: [item["paragraph_id"] for item in items]
                    for key, items in decision["evidence_by_folder"].items()
                },
            })
        (stage / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        stage.rename(output)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--taxonomy", type=Path, default=DATA_DIR / "taxonomy.csv")
    parser.add_argument("--review", type=Path, help="JSON mapping reviewed filenames to folder IDs")
    args = parser.parse_args()
    try:
        assignments = json.loads(args.review.read_text(encoding="utf-8-sig")) if args.review else None
        manifest = organize(args.input_dir, args.output_dir, args.taxonomy, assignments)
        print(f"Archived {len(manifest)} documents to {args.output_dir}")
        for status in ("filed", *QUEUES):
            print(f"{status}: {sum(row['status'] == status for row in manifest)}")
    except (ValueError, OSError) as error:
        parser.exit(1, f"Archive failed: {error}\n")


if __name__ == "__main__":
    main()
