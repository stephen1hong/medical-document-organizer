
import time
import requests
import re
import xml.etree.ElementTree as ET
from pathlib import Path
import argparse

FULL_TEXT_BASE_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest"

SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def get_with_retry(url: str, params: dict) -> requests.Response:
    for delay in (1, 2, None):
        try:
            response = requests.get(url, params=params, timeout=(5, 30))
        except requests.exceptions.SSLError:
            raise
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            if delay is None:
                raise
            reason = "connection interrupted or timed out"
        else:
            if response.status_code != 503 or delay is None:
                return response
            reason = "HTTP 503"

        print(f"Europe PMC {reason}. Retrying in {delay}s...", flush=True)
        time.sleep(delay)

def download_full_text(pmcid: str) -> bytes:
    """Download and validate one Europe PMC full-text XML article."""
    pmcid = pmcid.strip().upper()
    if not re.fullmatch(r"PMC[0-9]+", pmcid):
        raise ValueError(f"Expected a PMCID like PMC11645272, got {pmcid!r}")

    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
    response = get_with_retry(url, params={})
    response.raise_for_status()

    xml_bytes = response.content
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ValueError(f"{pmcid}: response is not valid XML") from exc

    article = root if root.tag == "article" else root.find("article")
    body = article.find("body") if article is not None else None
    if body is None or not any(text.strip() for text in body.itertext()):
        raise ValueError(f"{pmcid}: XML has no nonempty article body")

    return xml_bytes


def search_articles(query: str, limit: int = 10) -> list[dict]:
    """Return up to limit candidate articles from one Europe PMC results page."""
    if not query.strip():
        raise ValueError("query must not be empty")
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    """
    response = requests.get(
        SEARCH_URL,
        params={
            "query": query,
            "format": "json",
            "resultType": "core",
            "pageSize": limit,
        },
        timeout=30,
    )
    response.raise_for_status()
    """
    response = get_with_retry(
    SEARCH_URL,
    params={
        "query": query,
        "format": "json",
        "resultType": "core",
        "pageSize": limit,
    },
    )
    response.raise_for_status()

    payload = response.json()
    records = payload["resultList"].get("result", [])

    articles = []
    for record in records:
        pmcid = record.get("pmcid")
        if not pmcid:
            continue

        articles.append({
            "pmcid": pmcid,
            "doi": record.get("doi"),
            "title": record.get("title"),
            "year": record.get("pubYear"),
            "abstract": record.get("abstractText"),
            "source_url": f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
        })

    return articles

def get_pmcids() -> list[str]:
    parser = argparse.ArgumentParser(
        description="Download full-text XML articles from Europe PMC."
    )

    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--query", help="Europe PMC search query")
    source.add_argument("--ids-file", type=Path, help="One PMCID per line")

    parser.add_argument("--limit", type=int, default=5, help="Search page size")
    args = parser.parse_args()

    if args.ids_file is not None:
        lines = args.ids_file.read_text(encoding="utf-8-sig").splitlines()
        pmcids = [
            line.split("#", 1)[0].strip().upper()
            for line in lines
        ]
        pmcids = [pmcid for pmcid in pmcids if pmcid]
    else:
        articles = search_articles(args.query, limit=args.limit)
        pmcids = [article["pmcid"] for article in articles]

    # Remove duplicates while keeping the original order.
    return list(dict.fromkeys(pmcids))

"""
if __name__ == "__main__":
    query = (
        'OPEN_ACCESS:y '
        'AND TITLE_ABS:"heart failure" '
        'AND TITLE_ABS:"chronic kidney disease"'
    )

    articles = search_articles(query, limit=5)

    print(f"Found {len(articles)} candidates")
    for article in articles:
        print(f"{article['pmcid']} | {article['year']} | {article['title']}")
        print(f"  {article['source_url']}")


if __name__ == "__main__":
    pmcid = "PMC11645272"  # FINE-HEART pooled analysis
    xml_bytes = download_full_text(pmcid)

    project_root = Path(__file__).resolve().parents[1]
    output_path = project_root / "data" / "raw" / f"{pmcid}.xml"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(xml_bytes)

    print(f"Saved {output_path} ({len(xml_bytes):,} bytes)")
"""

if __name__ == "__main__":
    pmcids = get_pmcids()
    print(f"Selected {len(pmcids)} unique PMCIDs")

    raw_dir = Path(__file__).resolve().parents[1] / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    for pmcid in pmcids:
        output_path = raw_dir / f"{pmcid}.xml"

        if output_path.is_file():
            print(f"Skipped existing {pmcid}")
            continue

        print(f"Downloading {pmcid}...", flush=True)
        try:
            xml_bytes = download_full_text(pmcid)
        except (requests.exceptions.RequestException, ValueError) as exc:
            print(f"Failed {pmcid}: {exc}")
            continue

        output_path.write_bytes(xml_bytes)
        print(f"Saved {output_path} ({len(xml_bytes):,} bytes)")