"""Generate the offline demo job board (fixtures/demo-board/) used by the
"demo" source and the tests. Run: uv run python fixtures/build_demo_board.py

Each job page embeds schema.org JobPosting JSON-LD like real boards do;
the listing pages link to them with pagination.
"""

import html
import json
from pathlib import Path

OUT = Path(__file__).parent / "demo-board"

JOBS = [
    (
        "Senior Backend Engineer (Go, Kafka)",
        "Sao Mai Fintech",
        "Ho Chi Minh",
        ("VND", 40e6, 60e6),
        "Xây dựng hệ thống thanh toán thời gian thực. Yêu cầu: Golang, Kafka, PostgreSQL, Docker, Kubernetes.",
    ),
    (
        "Frontend Developer (React, TypeScript)",
        "Lotus Commerce",
        "Ha Noi",
        ("VND", 20e6, 35e6),
        "Build our storefront with React, TypeScript, TanStack Query and Tailwind CSS. Next.js is a plus.",
    ),
    (
        "Kỹ sư Java Spring Boot",
        "Ngân hàng Phương Nam",
        "Ho Chi Minh",
        ("VND", 30e6, 50e6),
        "Phát triển hệ thống core banking. Java, Spring Boot, Oracle/PostgreSQL, RabbitMQ, Kafka.",
    ),
    (
        "Python Data Engineer",
        "Mekong Analytics",
        "Can Tho",
        ("USD", 1500, 2500),
        "Pipelines with Python, FastAPI, Airflow and PostgreSQL. Experience with Elasticsearch is a plus.",
    ),
    (
        "Full-stack Engineer (Node.js / React)",
        "Bamboo Travel",
        "Da Nang",
        ("VND", 25e6, 40e6),
        "Node.js, NestJS, React, MongoDB, Redis. You will own features end to end.",
    ),
    (
        "DevOps Engineer",
        "CloudViet",
        "Ho Chi Minh",
        ("VND", 35e6, 55e6),
        "AWS, Terraform, Kubernetes, Docker, Linux, CI/CD with GitHub Actions.",
    ),
    (
        "Mobile Developer (Flutter)",
        "Phở Delivery",
        "Ho Chi Minh",
        None,
        "Phát triển ứng dụng Flutter / Dart cho hàng triệu người dùng. Lương thỏa thuận.",
    ),
    (
        "PHP Laravel Developer",
        "Hanoi Digital Agency",
        "Ha Noi",
        ("VND", 15e6, 25e6),
        "Laravel, PHP 8, MySQL, Vue.js. Work on e-commerce and CMS projects.",
    ),
    (
        "Machine Learning Engineer (LLM)",
        "Saigon AI Lab",
        "Ho Chi Minh",
        ("USD", 2500, 4000),
        "Fine-tune and serve LLMs. Python, FastAPI, RAG, vector search, Docker.",
    ),
    (
        "Junior Frontend Developer",
        "Sen Vàng Software",
        "Da Nang",
        ("VND", 10e6, 15e6),
        "HTML, CSS, JavaScript, React. Mentorship from senior engineers.",
    ),
    (
        "Rust Systems Engineer (Remote)",
        "Delta Labs",
        None,
        ("USD", 3000, 5000),
        "High-performance trading infrastructure in Rust and C++, Linux, Kafka. Fully remote.",
    ),
    (
        "Kỹ sư Kiểm thử Tự động (QA Automation)",
        "Hải Phòng Logistics",
        "Hai Phong",
        ("VND", 18e6, 28e6),
        "Viết test tự động với Python, Selenium, Playwright. Làm việc với đội Java Spring Boot.",
    ),
]

CITY_VI = {
    "Ho Chi Minh": "TP. Hồ Chí Minh",
    "Ha Noi": "Hà Nội",
    "Da Nang": "Đà Nẵng",
    "Can Tho": "Cần Thơ",
    "Hai Phong": "Hải Phòng",
}
PER_PAGE = 5


def page(title: str, body: str, jsonld: dict | None = None) -> str:
    ld = (
        f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>'
        if jsonld
        else ""
    )
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>{html.escape(title)}</title>{ld}
<style>body{{font-family:system-ui;max-width:720px;margin:2rem auto;padding:0 1rem;color:#2a1a0e;background:#fef3e2}}
a{{color:#d4621a}}.job{{padding:1rem 0;border-bottom:1px solid #efd2a8}}</style></head>
<body><p><a href="/demo-board/">ViecLam Demo Board</a> — a fake job board for the crawler</p>{body}</body></html>"""


def main() -> None:
    (OUT / "jobs").mkdir(parents=True, exist_ok=True)
    for i, (title, company, city, sal, desc) in enumerate(JOBS, 1):
        ld = {
            "@context": "https://schema.org",
            "@type": "JobPosting",
            "title": title,
            "description": f"<p>{html.escape(desc)}</p>",
            "identifier": {"@type": "PropertyValue", "name": company, "value": f"DEMO-{i:03d}"},
            "datePosted": f"2026-12-{(i % 9) + 1:02d}",
            "validThrough": "2027-02-28",
            "employmentType": "FULL_TIME",
            "hiringOrganization": {"@type": "Organization", "name": company},
        }
        if city:
            ld["jobLocation"] = {
                "@type": "Place",
                "address": {
                    "@type": "PostalAddress",
                    "addressLocality": CITY_VI[city],
                    "addressCountry": "VN",
                },
            }
        else:
            ld["jobLocationType"] = "TELECOMMUTE"
            ld["applicantLocationRequirements"] = {"@type": "Country", "name": "Vietnam"}
        if sal:
            cur, lo, hi = sal
            ld["baseSalary"] = {
                "@type": "MonetaryAmount",
                "currency": cur,
                "value": {"@type": "QuantitativeValue", "minValue": lo, "maxValue": hi, "unitText": "MONTH"},
            }
        (OUT / "jobs" / f"{i}.html").write_text(
            page(
                f"{title} — {company}",
                f"<h1>{html.escape(title)}</h1><p>{html.escape(company)}</p><p>{html.escape(desc)}</p>",
                ld,
            ),
            encoding="utf-8",
        )

    pages = [JOBS[i : i + PER_PAGE] for i in range(0, len(JOBS), PER_PAGE)]
    for p, chunk in enumerate(pages, 1):
        items = "".join(
            f'<div class="job"><a href="/demo-board/jobs/{(p - 1) * PER_PAGE + k}.html">{html.escape(t)}</a>'
            f" — {html.escape(c)}</div>"
            for k, (t, c, *_rest) in enumerate(chunk, 1)
        )
        nav = f'<p><a href="/demo-board/page-{p + 1}.html">Next page →</a></p>' if p < len(pages) else ""
        name = "index.html" if p == 1 else f"page-{p}.html"
        (OUT / name).write_text(
            page(f"Jobs — page {p}", f"<h1>Việc làm IT</h1>{items}{nav}"), encoding="utf-8"
        )
    print(f"wrote {len(JOBS)} jobs, {len(pages)} listing pages to {OUT}")


if __name__ == "__main__":
    main()
