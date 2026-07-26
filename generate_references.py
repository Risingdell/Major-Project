from docx import Document
from docx.shared import Pt, RGBColor
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

def add_hyperlink(paragraph, text, url):
    part = paragraph.part
    r_id = part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)

    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")

    rStyle = OxmlElement("w:rStyle")
    rStyle.set(qn("w:val"), "Hyperlink")
    rPr.append(rStyle)

    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    rPr.append(color)

    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rPr.append(u)

    new_run.append(rPr)

    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)

    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)
    return hyperlink

papers = [
    ("1.", "Polyglot data management: state of the art & open challenges",
     "https://dl.acm.org/doi/10.14778/3554821.3554891",
     "Proceedings of the VLDB Endowment, Vol 15, 2022"),

    ("2.", "A Comparative Performance Evaluation of Multi-Model NoSQL Databases and Polyglot Persistence",
     "https://dl.acm.org/doi/10.1145/3555776.3577645",
     "ACM/SIGAPP Symposium on Applied Computing, 2023"),

    ("3.", "Query strategies on polyglot persistence in microservices",
     "https://dl.acm.org/doi/10.1145/3167132.3167316",
     "ACM Symposium on Applied Computing, 2018"),

    ("4.", "NoSQL database systems: a survey and decision guidance",
     "https://dl.acm.org/doi/abs/10.1007/s00450-016-0334-3",
     "Computer Science Research & Development, Springer"),

    ("5.", "Federated database systems for managing distributed, heterogeneous, and autonomous databases",
     "https://dl.acm.org/doi/10.1145/96602.96604",
     "ACM Computing Surveys"),

    ("6.", "Automatic Partitioning of Database Applications",
     "https://dl.acm.org/doi/10.14778/2350229.2350262",
     "Proceedings of the VLDB Endowment, 2012"),

    ("7.", "Dalton: Learned Partitioning for Distributed Data Streams",
     "https://dl.acm.org/doi/10.14778/3570690.3570699",
     "VLDB Endowment, Vol 16, 2023"),

    ("8.", "Clay: Fine-grained Adaptive Partitioning for General Database Schemas",
     "https://dl.acm.org/doi/abs/10.14778/3025111.3025125",
     "VLDB Endowment, Vol 10"),

    ("9.", "A Survey of Query Optimization in Large Language Models",
     "https://arxiv.org/abs/2412.17558",
     "arXiv, December 2024"),

    ("10.", "The Unreasonable Effectiveness of LLMs for Query Optimization",
     "https://arxiv.org/html/2411.02862v1",
     "arXiv, November 2024"),

    ("11.", "Can Large Language Models Be Query Optimizer for Relational Databases?",
     "https://arxiv.org/html/2502.05562v1",
     "arXiv, 2025"),

    ("12.", "Next-Generation Database Interfaces: A Survey of LLM-based Text-to-SQL",
     "https://arxiv.org/abs/2406.08426",
     "arXiv, June 2024"),

    ("13.", "From Natural Language to SQL: Review of LLM-based Text-to-SQL Systems",
     "https://arxiv.org/abs/2410.01066",
     "arXiv, October 2024"),

    ("14.", "Machine Learning for Databases: Foundations, Paradigms, and Open Problems",
     "https://dl.acm.org/doi/pdf/10.1145/3626246.3654686",
     "ACM, 2024"),

    ("15.", "Learning to Optimize Federated Queries",
     "https://dl.acm.org/doi/10.1145/3329859.3329873",
     "ACM Workshop on AI Techniques for Data Management, 2019"),
]

doc = Document()

# Title
title = doc.add_heading("MAESTRO / PLOYGLO-DB — Research Paper References", level=1)
title.runs[0].font.size = Pt(16)

doc.add_paragraph("The following 15 research papers are referenced for the conference paper on intelligent polyglot database management with hybrid LLM-based data partitioning.\n")

# Section headers
sections = {
    "Polyglot Persistence & Multi-Database Architecture": [1, 2, 3],
    "Database Selection & NoSQL Decision Guidance": [4, 5],
    "Intelligent / Learned Data Partitioning": [6, 7, 8],
    "LLM for Database Systems": [9, 10, 11, 12, 13],
    "Machine Learning for Databases (General)": [14, 15],
}

idx = 0
for section_title, paper_nums in sections.items():
    doc.add_heading(section_title, level=2)
    for _ in paper_nums:
        num, title_text, url, venue = papers[idx]
        p = doc.add_paragraph(style="List Number")
        p.clear()

        # Number
        run_num = p.add_run(f"{num}  ")
        run_num.bold = True
        run_num.font.size = Pt(11)

        # Hyperlink title
        add_hyperlink(p, title_text, url)

        # Venue on next line (indented)
        run_venue = p.add_run(f"\n       {venue}")
        run_venue.font.size = Pt(9)
        run_venue.font.color.rgb = RGBColor(0x60, 0x60, 0x60)
        run_venue.italic = True

        idx += 1
    doc.add_paragraph()

output_path = r"C:\Users\Dell\Documents\Placement-project\PLOYGLO-DB\Research_References.docx"
doc.save(output_path)
print(f"Saved: {output_path}")
