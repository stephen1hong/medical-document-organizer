import csv
import hashlib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
MANIFEST_PATH = PROJECT_ROOT / "data" / "manifest.csv"


def build_manifest() -> int:
    xml_paths = sorted(RAW_DIR.glob("PMC*.xml"))
    if not xml_paths:
        raise FileNotFoundError(f"No article XML files found in {RAW_DIR}")

    rows = []
    for xml_path in xml_paths:
        pmcid = xml_path.stem
        content = xml_path.read_bytes()

        rows.append({
            "pmcid": pmcid,
            "source_url": (
                "https://www.ebi.ac.uk/europepmc/webservices/rest/"
                f"{pmcid}/fullTextXML"
            ),
            "local_path": xml_path.relative_to(PROJECT_ROOT).as_posix(),
            "byte_count": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        })

    with MANIFEST_PATH.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    return len(rows)


if __name__ == "__main__":
    count = build_manifest()
    print(f"Saved {MANIFEST_PATH} with {count} articles")