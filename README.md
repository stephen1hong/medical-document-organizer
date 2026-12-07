\## Run the Demo locally



This Demo organizes real medical papers into one primary folder when the

topic is clear, a review queue when multiple topics match, or an out-of-scope

queue when no supported topic matches.



\### 1. Set up Python and download the seed papers



From the repository root in Windows PowerShell, with Python 3.13 installed:



```powershell

py -3.13 -m venv .venv

$python = ".\\.venv\\Scripts\\python.exe"



\& $python -m pip install -r .\\requirements.txt

\& $python .\\scripts\\fetch\_corpus.py --ids-file .\\data\\seed\_pmcids.txt

```



The downloader saves the three Europe PMC XML files in `data/raw/`.

If a download times out, rerun the fetch command. Existing files are skipped.



\### 2. Parse, evaluate, and build



```powershell

$articles = Get-ChildItem -LiteralPath .\\data\\raw -Filter 'PMC\*.xml' -File

if (@($articles).Count -ne 3) {

&#x20;   throw "Expected three seed XML files. Review the download output."

}



foreach ($article in $articles) {

&#x20;   \& $python .\\scripts\\parse\_jats.py $article.FullName

&#x20;   if ($LASTEXITCODE -ne 0) { throw "Parsing failed: $($article.Name)" }

}



\& $python .\\scripts\\classify\_keywords.py

\& $python .\\scripts\\export\_predictions.py

\& $python .\\scripts\\build\_demo.py

```



The three seed cases should report `Passed 3/3 smoke tests` and

`Evidence hits at top 3 per folder: 2/2`.



\### 3. Open the live Demo



```powershell

\& $python -m uvicorn demo\_api:app --port 8001

```



Open \[the Demo](http://127.0.0.1:8001/). Expand each paper and click

\*\*Run classification\*\*.



| Paper | Expected result |

|---|---|

| HFpEF review (`PMC11371894`) | `filed` with primary folder `heart\_failure` |

| FINE-HEART (`PMC11645272`) | `needs\_review` with three candidate folders |

| Appendicitis article (`PMC11642592`) | `out\_of\_scope` with no primary folder |



For FINE-HEART, the heart failure evidence should include `PMC11645272:p0002`.

The script-generated data and HTML are rebuilt locally from the tracked seed list.

