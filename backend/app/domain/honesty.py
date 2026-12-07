"""Code-level checks that keep the AI honest. The model writes; these functions decide what survives.

- A requirement only counts if its quote really appears in the resume.
- A tailored bullet may reword and reorder, but may not add a number or a technology the original bullet
  (or, for technologies, the resume) doesn't have. If it does, the original bullet is used instead.
- A cover letter sentence that adds a number or a technology not in the resume is removed.
- The score is computed here, not by the model."""

import re

from app.domain.models import Requirement, Resume

# Technologies a recruiter would read as a claim. Mentioning one that isn't in the resume is a fabrication.
KNOWN_TECH = [
    "python", "django", "flask", "fastapi", "java", "spring", "kotlin", "swift", "objective-c", "c#", ".net", "asp.net",
    "c++", "golang", "go", "rust", "ruby", "rails", "php", "laravel", "symfony", "scala", "elixir", "perl",
    "vue", "nuxt", "angular", "svelte", "solid", "ember", "jquery", "gatsby", "remix", "astro",
    "react native", "flutter", "ionic", "electron", "redux", "graphql", "apollo", "trpc", "grpc", "websocket", "socket.io",
    "node.js", "express", "nestjs", "deno", "bun", "typescript", "javascript",
    "postgresql", "mysql", "mongodb", "redis", "elasticsearch", "cassandra", "dynamodb", "firebase", "supabase",
    "sqlite", "oracle", "sql server", "snowflake", "bigquery", "kafka", "rabbitmq", "prisma", "drizzle", "sequelize",
    "aws", "azure", "gcp", "google cloud", "kubernetes", "k8s", "terraform", "ansible", "docker", "jenkins",
    "github actions", "gitlab", "circleci", "vercel", "netlify", "heroku", "lambda", "serverless", "cloudflare",
    "tensorflow", "pytorch", "keras", "scikit-learn", "pandas", "numpy", "spark", "hadoop", "airflow",
    "openai", "anthropic", "gemini", "langchain", "llamaindex", "pinecone", "weaviate", "chroma", "pgvector",
    "hugging face", "huggingface", "rag", "vapi", "groq", "ollama",
    "jest", "cypress", "playwright", "selenium", "mocha", "vitest", "storybook",
    "tailwind", "material ui", "chakra", "bootstrap", "sass", "webpack", "vite",
    "shopify", "wordpress", "salesforce", "stripe", "twilio", "figma", "jira",
    "next.js", "react", "clerk", "nextauth", "oauth2", "jwt", "mongoose", "pinecone",
]
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("’", "'").replace("“", '"').replace("”", '"')).strip().lower()


def numbers(text: str) -> set[str]:
    return {m.replace(",", "") for m in _NUM.findall(text)}


def _tech_in(text: str) -> set[str]:
    t = " " + norm(text) + " "
    found = set()
    for term in KNOWN_TECH:
        # whole-word match; "go" must not match "good", "react" must not match "reaction"
        if re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", t):
            found.add(term)
    # "node" alone is how people write Node.js
    if re.search(r"(?<![a-z0-9])node(?![a-z0-9.])", t):
        found.add("node.js")
    if "next.js" in found or re.search(r"(?<![a-z0-9])nextjs(?![a-z0-9])", t):
        found.add("next.js")
    return found


def resume_tech(resume: Resume) -> set[str]:
    return _tech_in(resume.as_text())


def new_tech(text: str, allowed: set[str]) -> set[str]:
    """Technologies the text mentions that aren't allowed. 'go' is too ambiguous in prose, so it's ignored."""
    return {t for t in _tech_in(text) - allowed if t not in {"go", "solid", "spring", "rust"}}


def quote_in(quote: str | None, source: str) -> bool:
    q = norm((quote or "").strip(' "'))
    return len(q) >= 3 and q in norm(source)


def check_bullet(original: str, rewrite: str, allowed_tech: set[str]) -> tuple[bool, str]:
    """(ok, reason). A rewrite may only use numbers from its own original bullet and tech from the resume."""
    if not rewrite.strip():
        return False, "empty rewrite"
    extra_nums = numbers(rewrite) - numbers(original)
    if extra_nums:
        return False, f"added numbers {sorted(extra_nums)}"
    extra_tech = new_tech(rewrite, allowed_tech | _tech_in(original))
    if extra_tech:
        return False, f"added technologies {sorted(extra_tech)}"
    if len(rewrite) > max(320, len(original) * 1.8):
        return False, "rewrite much longer than the original"
    return True, ""


def clean_letter(letter: str, resume: Resume, job_text: str) -> tuple[str, list[str]]:
    """Remove sentences that claim numbers or technologies the resume doesn't have.
    The job's own technologies may be named only in a sentence that doesn't claim experience with them."""
    allowed_nums = numbers(resume.as_text()) | numbers(job_text)
    allowed_tech = resume_tech(resume)
    kept, notes = [], []
    for para in [p for p in letter.split("\n") if p.strip()]:
        out = []
        for sent in re.split(r"(?<=[.!?])\s+", para.strip()):
            bad_nums = numbers(sent) - allowed_nums
            bad_tech = new_tech(sent, allowed_tech)
            if bad_nums or bad_tech:
                notes.append(f"Removed a sentence with claims not in your resume: {sorted(bad_nums | bad_tech)}")
                continue
            out.append(sent)
        if out:
            kept.append(" ".join(out))
    return "\n\n".join(kept), notes


def verify_requirements(reqs: list[Requirement], resume: Resume) -> list[Requirement]:
    text = resume.as_text()
    out = []
    for r in reqs:
        ok = r.verdict != "no" and quote_in(r.quote, text)
        out.append(r.model_copy(update={
            "verified": ok,
            "verdict": r.verdict if ok or r.verdict == "no" else "no",
            "quote": r.quote if ok else None,
        }))
    return out


WEIGHT = {"must": 3, "nice": 1}
CREDIT = {"yes": 1.0, "partial": 0.5, "no": 0.0}
MISSING_MUST_CAP = 69


def score(reqs: list[Requirement]) -> tuple[int, bool]:
    """Deterministic: must = 3 points, nice = 1, partial counts half; a missing must-have caps at 69."""
    total = sum(WEIGHT[r.importance] for r in reqs)
    if not total:
        return 0, False
    earned = sum(WEIGHT[r.importance] * CREDIT[r.verdict] for r in reqs)
    raw = round(100 * earned / total)
    missing_must = any(r.importance == "must" and r.verdict == "no" for r in reqs)
    if missing_must and raw > MISSING_MUST_CAP:
        return MISSING_MUST_CAP, True
    return raw, False
