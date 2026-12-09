# Medical Document Organizer

This project organizes medical research papers into a browsable folder tree and shows the paragraphs that support each candidate topic. The demo covers heart failure, type 2 diabetes, and chronic kidney disease (CKD).

Each paper gets one of three outcomes:

| Outcome | What it means | Demo example |
|---|---|---|
| **Filed** | One topic matched the title, so the paper gets one primary folder. | HFpEF review (`PMC11371894`) → Cardiovascular → Heart Failure |
| **Needs review** | Multiple topics matched the title. The paper stays in the review queue with its candidate topics. | FINE-HEART (`PMC11645272`) |
| **Out of scope** | The title matched none of the demo topics. | Acute appendicitis (`PMC11642592`) |

## How it works

1. **Download.** `fetch_corpus.py` reads the three PMCIDs in [the seed list](data/seed_pmcids.txt) and downloads the published articles as JATS XML from Europe PMC.
2. **Parse.** `parse_jats.py` extracts the title, abstract, and body paragraphs. Each body paragraph gets an ID so the demo can show exactly where its evidence came from.
3. **Classify and retrieve evidence.** `classify_keywords.py` matches the title against keywords for the supported topics. For each candidate topic, it retrieves up to three matching body paragraphs. The [taxonomy](data/taxonomy.csv) defines the folder tree. The [manual labels](data/labels.csv) provide expected results for the smoke tests.
4. **Build and serve the demo.** `export_predictions.py` saves the filing decisions, and `build_demo.py` generates the browsable page. FastAPI serves the page. Clicking **Run classification** reruns the Python classifier for that paper.

The current classifier is a keyword baseline. The three seed papers test the three filing outcomes and evidence retrieval. They are also the demo examples.

## Run the demo locally

You’ll need Git, Python 3.13, and internet access for the initial setup and article downloads. The commands below use Windows PowerShell.

### 1. Clone and install

```powershell
git clone https://github.com/stephen1hong/medical-document-organizer.git
Set-Location .\medical-document-organizer

py -3.13 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r .\requirements.txt
```

If you already cloned the repository, start in its root folder and skip the clone command. If your Python installation has no `py` launcher, use the full path to your Python 3.13 executable to create the environment.

### 2. Download and build

```powershell
& $python .\scripts\fetch_corpus.py --ids-file .\data\seed_pmcids.txt

$articles = @(Get-ChildItem -LiteralPath .\data\raw -Filter 'PMC*.xml' -File)
if ($articles.Count -ne 3) {
    throw "Expected three seed XML files. Check the download output and rerun the fetch command."
}

foreach ($article in $articles) {
    & $python .\scripts\parse_jats.py $article.FullName
    if ($LASTEXITCODE -ne 0) { throw "Parsing failed: $($article.Name)" }
}

& $python .\scripts\classify_keywords.py
& $python .\scripts\export_predictions.py
& $python .\scripts\build_demo.py
```

If a download times out, rerun the fetch command. It skips files already saved. With the three seed papers, the evaluation should report **3/3 filing smoke tests passed** and **2/2 evidence hits**.

### 3. Try the live demo

```powershell
& $python -m uvicorn demo_api:app --port 8001
```

Open [the demo in your browser](http://127.0.0.1:8001/). Expand a paper and click **Run classification**. Start with **FINE-HEART** under **Needs review**. The live result should show three candidate topics and include `PMC11645272:p0002` under heart failure.

The repository tracks the seed list, taxonomy, and labels. Setup generates the downloaded XML, parsed JSON, predictions, and demo HTML locally.

## Live demo

[Try the 12-paper demo](https://medical-document-organizer-demo-v1.onrender.com/)

Browse medical research papers by topic, then select **Run classification** to see the filing decision and supporting paragraph IDs. The local setup below uses the original three-paper seed set.

## Contributors

- **Stephen H.** — Project & architect design, and testing.
- **ChatGPT (OpenAI)** — Assisted with design discussions, implementation, troubleshooting, and documentation.
