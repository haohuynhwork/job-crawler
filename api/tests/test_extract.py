from pathlib import Path

from app.crawler.extract import discover_links, extract_jobs

BOARD = Path(__file__).parent.parent / "fixtures" / "demo-board"
BASE = "http://localhost:8000/demo-board/"


def test_extracts_jobposting_from_demo_page():
    html = (BOARD / "jobs" / "1.html").read_text()
    [job] = extract_jobs(html, BASE + "jobs/1.html")
    assert job.title == "Senior Backend Engineer (Go, Kafka)"
    assert job.company == "Sao Mai Fintech"
    assert job.city == "Ho Chi Minh"
    assert (job.salary_min, job.salary_max) == (40_000_000, 60_000_000)
    assert job.external_id == "DEMO-001"
    assert {"Go", "Kafka", "PostgreSQL", "Docker", "Kubernetes"} <= set(job.skills)
    assert job.url == BASE + "jobs/1.html"


def test_remote_job_without_location():
    [job] = extract_jobs((BOARD / "jobs" / "11.html").read_text(), BASE + "jobs/11.html")
    assert job.remote and job.city is None
    assert {"Rust", "C++"} <= set(job.skills)


def test_graph_and_list_jsonld_and_trailing_commas():
    html = """<script type="application/ld+json">
      {"@context":"https://schema.org","@graph":[
        {"@type":"Organization","name":"X"},
        {"@type":["JobPosting"],"title":"Dev","hiringOrganization":"Acme","description":"Python, FastAPI",}
      ]}</script>"""
    [job] = extract_jobs(html, "https://example.com/a")
    assert (job.title, job.company) == ("Dev", "Acme")
    assert {"Python", "FastAPI"} <= set(job.skills)


def test_ignores_pages_without_jobs():
    assert extract_jobs("<html><body>No structured data</body></html>", "https://x.test") == []


def test_discover_links_same_host_and_pattern():
    html = (BOARD / "index.html").read_text() + '<a href="https://evil.test/demo-board/jobs/9.html">x</a>'
    links = discover_links(html, BASE, r"/demo-board/jobs/\d+\.html$")
    assert links == [BASE + f"jobs/{i}.html" for i in range(1, 6)]
    nxt = discover_links(html, BASE, r"/demo-board/page-\d+\.html$")
    assert nxt == [BASE + "page-2.html"]
