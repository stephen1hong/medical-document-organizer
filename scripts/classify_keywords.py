import re
import csv
import json
from pathlib import Path

KEYWORDS = {
    "heart_failure": ("heart failure", "HFpEF", "HFrEF"),
    "type_2_diabetes": ("type 2 diabetes", "T2D", "T2DM"),
    "ckd": ("chronic kidney disease", "CKD"),
}


def matched_folders(text: str) -> list[str]:
    return [
        folder_id
        for folder_id, terms in KEYWORDS.items()
        if any(
            re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE)
            for term in terms
        )
    ]

def retrieve_evidence(
    document: dict, folder_id: str, limit: int = 3
) -> list[dict]:
    excluded_sections = {
        "extended data",
        "supplementary information",
        "associated data",
        "data availability statement",
        "references",
    }

    evidence = []
    for paragraph in document["paragraphs"]:
        headings = {heading.casefold() for heading in paragraph["section_path"]}
        if headings & excluded_sections:
            continue

        text = paragraph["text"]
        keyword_match = folder_id in matched_folders(text)
        hf_abbreviation = (
            folder_id == "heart_failure"
            and re.search(r"\bHF\b", text) is not None
        )

        if keyword_match or hf_abbreviation:
            evidence.append({
                "paragraph_id": paragraph["paragraph_id"],
                "section_path": paragraph["section_path"],
                "text": paragraph["text"],
            })
            if len(evidence) == limit:
                break

    return evidence

def classify(document: dict) -> dict:
    candidates = matched_folders(document["title"])

    if len(candidates) == 1:
        status = "filed"
        primary_folder_id = candidates[0]
    elif candidates:
        status = "needs_review"
        primary_folder_id = None
    else:
        status = "out_of_scope"
        primary_folder_id = None

    return {
        "pmcid": document["pmcid"],
        "status": status,
        "primary_folder_id": primary_folder_id,
        "candidate_folder_ids": candidates,
        "evidence_by_folder": {
            folder_id: retrieve_evidence(document, folder_id)
            for folder_id in candidates
        },
    }

if __name__ == "__main__":
    data_dir = Path(__file__).resolve().parents[1] / "data"
    passed = 0
    total = 0
    evidence_hits = 0
    evidence_total = 0

    with (data_dir / "labels.csv").open(
        encoding="utf-8-sig", newline=""
    ) as labels_file:
        for row in csv.DictReader(labels_file):
            pmcid = row["pmcid"]
            document_path = data_dir / "processed" / f"{pmcid}.json"
            document = json.loads(document_path.read_text(encoding="utf-8"))

            prediction = classify(document)

            expected = (row["status"], row["primary_folder_id"] or None)
            actual = (prediction["status"], prediction["primary_folder_id"])
            matches = actual == expected

            total += 1
            passed += int(matches)

            result = "PASS" if matches else "FAIL"
            candidates = ", ".join(prediction["candidate_folder_ids"]) or "-"
            print(
                f"{pmcid} | {result} | expected={expected} | "
                f"predicted={actual} | candidates={candidates}"
            )
            for folder_id, evidence in prediction["evidence_by_folder"].items():
                ids = ", ".join(item["paragraph_id"] for item in evidence) or "-"
                print(f"  {folder_id}: {ids}")

            if row["status"] in {"filed", "needs_review"}:
                gold_id = row["evidence_paragraph_id"].strip()
                retrieved_ids = {
                    item["paragraph_id"]
                    for items in prediction["evidence_by_folder"].values()
                    for item in items
                }

                evidence_total += 1
                evidence_hit = gold_id in retrieved_ids
                evidence_hits += int(evidence_hit)
                print(f"  Annotated evidence: {'HIT' if evidence_hit else 'MISS'} ({gold_id})")


    print(f"\nPassed {passed}/{total} smoke tests")
    print(f"Evidence hits at top 3 per folder: {evidence_hits}/{evidence_total}")
