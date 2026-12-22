"""Explicit file selections and bounded literature search. No model-supplied URLs."""
import hashlib
import html
import io
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

from flash import SENSITIVE
import group_tools as G
import project as P
from . import analysis

TABLES = {".csv", ".tsv", ".xlsx"}
PDF = ".pdf"
BRIEFS = {".md", ".txt"}
DOI = re.compile(r"10\.\d{4,9}/[-._;()/:a-z0-9]+", re.I)


def permitted(root, rel):
    if not isinstance(rel, str) or Path(rel).suffix.lower() not in TABLES | BRIEFS | {PDF}:
        raise ValueError("请选择项目中的数据表或 PDF。")
    # Apply the same name and ancestry rules to the extra read-only extensions.
    if "\\" in rel or not P.valid(rel+".txt"):
        raise ValueError("文件名或路径不符合项目规则。")
    path = root.joinpath(*rel.split("/"))
    if (not path.resolve().is_relative_to(root) or not path.is_file() or path.stat().st_nlink != 1
            or any(p.is_symlink() or p.is_junction() or (p != path and (p/".git").exists())
                   for p in (path, *path.parents) if p != root and p.is_relative_to(root))):
        raise ValueError("文件已变化、属于嵌套项目或指向链接。")
    if path.stat().st_size > analysis.LIMIT:
        raise ValueError("仅支持不超过 16 MB 的文件。")
    return path


def inventory(root):
    tables, papers, briefs = [], [], []
    skipped = 0
    for i, (parent, dirs, files) in enumerate(os.walk(root)):
        if i >= 2000 or len(tables)+len(papers)+len(briefs) >= 200:
            skipped += 1
            break
        dirs[:] = sorted(d for d in dirs if P.valid(d+"/a.py") and not (Path(parent)/d).is_junction()
                         and not (Path(parent)/d).is_symlink() and not (Path(parent)/d/".git").exists())
        for f in sorted(files):
            ext = Path(f).suffix.lower()
            if ext not in TABLES | BRIEFS | {PDF}:
                continue
            rel = (Path(parent)/f).relative_to(root).as_posix()
            try:
                permitted(root, rel)
            except (OSError, ValueError):
                skipped += 1
                continue
            (papers if ext == PDF else briefs if ext in BRIEFS else tables).append(rel)
            if len(tables)+len(papers)+len(briefs) >= 200:
                skipped += 1
                break
    return dict(tables=tables, papers=papers, briefs=briefs, skipped=bool(skipped))


def read(task, rel):
    path = permitted(G.verified(task), rel)
    with path.open("rb") as f:
        data = f.read(analysis.LIMIT+1)
    if len(data) > analysis.LIMIT:
        raise ValueError("文件已超过 16 MB。")
    return data


def columns(root, table):
    if Path(table).suffix.lower() not in TABLES:
        raise ValueError("请先选择数据表。")
    data = permitted(root, table).read_bytes()
    names, numeric = analysis.choose_columns(data, Path(table).suffix)
    return dict(names=names, numeric=numeric)


def clean(value, limit=400):
    text = html.unescape(re.sub(r"<[^>]*>", " ", str(value or "")))
    return " ".join(re.sub(r"[\x00-\x08\x0b-\x1f]", " ", text).split())[:limit]


def local_pdf(task, rel, topic, check):
    from pypdf import PdfReader
    data = read(task, rel)
    pdf = PdfReader(io.BytesIO(data), strict=False)
    if pdf.is_encrypted:
        raise ValueError("加密 PDF")
    words = set(re.findall(r"[a-z0-9]{3,}|[\u4e00-\u9fff]{2,4}", topic.lower()))
    chunks = []
    for i in range(min(60, len(pdf.pages))):
        check()
        s = clean(pdf.pages[i].extract_text(), 12000)
        if not s:
            continue
        for pos in range(0, len(s), 820):
            part = s[pos:pos+820]
            score = sum(w in part.lower() for w in words)
            chunks.append((score, i+1, part))
    if not chunks:
        raise ValueError("没有可提取文本，需先做 OCR")
    top = [chunks[0]] + sorted(chunks[1:], key=lambda item: -item[0])[:3]
    excerpt = "\n".join(f"p.{page}  {body}" for _, page, body in top)
    return dict(source="项目 PDF", title=clean((pdf.metadata or {}).get("/Title") or Path(rel).stem),
                authors=clean((pdf.metadata or {}).get("/Author")), year="", doi="", file=rel,
                sha256=hashlib.sha256(data).hexdigest(), excerpt=excerpt,
                level=f"PDF 节选，扫描前 {min(60,len(pdf.pages))} 页")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_SEARCH_STOP = {"the","of","and","for","with","from","that","this","into","using","based","via","study","review","analysis"}
_SEARCH_GENERIC = {"machine","learning","model","models","modeling","modelling","prediction","predict","predictive","predicting","data","method","methods","approach","approaches","technique","techniques","deep","neural","network","networks","artificial","intelligence","application","applications","research","paper","papers","about"}
_SEARCH_PHRASES = ("machine learning","deep learning","reinforcement learning","transfer learning","federated learning",
                   "neural network","neural networks","large language model","large language models","artificial intelligence",
                   "computer vision","graph neural network","graph neural networks")


def _search_words(query):
    return list(dict.fromkeys(w for w in re.findall(r"[a-z][a-z0-9-]{2,}", str(query).lower()) if w not in _SEARCH_STOP))[:16]


def _arxiv_query(query):
    """Turn a keyword string into an actual arXiv field query.

    ``all:`` without AND binds loosely to the first word; a natural-language
    query was therefore returning unrelated papers. Plain keyword input is
    converted to explicit AND terms (quoted phrases are preserved).
    """
    raw=str(query).strip()
    if re.search(r"\b(?:all|ti|abs|au|cat|co|jr):|\b(?:AND|OR|ANDNOT)\b",raw):
        return raw
    phrases=[re.sub(r'["\\]',' ',p).strip()[:100] for p in re.findall(r'"([^"]{2,100})"',raw)]
    rest=re.sub(r'"[^"]{1,100}"',' ',raw)
    low=" "+rest.lower()+" "
    for phrase in _SEARCH_PHRASES:
        if " "+phrase+" " in low:
            phrases.append(phrase)
            rest=re.sub(r"\b"+re.escape(phrase)+r"\b"," ",rest,flags=re.I)
            low=" "+rest.lower()+" "
    phrases=list(dict.fromkeys(p.lower() if p.lower() in _SEARCH_PHRASES else p for p in phrases))
    words=[w for w in _search_words(rest) if w not in _SEARCH_GENERIC]
    domain=[f"all:{w}" for w in words[:5]]
    clauses=[f'all:"{p}"' for p in phrases if p]
    if domain:
        clauses.append("("+" OR ".join(domain)+")" if len(domain)>1 else domain[0])
    if clauses:
        return " AND ".join(clauses)
    if words:
        return " AND ".join(f"all:{w}" for w in words[:6])
    return "all:"+re.sub(r"\s+"," ",raw)[:180]


def _rank_public_rows(rows, query):
    """Keep Crossref's best match first, then prefer actual topic-word overlap.

    Crossref uses OR-like bibliographic matching, so additive generic terms
    such as "lightweight model" can pull in unrelated software papers. Topic
    words (not generic ML words) get extra weight; this is only a ranking
    heuristic over the real returned records, never a source of new records.
    """
    words=_search_words(query)
    if not words:
        return rows
    def score(item):
        text=(str(item.get("title") or "")+" "+str(item.get("excerpt") or "")[:1800]+" "+str(item.get("journal") or "")).lower()
        return sum((1 if w in _SEARCH_GENERIC else 3) for w in words if w in text)
    return [row for _,row in sorted(enumerate(rows),key=lambda pair:(-score(pair[1]),pair[0]))]


def lookup(source, query):
    if source == "Crossref":
        base = "https://api.crossref.org/works?"
        params = {"query.bibliographic": query, "rows": 12, "filter": "has-abstract:true"}
    elif source == "arXiv":
        base = "https://export.arxiv.org/api/query?"
        params = {"search_query": _arxiv_query(query), "max_results": 6}
    else:
        base = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
        params = {"query": query, "format": "json", "resultType": "core", "pageSize": 5}
    req = urllib.request.Request(base+urllib.parse.urlencode(params),
                                 headers={"User-Agent": "Seow/1.4 (research desktop)", "Accept": "application/json"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=9) as r:
        raw = r.read(3_000_000)
    if source == "arXiv":
        for entry in ET.fromstring(raw).findall("{*}entry"):
            def get(key):
                return clean(entry.findtext("{*}"+key), 2400)
            arxiv = get("id").rsplit("/abs/",1)[-1]
            if not re.fullmatch(r"[\w./-]{4,80}", arxiv) or not get("title"):
                continue
            doi = get("doi")
            yield dict(source=source, title=get("title"), authors=" and ".join(
                clean(a.text) for a in entry.findall("{*}author/{*}name")[:24]),
                year=get("published")[:4], journal="arXiv:"+arxiv, doi=doi.lower() if DOI.fullmatch(doi) else "",
                level="预印本摘要" if get("summary") else "仅题录", excerpt=get("summary"))
        return
    doc = json.loads(raw)
    if source == "Crossref":
        values = doc["message"]["items"]
    else:
        values = doc["resultList"]["result"]
    rows = []
    for item in values:
        if source == "Crossref":
            title = (item.get("title") or [""])[0]
            authors = " and ".join(" ".join(filter(None, (a.get("given"), a.get("family") or a.get("name"))))
                                   for a in (item.get("author") or [])[:24])
            date = (item.get("issued") or {}).get("date-parts") or [[]]
            year = (date[0] or [""])[0]
            doi, abstract = item.get("DOI"), item.get("abstract")
            journal = (item.get("container-title") or [""])[0]
        else:
            title, authors, year = item.get("title"), item.get("authorString"), item.get("pubYear")
            doi, abstract = item.get("doi"), item.get("abstractText")
            journal = item.get("journalTitle")
        if not title:
            continue
        abstract = clean(abstract, 2400)
        rows.append(dict(source=source, title=clean(title), authors=clean(authors, 800), year=clean(year, 4),
                         journal=clean(journal), doi=doi.lower() if DOI.fullmatch(doi or "") else "",
                         level="摘要节选" if abstract else "仅题录", excerpt=abstract))
    if source in ("Crossref","Europe PMC"):
        rows=_rank_public_rows(rows,query)
    for row in rows:
        yield row


def collect(task, cfg, check):
    papers, notes, seen = [], [], {}
    for path in cfg["papers"]:
        check()
        try:
            paper = local_pdf(task, path, cfg["topic"]+" "+cfg["query"], check)
            if SENSITIVE.search(paper["excerpt"]+paper["title"]+paper["authors"]):
                raise ValueError("节选含疑似敏感内容")
            papers.append(paper)
        except Exception as exc:
            check()
            notes.append(f"{path} 未纳入（{str(exc)[:95] if isinstance(exc, ValueError) else type(exc).__name__}）。")
    if cfg["query"]:
        pool = ThreadPoolExecutor(max_workers=3)
        def retrieve(source):
            return list(lookup(source, cfg["query"]))
        try:
            jobs = {s:pool.submit(retrieve,s) for s in ("Crossref", "arXiv", "Europe PMC")}
            for _ in range(75):
                check()
                if not wait(jobs.values(), timeout=.2).not_done:
                    break
            for source, job in jobs.items():
                try:
                    rows = job.result(timeout=0)
                    for paper in rows:
                        key = paper["doi"] or re.sub(r"\W", "", paper["title"].casefold())
                        if key not in seen:
                            seen[key] = paper
                            papers.append(paper)
                        elif not seen[key]["excerpt"] and paper["excerpt"]:
                            seen[key].update(paper)
                    notes.append(f"{source} 返回 {len(rows)} 条。")
                except Exception as exc:
                    notes.append(f"{source} 检索未完成（{getattr(exc,'code',type(exc).__name__)}）。")
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
    else:
        notes.append("本轮未发起联网检索。")
    for i, paper in enumerate(papers, 1):
        paper["id"] = "R"+str(i)
    return papers, notes


def citation(p):
    return " · ".join(filter(None, ["["+p["id"]+"] "+p["title"], p["authors"], p["year"],
                                    p.get("journal"), "https://doi.org/"+p["doi"] if p["doi"] else p.get("file"),
                                    p["source"], p["level"]]))


def bibliography(folder, papers, notes, cfg):
    md = ["# 文献证据", "检索词　"+(cfg["query"] or "未启用"), *notes,
          "以下是候选资料。题录不能支持具体结论，摘要和节选需要回到原文核查。"]
    bib = []
    def tex(value):
        return re.sub(r"[#%&_{}$]", lambda m: "\\"+m[0], value.replace("\\", " "))
    for p in papers:
        md.extend(["## "+citation(p), p["excerpt"] or "无摘要，待查原文。"])
        fields = [f"  {k} = {{{tex(p[k])}}}" for k in ("title", "authors", "journal", "year", "doi") if p.get(k)]
        bib.append("@misc{"+p["id"]+",\n"+",\n".join(fields).replace("  authors = ", "  author = ")+"\n}\n")
    (folder/"references.bib").write_text("\n".join(bib), encoding="utf8")
    (folder/"library.json").write_text(json.dumps(papers, ensure_ascii=False, indent=2), encoding="utf8")
    (folder/"evidence.md").write_text("\n\n".join(md), encoding="utf8")
