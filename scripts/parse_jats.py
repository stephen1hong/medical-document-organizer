import xml.etree.ElementTree as ET
from pathlib import Path


def clean_text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return " ".join("".join(element.itertext()).split())


def parse_jats(xml_path: Path) -> dict:
    root = ET.parse(xml_path).getroot()
    article = root if root.tag == "article" else root.find("article")

    if article is None:
        raise ValueError(f"{xml_path.name}: no article element")

    body = article.find("body")
    if body is None:
        raise ValueError(f"{xml_path.name}: no article body")

    pmcid = xml_path.stem
    paragraphs = []

    def walk_section(node: ET.Element, section_path: list[str]) -> None:
        for child in node:
            if child.tag == "sec":
                heading = clean_text(child.find("title")) or "(Untitled section)"
                walk_section(child, [*section_path, heading])
            elif child.tag == "p":
                text = clean_text(child)
                if text:
                    paragraphs.append({
                        "paragraph_id": f"{pmcid}:p{len(paragraphs) + 1:04d}",
                        "section_path": section_path,
                        "text": text,
                    })

    walk_section(body, [])

    #abstract_node = article.find("front/article-meta/abstract")
    abstract_nodes = article.findall("front/article-meta/abstract")

    abstract_node = max(
        abstract_nodes,
        key=lambda node: sum(
            len(clean_text(paragraph)) for paragraph in node.iter("p")
        ),
        default=None,
    )
    abstract_parts = []
    subject_terms = []

    if abstract_node is not None:
        for paragraph in abstract_node.iter("p"):
            text = clean_text(paragraph)
            if text.lower().startswith("subject terms:"):
                terms = text.partition(":")[2]
                subject_terms.extend(term.strip() for term in terms.split(",") if term.strip())
            elif text:
                abstract_parts.append(text)

    return {
        "pmcid": pmcid,
        "title": clean_text(article.find("front/article-meta/title-group/article-title")),
        #"abstract": clean_text(article.find("front/article-meta/abstract")),
        "abstract": "\n\n".join(abstract_parts),
        "paragraphs": paragraphs,
        "subject_terms": subject_terms,
    }

if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Parse one JATS XML article.")
    parser.add_argument("xml_path", type=Path)
    args = parser.parse_args()

    document = parse_jats(args.xml_path)

    output_dir = Path(__file__).resolve().parents[1] / "data" / "processed"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{document['pmcid']}.json"

    output_path.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Saved {output_path} ({len(document['paragraphs'])} paragraphs)")
