import json
from pathlib import Path

from classify_keywords import classify

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"


def main() -> None:
    predictions = []

    for path in sorted((DATA_DIR / "processed").glob("PMC*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        predictions.append({
            "title": document["title"],
            **classify(document),
        })

    if not predictions:
        raise SystemExit("No processed article JSON files found.")

    output_path = DATA_DIR / "predictions.json"
    output_path.write_text(
        json.dumps(predictions, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Saved {output_path} with {len(predictions)} predictions")


if __name__ == "__main__":
    main()