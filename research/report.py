"""Text and Word exports. No external resources, includes or embedded HTML."""
import re
from .library import citation


def word(folder, md, status):
    from docx import Document
    from docx.shared import Mm, Pt, RGBColor
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin = sec.right_margin = Mm(23)
    sec.top_margin = sec.bottom_margin = Mm(22)
    for name, size in (("Normal", 10.5), ("Title", 20), ("Heading 1", 14), ("Heading 2", 12), ("Caption", 9)):
        style = doc.styles[name]
        style.font.name = "Calibri"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor(0,0,0)
        style.font.italic = False
        style.font.bold = name in ("Title","Heading 1","Heading 2")
        style.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "微软雅黑")
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.space_before = Pt(9 if "Heading" in name else 0)
        style.paragraph_format.line_spacing = 1.25
        for border in style.element.xpath(".//w:pBdr"):
            border.getparent().remove(border)
    sec.header.paragraphs[0].add_run("SELKIMI     /     RESEARCH                                          "+status).font.size = Pt(9)
    foot = sec.footer.paragraphs[0]
    foot.alignment = 2
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    foot._p.append(field)
    first = True
    for line in md.splitlines():
        line = re.sub(r"[\x00-\x08\x0b-\x1f\ufffe\uffff]", "", line.strip()).replace("**","").replace(chr(96),"")
        if not line:
            continue
        if line == "![图 1](figure.png)" and (folder/"figure.png").is_file():
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            p.add_run().add_picture(str(folder/"figure.png"), width=Mm(162))
        elif line.startswith("#"):
            style = "Title" if first else "Heading 2" if line.startswith("###") else "Heading 1"
            doc.add_paragraph(line.lstrip("# "),style=style)
            first = False
        elif line.startswith("图 1　"):
            doc.add_paragraph(line, style="Caption")
        else:
            doc.add_paragraph(line)
    doc.save(folder/"paper.docx")


def export(run, status):
    cfg, stages, result = run.cfg, run.stages, run.result
    topic = cfg["topic"]
    kind = "模拟数据演示" if cfg["demo"] else "数据分析" if result else "研究计划"
    note = "本例的 96 条记录来自固定随机种子的模拟过程，仅用于验证计算与排版。" if cfg["demo"] else ""
    if not result:
        note = "本轮未计算实验数据。下文的研究方法与预期图表均为计划。"
    plan = stages.get("design") or (
        "## 研究问题\n"+topic+"\n\n## 数据和对照\n"+
        (f"记录 {cfg['y']} 的单位、采样方法、独立重复和测量误差。" if result else
         "先定义一个主要终点及其单位。每行记录一个独立观察单位，保留样本编号、分组、测量值与缺失原因。")+
        "\n\n## 复核条件\n核实样本来源和纳排依据，确认独立性与分组方式。分析前固定比较基线、评价指标和失败判据。")
    (run.folder/"protocol.md").write_text(plan, encoding="utf8")
    heading = "模拟数据上的一元回归与均值基线比较" if cfg["demo"] else topic.splitlines()[0][:80]
    paper = stages.get("paper", "").strip()
    if paper:
        if not paper.startswith("#"):
            paper = "# "+paper
        first, _, rest = paper.partition("\n")
        parts = [first, note, rest]
    else:
        parts = ["# "+heading, note]
        if topic != heading and not cfg["demo"]:
            parts.append(topic)
        if not result:
            parts.extend([plan, "## 待补材料", "补齐原始数据与变量定义后再运行统计与绘图。"])
        elif cfg["demo"]:
            parts.extend(["## 实验目的", "比较两个模型在同一组留出样本上的预测误差。输入按 0.1 的步长从 0 增至 9.5，信号由线性项、截距和标准差为 0.92 的正态噪声相加得到。"])
        else:
            parts.extend(["## 数据来源", cfg["table"]+"。数据来源、变量含义及单位请与采集记录核对。"])
    if result:
        parts.extend(["## "+("计算记录" if paper else "方法与结果"), result["summary"].replace("\n", "\n\n"),
                      "![图 1](figure.png)", "图 1　"+result["caption"]])
    if run.papers:
        cited = set(re.findall(r"\[(R\d+)\]", paper))
        selected = [p for p in run.papers if not paper or p["id"] in cited]
        if selected:
            parts.append("## "+("文中引用" if paper else "待核对的候选资料"))
            parts.extend(citation(p) for p in selected)
    if run.issues:
        parts.extend(["## 待核查项", *run.issues])
    text = "\n\n".join(s for s in parts if s)
    (run.folder/"paper.md").write_text(text+"\n", encoding="utf8")
    word(run.folder, text, kind+"   /   "+status)
