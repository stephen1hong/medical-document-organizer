import re
import csv
import json
from pathlib import Path
import argparse

KEYWORDS = {
    "heart_failure": ("heart failure", "HFpEF", "HFrEF"),
    "type_2_diabetes": ("type 2 diabetes", "T2D", "T2DM"),
    "ckd": ("chronic kidney disease", "CKD"),
    "type_1_diabetes": ("type 1 diabetes", "type-1 diabetes", "T1D", "T1DM"),
    "diabetes": ("diabetes",),
}


def matched_folders(text: str) -> list[str]:
    matches = [
        folder_id
        for folder_id, terms in KEYWORDS.items()
        if any(
            re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE)
            for term in terms
        )
    ]

    diabetes_subtypes = {"type_1_diabetes", "type_2_diabetes"}
    if "diabetes" in matches and diabetes_subtypes.intersection(matches):
        matches.remove("diabetes")

    return matches

PURPOSE_PATTERN = re.compile(
    r"\b(?:we (?:therefore )?(?:aimed|conducted|evaluated|investigated)|"
    r"the aims? of|primary objectives?|primary outcomes?|"
    r"our objective was|this (?:study|article|review) aims? to|"
    r"this review article|the focus of this review|in this consensus report|"
    r"the (?:PICO|PECO)(?:\s*\([^)]*\))?\s+(?:framework|format))\b",
    re.IGNORECASE,
)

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
            and re.search(r"\b(?:HF|HHF)\b", text) is not None
        )

        if keyword_match or hf_abbreviation:
            evidence.append({
                "paragraph_id": paragraph["paragraph_id"],
                "section_path": paragraph["section_path"],
                "text": paragraph["text"],
            })

    evidence.sort(
        key=lambda item: PURPOSE_PATTERN.search(item["text"]) is not None,
        reverse=True,
    )
    return evidence[:limit]

HF_OUTCOME_IN_TITLE = re.compile(
    r"\brisk of (?:incident )?heart failure(?: hospitalization)?\b",
    re.IGNORECASE,
)

CKD_PREVALENCE_IN_TITLE = re.compile(
    r"\bprevalence of (?:chronic kidney disease|CKD)\b",
    re.IGNORECASE,
)

OBJECTIVE_SENTENCE = re.compile(
    r"\b(?:we (?:aimed|sought) to|"
    r"the aims? of (?:this|the) [^.]+? (?:was|were) to|"
    r"(?:this|the present) (?:study|analysis|review) "
    r"(?:aims? to|aimed to|investigated))\b[^.]*",
    re.IGNORECASE,
)

HF_FOCUS = re.compile(
    r"\b(?:incident|new[- ]onset) (?:heart failure|HF)\b"
    r"|\bmortality in (?:patients|people|adults) with (?:heart failure|HF)\b",
    re.IGNORECASE,
)

CKD_FOCUS = re.compile(
    r"\b(?:prevalence|progression) of (?:newly recognized )?"
    r"(?:CKD|chronic kidney disease)\b"
    r"|\b(?:CKD|chronic kidney disease) progression\b",
    re.IGNORECASE,
)

GLYCEMIC_FOCUS = re.compile(
    r"\b(?:glyc(?:emic|aemic) (?:outcomes?|control)|"
    r"identification of hypoglyc(?:emia|aemia))\b",
    re.IGNORECASE,
)

def resolve_primary_folder(
    document: dict, candidates: list[str]
) -> tuple[str | None, str | None]:
    """Use study objectives to resolve supported cross-topic filing cases."""
    candidate_set = set(candidates)
    resolve_ckd_vs_diabetes = candidate_set == {"ckd", "type_2_diabetes"}

    resolve_heart_failure = (
        "heart_failure" in candidate_set
        and bool(candidate_set & {"diabetes", "type_2_diabetes"})
    )

    if not (resolve_ckd_vs_diabetes or resolve_heart_failure):
        return None, None

    support = {}

    for paragraph in document["paragraphs"]:
        paragraph_id = paragraph["paragraph_id"]

        for match in OBJECTIVE_SENTENCE.finditer(paragraph["text"]):
            objective = match.group()

            if resolve_ckd_vs_diabetes:
                if CKD_FOCUS.search(objective):
                    support.setdefault("ckd", paragraph_id)

                if (
                    GLYCEMIC_FOCUS.search(objective)
                    and "type_2_diabetes" in matched_folders(objective)
                ):
                    support.setdefault("type_2_diabetes", paragraph_id)

            if resolve_heart_failure and HF_FOCUS.search(objective):
                support.setdefault("heart_failure", paragraph_id)

    if len(support) == 1:
        return next(iter(support.items()))

    return None, None

CKM_IN_TITLE = re.compile(
    r"\b(?:cardiovascular[\s\-–—]+kidney[\s\-–—]+metabolic"
    r"\s+syndrome|CKM\s+syndrome)\b",
    re.IGNORECASE,
)

HF_COMORBIDITIES_IN_TITLE = re.compile(
    r"^heart failure and (?:its )?comorbidities\b",
    re.IGNORECASE,
)

def classify(document: dict) -> dict:
    title = document["title"]
    candidates = matched_folders(title)
    primary_folder_id = None
    decision_evidence_id = None

    #if len(candidates) == 1:
    if CKM_IN_TITLE.search(title):
        opening_text = " ".join(
            paragraph["text"] for paragraph in document["paragraphs"][:6]
        )
        additional_candidates = matched_folders(
            f"{document.get('abstract', '')} {opening_text}"
        )
        candidates = list(dict.fromkeys(candidates + additional_candidates))
        status = "needs_review"
    elif len(candidates) == 1:
        status = "filed"
        primary_folder_id = candidates[0]
    elif candidates:
        if "heart_failure" in candidates and HF_OUTCOME_IN_TITLE.search(title):
            status = "filed"
            primary_folder_id = "heart_failure"
        elif "ckd" in candidates and CKD_PREVALENCE_IN_TITLE.search(title):
            status = "filed"
            primary_folder_id = "ckd"
        elif (
            "heart_failure" in candidates
            and HF_COMORBIDITIES_IN_TITLE.search(title)
        ):
            status = "filed"
            primary_folder_id = "heart_failure"
        else:
            primary_folder_id, decision_evidence_id = resolve_primary_folder(
                document, candidates
            )
            status = "filed" if primary_folder_id else "needs_review"
    else:
        status = "out_of_scope"

    evidence_by_folder = {
    folder_id: retrieve_evidence(document, folder_id)
    for folder_id in candidates
    }

    if primary_folder_id and decision_evidence_id:
        decision_paragraph = next(
            paragraph
            for paragraph in document["paragraphs"]
            if paragraph["paragraph_id"] == decision_evidence_id
        )
        other_evidence = [
            item
            for item in evidence_by_folder[primary_folder_id]
            if item["paragraph_id"] != decision_evidence_id
        ]
        evidence_by_folder[primary_folder_id] = [
            decision_paragraph,
            *other_evidence[:2],
        ]

    return {
        "pmcid": document["pmcid"],
        "status": status,
        "primary_folder_id": primary_folder_id,
        "candidate_folder_ids": candidates,
        "evidence_by_folder": evidence_by_folder,
        "decision_evidence_paragraph_id": decision_evidence_id,
    }

def main() -> None:
    data_dir = Path(__file__).resolve().parents[1] / "data"

    parser = argparse.ArgumentParser(description="Evaluate the keyword classifier.")
    parser.add_argument(
        "--labels-file",
        type=Path,
        default=data_dir / "labels.csv",
        help="CSV containing expected filing decisions and evidence IDs.",
    )
    args = parser.parse_args()

    print(f"Evaluating labels from: {args.labels_file.resolve()}")

    passed = 0
    total = 0
    evidence_hits = 0
    evidence_total = 0
    primary_evidence_hits = 0
    primary_evidence_total = 0

    with args.labels_file.open(encoding="utf-8-sig", newline="") as labels_file:
        # Evaluation loop: one iteration per labeled paper.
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

            # Add these lines here.
            if prediction["decision_evidence_paragraph_id"]:
                print(
                    "  Filing decision evidence: "
                    f"{prediction['decision_evidence_paragraph_id']}"
                )

            evidence_by_folder = prediction["evidence_by_folder"]
            for folder_id, evidence in evidence_by_folder.items():
                ids = ", ".join(item["paragraph_id"] for item in evidence) or "-"
                print(f"  {folder_id}: {ids}")

            gold_id = row["evidence_paragraph_id"].strip()

            # Existing check: is the annotated paragraph in any candidate folder?
            if row["status"] in {"filed", "needs_review"}:
                evidence_total += 1
                evidence_hit = any(
                    item["paragraph_id"] == gold_id
                    for evidence in evidence_by_folder.values()
                    for item in evidence
                )
                evidence_hits += int(evidence_hit)
                outcome = "HIT" if evidence_hit else "MISS"
                print(f"  Annotated evidence: {outcome} ({gold_id})")

            # New check: was the paper filed correctly with evidence in that folder?
            if row["status"] == "filed":
                primary_evidence_total += 1
                expected_folder = row["primary_folder_id"]
                primary_evidence = evidence_by_folder.get(expected_folder, [])
                primary_hit = matches and any(
                    item["paragraph_id"] == gold_id for item in primary_evidence
                )
                primary_evidence_hits += int(primary_hit)
                outcome = "HIT" if primary_hit else "MISS"
                print(f"  Primary-folder evidence: {outcome} ({gold_id})")

    print(f"\nPassed {passed}/{total} smoke tests")
    print(f"Evidence hits at top 3 per folder: {evidence_hits}/{evidence_total}")
    print(
        "Correct filing with primary-folder evidence: "
        f"{primary_evidence_hits}/{primary_evidence_total}"
    )


if __name__ == "__main__":
    main()
