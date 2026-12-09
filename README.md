# Medical Document Organizer

Organize medical research papers by topic and see the evidence behind each filing decision. The project covers heart failure, type 1 and type 2 diabetes, and chronic kidney disease in the hosted demo.

## Live demo

**[Try the 12-paper demo](https://medical-document-organizer-demo-v1.onrender.com/)**

Expand a folder or review queue, open a paper, and select **Run classification** to see its decision and supporting paragraph IDs. Each paper links to its source on PubMed Central.

| Outcome | Meaning | Papers in the live demo |
| --- | --- | ---: |
| Filed | The paper has a primary topic folder. | 8 |
| Needs review | The paper is in scope and requires review before filing. | 1 |
| Out of scope | The paper falls outside the supported topics. | 3 |

## How it works

1. **Download and parse.** Fetch JATS XML from Europe PMC and extract the title, abstract, and body paragraphs. The parser assigns each paragraph an ID.
2. **Classify and retrieve evidence.** The rule-based classifier identifies candidate topics and returns up to three supporting paragraphs per candidate. The [taxonomy](data/taxonomy.csv) defines the folder tree.
3. **Build and serve.** The exporter saves predictions, the page builder generates HTML, and FastAPI serves the page and runs classification when requested.

## Upload and archive demo

Run the FastAPI server from the project root with `python -m uvicorn demo_api:app --port 8001`, then open [the archive demo](http://127.0.0.1:8001/archive). The sample button works without downloading any papers. You can also select your own TXT files (title on the first line, encoded as UTF-8, Windows-1252, or UTF-16 with a BOM), supported JATS XML files without DTD declarations, parsed article JSON files, or text-based PDFs. PDF evidence uses page numbers. Run OCR first for image-only scans.

The demo copies documents into real nested folders inside a ZIP and includes a manifest with filing decisions and evidence IDs. Files with multiple candidate topics go to **Needs review**. Choose a destination in the preview to confirm placement. Unmatched files go to **Out of scope**. The server builds each archive in a temporary directory for that request.

## Run locally from a fresh clone

The files in this repository reproduce the original **three-paper baseline** using the [seed list](data/seed_pmcids.txt) and [expected labels](data/labels.csv). The hosted demo uses an expanded corpus and updated rules.

Use Git, Python 3.13, and an internet connection. In Windows PowerShell, run:

```powershell
git clone https://github.com/stephen1hong/medical-document-organizer.git
Set-Location .\medical-document-organizer

py -3.13 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r .\requirements.txt

& $python .\scripts\fetch_corpus.py --ids-file .\data\seed_pmcids.txt
foreach ($pmcid in @('PMC11371894', 'PMC11645272', 'PMC11642592')) {
    & $python .\scripts\parse_jats.py ".\data\raw\$pmcid.xml"
    if ($LASTEXITCODE -ne 0) { throw "Parsing failed for $pmcid" }
}

& $python .\scripts\classify_keywords.py
& $python .\scripts\export_predictions.py
& $python .\scripts\build_demo.py
& $python -m uvicorn demo_api:app --port 8001
```

The baseline should report **3/3 filing checks passed** and **2/2 annotated evidence hits**. If a download times out, rerun the fetch command before parsing. Open [the local demo](http://127.0.0.1:8001/) and try **Run classification** on the FINE-HEART paper under **Needs review**.

## Contributors

- **Stephen H.** — Project design, architecture, and testing.
- **ChatGPT (OpenAI)** — Assisted with design discussions, implementation, troubleshooting, and documentation.
sign, and testing.
- **ChatGPT (OpenAI)** — Assisted with design discussions, implementation, troubleshooting, and documentation.
