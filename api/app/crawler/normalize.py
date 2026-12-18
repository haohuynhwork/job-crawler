"""Normalization helpers: salaries (VN and USD formats), skills, cities, text."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

USD_TO_VND = 25_500  # rough, for comparing ranges; good enough for filtering

# ---- text ----


def fold(s: str) -> str:
    """Lowercase and strip Vietnamese diacritics: "Hồ Chí Minh" -> "ho chi minh"."""
    s = s.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s).strip().lower()


def clean_html(html: str) -> str:
    """Very small HTML → text for descriptions embedded in JSON-LD."""
    text = re.sub(r"<(br|/p|/li|/h\d)\s*/?>", "\n", html, flags=re.I)
    text = re.sub(r"<li[^>]*>", "• ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


# ---- salary ----


@dataclass(frozen=True)
class Salary:
    min_vnd: int | None
    max_vnd: int | None
    negotiable: bool = False

    @property
    def known(self) -> bool:
        return self.min_vnd is not None or self.max_vnd is not None


NEGOTIABLE = ("thoa thuan", "negotiable", "competitive", "canh tranh")
# thousands-grouped first ("20,000,000", "20.000.000"), then plain/decimal ("1.5")
_NUM = r"(\d{1,3}(?:[.,]\d{3})+(?![\d])|\d+(?:[.,]\d+)?)"


def _to_float(s: str) -> float:
    # "1.500" (VN thousands) vs "1.5" (decimal): 3 digits after the separator = thousands
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", s):
        return float(re.sub(r"[.,]", "", s))
    return float(s.replace(",", "."))


def parse_salary(text: str | None) -> Salary:
    """Parse free-text salaries common on Vietnamese job boards (monthly).

    "15 - 25 triệu" -> 15M..25M VND     "Up to 30tr" -> ..30M
    "Từ 20 triệu"   -> 20M..            "$1,500 - $2,500" -> USD converted
    "Thỏa thuận"    -> negotiable       "20,000,000 VND" -> 20M
    """
    if not text:
        return Salary(None, None)
    t = fold(text)
    if any(w in t for w in NEGOTIABLE):
        return Salary(None, None, negotiable=True)

    usd = "$" in text or "usd" in t
    nums = [_to_float(n) for n in re.findall(_NUM, t.replace(" ", " "))]
    if not nums:
        return Salary(None, None)

    def scale(x: float) -> int:
        if usd:
            return round(x * USD_TO_VND)
        if re.search(r"\b(trieu|tr|m)\b|\d(tr|m)\b", t) and x < 1_000:
            return round(x * 1_000_000)
        return round(x)  # already in VND, e.g. 20,000,000

    lo_hi = [scale(n) for n in nums[:2]]
    if re.search(r"\b(up to|toi da|toi|den|max)\b", t) and len(lo_hi) == 1:
        return Salary(None, lo_hi[0])
    if re.search(r"\b(tu|from|min|tren|over)\b", t) and len(lo_hi) == 1:
        return Salary(lo_hi[0], None)
    if len(lo_hi) == 1:
        return Salary(lo_hi[0], lo_hi[0])
    lo, hi = sorted(lo_hi)
    return Salary(lo, hi)


def salary_from_jsonld(base: object) -> Salary:
    """schema.org baseSalary: MonetaryAmount with QuantitativeValue (min/max/value, unitText)."""
    if not isinstance(base, dict):
        return parse_salary(str(base)) if base else Salary(None, None)
    currency = str(base.get("currency", "VND")).upper()
    value = base.get("value", {})
    if not isinstance(value, dict):
        value = {"value": value}
    unit = str(value.get("unitText", "MONTH")).upper()
    rate = USD_TO_VND if currency == "USD" else 1
    per_month = {"YEAR": 1 / 12, "MONTH": 1, "WEEK": 4.33, "DAY": 22, "HOUR": 176}.get(unit, 1)

    def conv(x: object) -> int | None:
        try:
            return round(float(x) * rate * per_month)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None

    lo, hi = conv(value.get("minValue")), conv(value.get("maxValue"))
    if lo is None and hi is None:
        lo = hi = conv(value.get("value"))
    return Salary(lo, hi)


# ---- skills ----

# canonical name -> extra aliases (matched on folded text, word boundaries)
SKILLS: dict[str, tuple[str, ...]] = {
    "JavaScript": ("javascript", "js", "es6"),
    "TypeScript": ("typescript", "ts"),
    "React": ("react", "reactjs", "react.js"),
    "Next.js": ("next.js", "nextjs"),
    "Vue": ("vue", "vuejs", "vue.js"),
    "Angular": ("angular",),
    "Node.js": ("node.js", "nodejs", "node"),
    "NestJS": ("nestjs", "nest.js"),
    "Python": ("python",),
    "FastAPI": ("fastapi",),
    "Django": ("django",),
    "Java": ("java",),
    "Spring Boot": ("spring boot", "springboot", "spring"),
    "Go": ("golang", "go"),
    "PHP": ("php",),
    "Laravel": ("laravel",),
    "C#": ("c#", ".net", "dotnet", "asp.net"),
    "C++": ("c++",),
    "Rust": ("rust",),
    "Flutter": ("flutter",),
    "Dart": ("dart",),
    "Kotlin": ("kotlin",),
    "Swift": ("swift", "ios"),
    "PostgreSQL": ("postgresql", "postgres"),
    "MySQL": ("mysql",),
    "MongoDB": ("mongodb", "mongo"),
    "Redis": ("redis",),
    "Elasticsearch": ("elasticsearch", "elastic"),
    "Kafka": ("kafka",),
    "RabbitMQ": ("rabbitmq",),
    "Docker": ("docker",),
    "Kubernetes": ("kubernetes", "k8s"),
    "AWS": ("aws", "amazon web services"),
    "GCP": ("gcp", "google cloud"),
    "Azure": ("azure",),
    "Terraform": ("terraform",),
    "Linux": ("linux",),
    "GraphQL": ("graphql",),
    "SQL": ("sql",),
    "Git": ("git",),
    "Figma": ("figma",),
    "Machine Learning": ("machine learning", "ml", "deep learning"),
    "LLM": ("llm", "openai", "langchain", "rag"),
}

# Ambiguous short aliases only count when surrounded by tech context
_AMBIGUOUS = {"go", "node", "ts", "js", "spring", "swift", "rust", "dart", "ml", "git", "sql"}
_PATTERNS = {
    canon: [re.compile(rf"(?<![\w.+#]){re.escape(a)}(?![\w+#])") for a in aliases]
    for canon, aliases in SKILLS.items()
}


def detect_skills(*texts: str) -> list[str]:
    """Canonical skills mentioned in the texts.

    Short ambiguous aliases ("go", "node", "ts", "swift"...) only count in a
    list-like context — next to , / ( ) "and" "và" — so "let's go" or
    "swift onboarding" don't add skills, but "Go, Rust" and "(Node)" do.
    """
    t = fold(" ".join(texts))
    found = []
    for canon, pats in _PATTERNS.items():
        for alias, pat in zip(SKILLS[canon], pats, strict=True):
            if alias in _AMBIGUOUS:
                a = re.escape(alias)
                listy = (
                    rf"(?:[,/(|]\s*{a}(?![\w+#])|(?<![\w.+#]){a}\s*[,/)|]"
                    rf"|\b(?:and|va)\s+{a}\b|\b{a}\s+(?:and|va)\b)"
                )
                if re.search(listy, t):
                    found.append(canon)
                    break
                continue
            if pat.search(t):
                found.append(canon)
                break
    return found


# ---- cities ----

CITIES = {
    "Ho Chi Minh": ("ho chi minh", "hcm", "hcmc", "tp.hcm", "tphcm", "sai gon", "saigon"),
    "Ha Noi": ("ha noi", "hanoi", "hn"),
    "Da Nang": ("da nang", "danang"),
    "Can Tho": ("can tho",),
    "Hai Phong": ("hai phong",),
}


def normalize_city(text: str | None) -> str | None:
    if not text:
        return None
    t = fold(text)
    for canon, aliases in CITIES.items():
        if any(re.search(rf"(?<![a-z]){re.escape(a)}(?![a-z])", t) for a in aliases):
            return canon
    return text.strip() or None
