"""
Source/reference extraction utilities.

ISDoc:
- 功能: 从 report 文本中抽取 URL/PMID/DOI/期刊/数据集等引用信息，生成 sources.json 契约数据
- 约束: 维持既有 sources.json 输出结构不变（用于宿主与回归测试）
"""
from __future__ import annotations

import re
from typing import Any


def extract_sources_data(report_text: str) -> dict[str, Any]:
    """
    ISDoc:
    - 功能: 生成 sources.json 数据结构（保持旧契约）
    """
    seen: set[str] = set()
    unique_urls: list[str] = []
    pmid_list: list[str] = []
    doi_list: list[str] = []
    journals: list[str] = []
    datasets: list[str] = []
    references: list[dict[str, Any]] = []

    if report_text:
        urls = re.findall(r'https?://[^\s\)>\]"\']+', report_text)
        for url in urls:
            if url not in seen:
                seen.add(url)
                unique_urls.append(url)
                references.append(
                    {
                        "type": "url",
                        "url": url,
                        "citation": url,
                        "citation_apa": f"Retrieved from: {url}",
                        "bibtex": (
                            f"@misc{{url{hash(url) % 10000},\n"
                            f"  url = {{{url}}},\n"
                            f"  note = {{Retrieved from web}}\n"
                            f"}}"
                        ),
                    }
                )

        pmid_patterns = [r"PMID[:\s]*(\d+)", r"pmid[:\s]*(\d+)", r"pubmed[:\s]*(\d+)"]
        seen_pmids: set[str] = set()
        for pattern in pmid_patterns:
            matches = re.findall(pattern, report_text, re.IGNORECASE)
            for pmid in matches:
                if pmid not in seen_pmids:
                    seen_pmids.add(pmid)
                    pmid_list.append(pmid)
                    pmid_url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}"
                    references.append(
                        {
                            "type": "pubmed",
                            "pmid": pmid,
                            "url": pmid_url,
                            "citation": f"PMID: {pmid}",
                            "citation_apa": f"Retrieved from PubMed: {pmid_url}",
                            "bibtex": (
                                f"@article{{pmid{pmid},\n"
                                f"  pmid = {{{pmid}}},\n"
                                f"  url = {{{pmid_url}}},\n"
                                f"  note = {{Retrieved from PubMed}}\n"
                                f"}}"
                            ),
                        }
                    )

        doi_patterns = [
            r"DOI[:\s]*([0-9.]+/[^\s\)>\]\"']+)",
            r"doi[:\s]*([0-9.]+/[^\s\)>\]\"']+)",
            r"doi\.org/([0-9.]+/[^\s\)>\]\"']+)",
            r"https?://doi\.org/([0-9.]+/[^\s\)>\]\"']+)",
        ]
        seen_dois: set[str] = set()
        for pattern in doi_patterns:
            matches = re.findall(pattern, report_text, re.IGNORECASE)
            for doi in matches:
                doi_clean = doi.replace("DOI:", "").replace("doi:", "").strip()
                if doi_clean.startswith("https://doi.org/"):
                    doi_clean = doi_clean.replace("https://doi.org/", "")
                elif doi_clean.startswith("http://doi.org/"):
                    doi_clean = doi_clean.replace("http://doi.org/", "")
                if doi_clean and doi_clean not in seen_dois:
                    seen_dois.add(doi_clean)
                    doi_list.append(doi_clean)
                    doi_url = f"https://doi.org/{doi_clean}"
                    doi_key = doi_clean.replace("/", "_").replace(".", "_").replace("-", "_")
                    references.append(
                        {
                            "type": "doi",
                            "doi": doi_clean,
                            "url": doi_url,
                            "citation": f"DOI: {doi_clean}",
                            "citation_apa": f"DOI: {doi_clean}. Available at: {doi_url}",
                            "bibtex": (
                                f"@article{{doi{doi_key},\n"
                                f"  doi = {{{doi_clean}}},\n"
                                f"  url = {{{doi_url}}},\n"
                                f"  note = {{DOI: {doi_clean}}}\n"
                                f"}}"
                            ),
                        }
                    )

        journal_patterns = [
            (r"Nature\s+(?:Medicine|Genetics|Biotechnology|Methods|Communications)?", "Nature"),
            (r"Lancet", "Lancet"),
            (r"New\s+England\s+Journal\s+of\s+Medicine|NEJM", "NEJM"),
            (r"JAMA|Journal\s+of\s+the\s+American\s+Medical\s+Association", "JAMA"),
            (r"Cell", "Cell"),
            (r"Science", "Science"),
            (r"PNAS|Proceedings\s+of\s+the\s+National\s+Academy\s+of\s+Sciences", "PNAS"),
        ]
        for pattern, label in journal_patterns:
            if re.search(pattern, report_text, re.IGNORECASE) and label not in journals:
                journals.append(label)

        dataset_patterns = [r"UK\s+Biobank|UKB", r"GWAS", r"1000\s+Genomes", r"TCGA", r"ENCODE"]
        for pattern in dataset_patterns:
            match = re.search(pattern, report_text, re.IGNORECASE)
            if match:
                dataset_name = match.group(0)
                if dataset_name not in datasets:
                    datasets.append(dataset_name)
                    dataset_urls = {
                        "UK Biobank": "https://www.ukbiobank.ac.uk/",
                        "UKB": "https://www.ukbiobank.ac.uk/",
                        "GWAS": "https://www.ebi.ac.uk/gwas/",
                        "1000 Genomes": "https://www.internationalgenome.org/",
                        "TCGA": "https://www.cancer.gov/tcga",
                        "ENCODE": "https://www.encodeproject.org/",
                    }
                    dataset_url = dataset_urls.get(dataset_name, "")
                    references.append(
                        {
                            "type": "dataset",
                            "name": dataset_name,
                            "url": dataset_url,
                            "citation": dataset_name,
                            "citation_apa": f"{dataset_name}"
                            + (f". Available at: {dataset_url}" if dataset_url else ""),
                            "bibtex": (
                                f"@misc{{dataset{dataset_name.replace(' ', '_')},\n"
                                f"  title = {{{dataset_name}}},"
                                + (f"\n  url = {{{dataset_url}}}," if dataset_url else "")
                                + "\n  note = {Dataset}\n}"
                            ),
                        }
                    )

    reference_list: list[str] = []
    bibtex_entries: list[str] = []
    apa_citations: list[str] = []
    for i, ref in enumerate(references, 1):
        if ref["type"] == "pubmed":
            ref_str = f"{i}. PMID: {ref['pmid']} - {ref['url']}"
        elif ref["type"] == "doi":
            ref_str = f"{i}. DOI: {ref['doi']} - {ref['url']}"
        elif ref["type"] == "url":
            ref_str = f"{i}. {ref['url']}"
        elif ref["type"] == "dataset":
            ref_str = f"{i}. {ref['name']}" + (f" - {ref['url']}" if ref.get("url") else "")
        else:
            ref_str = f"{i}. {ref.get('citation', 'Unknown')}"
        reference_list.append(ref_str)
        if "bibtex" in ref:
            bibtex_entries.append(ref["bibtex"])
        if "citation_apa" in ref:
            apa_citations.append(f"{i}. {ref['citation_apa']}")
        elif "citation" in ref:
            apa_citations.append(f"{i}. {ref['citation']}")

    return {
        "summary": {
            "total_references": len(references),
            "urls_count": len(unique_urls),
            "pmids_count": len(pmid_list),
            "dois_count": len(doi_list),
            "journals_mentioned": journals,
            "datasets_mentioned": datasets,
        },
        "references": references,
        "reference_list": reference_list,
        "bibtex": "\n\n".join(bibtex_entries) if bibtex_entries else "",
        "apa_citations": apa_citations,
        "pmids": [{"pmid": p, "url": f"https://pubmed.ncbi.nlm.nih.gov/{p}"} for p in pmid_list],
        "dois": [{"doi": d, "url": f"https://doi.org/{d}"} for d in doi_list],
        "urls": unique_urls,
        "journals": journals,
        "datasets": datasets,
    }

