import csv
import json
from collections import defaultdict
from html import escape
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"


def load_demo_data():
    with (DATA_DIR / "taxonomy.csv").open(
        encoding="utf-8-sig", newline=""
    ) as file:
        folders = list(csv.DictReader(file))

    predictions = json.loads(
        (DATA_DIR / "predictions.json").read_text(encoding="utf-8")
    )

    children = defaultdict(list)
    folder_names = {}
    for folder in folders:
        children[folder["parent_id"]].append(folder)
        folder_names[folder["folder_id"]] = folder["name"]

    filed = defaultdict(list)
    queues = {"needs_review": [], "out_of_scope": []}

    for paper in predictions:
        if paper["status"] == "filed":
            folder_id = paper["primary_folder_id"]
            if folder_id not in folder_names:
                raise ValueError(
                    f"{paper['pmcid']}: unknown primary folder {folder_id!r}"
                )
            filed[folder_id].append(paper)
        else:
            queues[paper["status"]].append(paper)

    return children, folder_names, filed, queues

def render_paper(paper, folder_names):
    title = escape(paper["title"])
    pmcid = escape(paper["pmcid"])
    candidate_sections = []

    for folder_id, paragraphs in paper["evidence_by_folder"].items():
        name = escape(folder_names.get(folder_id, folder_id))
        items = []

        for paragraph in paragraphs:
            heading = " → ".join(paragraph["section_path"]) or "Body"
            reference = escape(f"{heading} · {paragraph['paragraph_id']}")
            text = escape(paragraph["text"])
            items.append(f"<li><strong>{reference}</strong><p>{text}</p></li>")

        evidence = f"<ul>{''.join(items)}</ul>" if items else "<p>No matching paragraphs.</p>"
        candidate_sections.append(f"<h4>{name}</h4>{evidence}")

    content = "".join(candidate_sections) or "<p>No in-scope topics matched.</p>"
    #return f"<details><summary>{title}</summary><p>{pmcid}</p>{content}</details>"
    return (
        f"<details><summary>{title}</summary><p>{pmcid}</p>"
        f'<button type="button" data-pmcid="{pmcid}">Run classification</button>'
        '<pre class="live-result" aria-live="polite"></pre>'
        f"{content}</details>"
    )

def render_folders(parent_id, children, folder_names, filed):
    sections = []

    for folder in children.get(parent_id, []):
        folder_id = folder["folder_id"]
        name = escape(folder["name"])
        papers = "".join(
            render_paper(paper, folder_names)
            for paper in filed.get(folder_id, [])
        )
        subfolders = render_folders(folder_id, children, folder_names, filed)
        content = papers + subfolders or "<p>No filed papers.</p>"
        sections.append(f"<details><summary>{name}</summary>{content}</details>")

    return "".join(sections)

LIVE_SCRIPT = """
<script>
for (const button of document.querySelectorAll("button[data-pmcid]")) {
    button.addEventListener("click", async () => {
        const output = button.nextElementSibling;
        const pmcid = encodeURIComponent(button.dataset.pmcid);

        button.disabled = true;
        output.textContent = "Running classification…";

        try {
            const response = await fetch(`/api/classify/${pmcid}`);
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }

            const result = await response.json();
            const lines = [
                `Status: ${result.status}`,
                `Primary folder: ${result.primary_folder_id ?? "None"}`
            ];

            for (const [folder, evidence] of Object.entries(result.evidence_by_folder)) {
                const ids = evidence.map(item => item.paragraph_id).join(", ");
                lines.push(`${folder}: ${ids || "No matching paragraphs"}`);
            }

            output.textContent = lines.join("\\n");
        } catch (error) {
            output.textContent = `Classification failed: ${error.message}`;
        } finally {
            button.disabled = false;
        }
    });
}
</script>
"""

def main():
    children, folder_names, filed, queues = load_demo_data()
    tree = render_folders("", children, folder_names, filed)
    review = "".join(render_paper(paper, folder_names) for paper in queues["needs_review"])
    outside = "".join(render_paper(paper, folder_names) for paper in queues["out_of_scope"])

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Medical Document Organizer</title>
<style>
  body {{ max-width: 56rem; margin: 2rem auto; padding: 0 1rem;
          font: 1rem/1.5 system-ui, sans-serif; color: #163234; }}
  details {{ margin: .5rem 0; padding: .5rem .75rem; border: 1px solid #ccdcd8; }}
  summary {{ cursor: pointer; font-weight: 600; }}
</style>
</head>
<body>
<h1>Medical Document Organizer</h1>
<h2>Folders</h2>
{tree}
<h2>Needs review</h2>
{review or '<p>No papers awaiting review.</p>'}
<h2>Out of scope</h2>
{outside or '<p>No out-of-scope papers.</p>'}
{LIVE_SCRIPT}
</body>
</html>

"""
    output = PROJECT_ROOT / "demo" / "index.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")
    print(f"Saved {output}")


if __name__ == "__main__":
    main()