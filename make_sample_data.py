"""Generate dummy resumes in resumes/ as PDF, DOCX and TXT.

All people below are fictional. Run once:  python make_sample_data.py
"""

from pathlib import Path

import docx
from fpdf import FPDF

OUT = Path(__file__).parent / "resumes"

RESUMES = {
    "resume_john_doe.pdf": {
        "name": "John Doe",
        "title": "Senior Backend Engineer",
        "contact": "john.doe@example.com | Bengaluru, India",
        "summary": "Backend engineer with 7 years of experience building scalable APIs and data pipelines in Python and Go.",
        "experience": [
            ("Senior Backend Engineer, FinCore Labs (2021 - Present)", [
                "Designed Python/FastAPI microservices handling 12k requests per second.",
                "Led migration from a monolith to event-driven services on Kafka.",
                "Mentored 4 junior engineers; introduced code review guidelines.",
            ]),
            ("Software Engineer, ShopNest (2018 - 2021)", [
                "Built order-processing pipelines in Python and Celery.",
                "Reduced PostgreSQL query latency by 40% through indexing and caching.",
            ]),
        ],
        "skills": "Python, Go, FastAPI, Django, PostgreSQL, Redis, Kafka, Docker, Kubernetes, AWS",
        "education": "B.Tech Computer Science, NIT Trichy (2018)",
    },
    "resume_priya_sharma.pdf": {
        "name": "Priya Sharma",
        "title": "Data Scientist",
        "contact": "priya.sharma@example.com | Pune, India",
        "summary": "Data scientist with 5 years of experience in machine learning, NLP and experimentation.",
        "experience": [
            ("Data Scientist, HealthAxis (2022 - Present)", [
                "Built NLP models in Python (PyTorch, Hugging Face) to triage patient notes.",
                "Deployed models with MLflow and SageMaker; cut manual review time by 35%.",
            ]),
            ("Analyst, RetailIQ (2019 - 2022)", [
                "Designed A/B tests and demand forecasting models using pandas and scikit-learn.",
                "Built Tableau dashboards for 20+ regional managers.",
            ]),
        ],
        "skills": "Python, SQL, pandas, scikit-learn, PyTorch, Transformers, MLflow, Tableau, Statistics",
        "education": "M.Sc. Statistics, University of Pune (2019)",
    },
    "resume_carlos_mendez.pdf": {
        "name": "Carlos Mendez",
        "title": "Frontend Developer",
        "contact": "carlos.mendez@example.com | Remote",
        "summary": "Frontend developer focused on accessible, high-performance web apps with React and TypeScript.",
        "experience": [
            ("Frontend Developer, BrightPixel Studio (2020 - Present)", [
                "Built a design system in React and Storybook used by 6 product teams.",
                "Improved Lighthouse performance scores from 62 to 95.",
            ]),
            ("Junior Web Developer, Webcraft (2018 - 2020)", [
                "Developed marketing sites with Next.js and Tailwind CSS.",
            ]),
        ],
        "skills": "JavaScript, TypeScript, React, Next.js, Redux, Tailwind CSS, Jest, Cypress, Figma",
        "education": "B.Sc. Information Technology, Universidad de Guadalajara (2018)",
    },
    "resume_aisha_khan.docx": {
        "name": "Aisha Khan",
        "title": "DevOps Engineer",
        "contact": "aisha.khan@example.com | Hyderabad, India",
        "summary": "DevOps engineer with 6 years automating cloud infrastructure and CI/CD.",
        "experience": [
            ("DevOps Engineer, CloudNimbus (2021 - Present)", [
                "Managed 300+ node Kubernetes clusters on AWS EKS with Terraform.",
                "Wrote Python and Bash automation for incident response, saving 10 hours a week.",
            ]),
            ("Systems Engineer, NetSphere (2018 - 2021)", [
                "Built Jenkins and GitHub Actions pipelines for 40 services.",
            ]),
        ],
        "skills": "AWS, Terraform, Kubernetes, Docker, Ansible, Jenkins, GitHub Actions, Python, Bash, Prometheus",
        "education": "B.E. Electronics, Osmania University (2018)",
    },
    "resume_michael_chen.docx": {
        "name": "Michael Chen",
        "title": "Product Manager",
        "contact": "michael.chen@example.com | Singapore",
        "summary": "Product manager with 8 years of experience shipping B2B SaaS products.",
        "experience": [
            ("Senior Product Manager, LedgerLoop (2020 - Present)", [
                "Owned the invoicing product line; grew ARR from $4M to $11M.",
                "Ran discovery interviews with 60+ customers per quarter.",
            ]),
            ("Product Manager, TaskHive (2016 - 2020)", [
                "Launched mobile app with 200k downloads in first year.",
            ]),
        ],
        "skills": "Product strategy, Roadmapping, SQL, Jira, Amplitude, User research, Agile/Scrum",
        "education": "MBA, National University of Singapore (2016)",
    },
    "resume_emily_watson.docx": {
        "name": "Emily Watson",
        "title": "Machine Learning Engineer",
        "contact": "emily.watson@example.com | London, UK",
        "summary": "ML engineer specialising in LLM applications, retrieval-augmented generation and MLOps.",
        "experience": [
            ("ML Engineer, Lexica AI (2022 - Present)", [
                "Built RAG pipelines in Python with LangChain, FAISS and Cohere embeddings.",
                "Implemented LLM tool-calling agents for document workflows.",
            ]),
            ("Software Engineer, DataForge (2019 - 2022)", [
                "Developed Spark ETL jobs in Scala and Python on Databricks.",
            ]),
        ],
        "skills": "Python, PyTorch, LangChain, FAISS, LLMs, Spark, Scala, Docker, GCP",
        "education": "M.Sc. Computer Science, Imperial College London (2019)",
    },
    "resume_rahul_verma.txt": {
        "name": "Rahul Verma",
        "title": "Java Developer",
        "contact": "rahul.verma@example.com | Noida, India",
        "summary": "Java developer with 4 years of experience in Spring Boot microservices for banking.",
        "experience": [
            ("Java Developer, TrustBank Tech (2021 - Present)", [
                "Built payment microservices with Spring Boot and Hibernate.",
                "Wrote JUnit and Mockito tests, raising coverage to 85%.",
            ]),
            ("Associate Engineer, InfoServe (2020 - 2021)", [
                "Maintained legacy J2EE applications and Oracle stored procedures.",
            ]),
        ],
        "skills": "Java, Spring Boot, Hibernate, Oracle, MySQL, Maven, JUnit, REST APIs, Microservices",
        "education": "B.Tech Information Technology, AKTU (2020)",
    },
    "resume_sofia_rossi.txt": {
        "name": "Sofia Rossi",
        "title": "UX Designer",
        "contact": "sofia.rossi@example.com | Milan, Italy",
        "summary": "UX designer with 6 years of experience in user research and interaction design.",
        "experience": [
            ("Lead UX Designer, Moda Digitale (2021 - Present)", [
                "Redesigned checkout flow, lifting conversion by 18%.",
                "Ran usability studies and maintained the Figma component library.",
            ]),
            ("UX Designer, Studio Verde (2018 - 2021)", [
                "Designed mobile banking app used by 1M+ customers.",
            ]),
        ],
        "skills": "Figma, Sketch, User research, Prototyping, Usability testing, HTML, CSS, Accessibility (WCAG)",
        "education": "M.A. Interaction Design, Politecnico di Milano (2018)",
    },
}


def as_text(r: dict) -> str:
    lines = [r["name"].upper(), r["title"], r["contact"], "", "SUMMARY", r["summary"], "", "EXPERIENCE"]
    for role, bullets in r["experience"]:
        lines.append(role)
        lines += [f"- {b}" for b in bullets]
        lines.append("")
    lines += ["SKILLS", r["skills"], "", "EDUCATION", r["education"]]
    return "\n".join(lines) + "\n"


def write_pdf(path: Path, r: dict) -> None:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_margins(18, 18)
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 10, r["name"], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 6, r["title"], new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, r["contact"], new_x="LMARGIN", new_y="NEXT")

    def section(title: str) -> None:
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 13)
        pdf.cell(0, 8, title, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 11)

    section("Summary")
    pdf.multi_cell(0, 6, r["summary"], new_x="LMARGIN", new_y="NEXT")
    section("Experience")
    for role, bullets in r["experience"]:
        pdf.set_font("Helvetica", "B", 11)
        pdf.multi_cell(0, 6, role, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 11)
        for b in bullets:
            pdf.multi_cell(0, 6, f"- {b}", new_x="LMARGIN", new_y="NEXT")
    section("Skills")
    pdf.multi_cell(0, 6, r["skills"], new_x="LMARGIN", new_y="NEXT")
    section("Education")
    pdf.multi_cell(0, 6, r["education"], new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))


def write_docx(path: Path, r: dict) -> None:
    d = docx.Document()
    d.add_heading(r["name"], level=0)
    d.add_paragraph(f"{r['title']}\n{r['contact']}")
    d.add_heading("Summary", level=1)
    d.add_paragraph(r["summary"])
    d.add_heading("Experience", level=1)
    for role, bullets in r["experience"]:
        d.add_paragraph(role).runs[0].bold = True
        for b in bullets:
            d.add_paragraph(b, style="List Bullet")
    d.add_heading("Skills", level=1)
    d.add_paragraph(r["skills"])
    d.add_heading("Education", level=1)
    d.add_paragraph(r["education"])
    d.save(str(path))


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for filename, r in RESUMES.items():
        path = OUT / filename
        if path.suffix == ".pdf":
            write_pdf(path, r)
        elif path.suffix == ".docx":
            write_docx(path, r)
        else:
            path.write_text(as_text(r), encoding="utf-8")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
