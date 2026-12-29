"""Code-level checks that keep the AI honest. The model writes; these functions decide what survives.

- A requirement only counts if its quote really appears in the resume.
- A tailored bullet may reword and reorder, but may not add a number or a technology the original bullet
  (or, for technologies, the resume) doesn't have. If it does, the original bullet is used instead.
- A cover letter sentence that adds a number, technology, employer, degree or leadership claim is removed.
- The score is computed here, not by the model."""

import re
import unicodedata
from functools import lru_cache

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
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?(?:[kmb]\b)?", re.I)
_NUM_WORDS = {"two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
              "eleven": "11", "twelve": "12", "fifteen": "15", "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50",
              "dozen": "dozen", "hundred": "hundred", "thousand": "thousand", "million": "million", "billion": "billion"}
_WORD_NUM = re.compile(r"\b(" + "|".join(_NUM_WORDS) + r")s?\b", re.I)

# Other ways people write the names in KNOWN_TECH.
_ALIASES = [(re.compile(r"(?<![a-z0-9])" + a + r"(?![a-z0-9])"), b) for a, b in (
    (r"react\.?js", "react"), (r"node ?js", "node.js"), (r"next ?js", "next.js"), (r"vue\.?js", "vue"), (r"angular\.?js", "angular"),
    (r"express\.?js", "express"), (r"nest\.js", "nestjs"), (r"postgres", "postgresql"), (r"mongo(?: ?db)?", "mongodb"),
    (r"k8s", "kubernetes"), (r"tailwind ?css", "tailwind"))]

# Claims without a digit or a technology: allowed only when the resume makes the same kind of claim.
_CLAIMS = {
    "leading people": re.compile(r"\b(?:led|lead|leading|manag(?:ed|e|ing)|headed|heading|supervis(?:ed|e|ing))\b[^.!?]{0,40}\b(?:teams?|engineers|developers|people|department|staff)\b", re.I),
    "a doctorate": re.compile(r"\b(?:ph\.?\s?d|doctorate)\b", re.I),
    "a master's degree": re.compile(r"\b(?:master['’]?s|m\.?sc|mba)\b", re.I),
    "a certification": re.compile(r"\bcertifi(?:ed|cations?|cates?)\b", re.I),
}
_EMPLOYER = re.compile(r"\b(?:[Aa]t|[Ww]orked (?:for|with)|[Ee]mployed by|[Jj]oined)\s+([A-Z][\w&-]*)")
_FIRST_PERSON = re.compile(r"\b(?:i|my|me|we|our)\b", re.I)
_YEARS = re.compile(r"(\d+)\s*\+?\s*(?:-\s*\d+\s*)?years?", re.I)


# Models like typographic characters (non-breaking hyphens, narrow spaces) that quotes and the PDF font don't have.
_PLAIN = str.maketrans({**dict.fromkeys("\u2010\u2011\u2012\u2013\u2212", "-"), **dict.fromkeys("\u2018\u2019\u201a\u2032", "'"),
                        **dict.fromkeys("\u201c\u201d\u201e\u2033", '"'), **dict.fromkeys("\u2022\u2023\u25aa\u00b7", "-"),
                        "\u2026": "...", "\u2192": "->", "\u2248": "~", "\u2265": ">=", "\u2264": "<="})


def plain(text: str) -> str:
    """The same text with ordinary hyphens, quotes and spaces, and no invisible characters. Line breaks stay."""
    text = re.sub(r"[ \u00a0\u2009\u202f]*[\u2014\u2015][ \u00a0\u2009\u202f]*", " - ", text)  # "stack\u2014key" must not become "stack-key"
    text = "".join(" " if unicodedata.category(c) == "Zs" else c for c in text.translate(_PLAIN))
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", plain(text)).strip().lower()


def numbers(text: str) -> set[str]:
    """Every number, written in digits or in words."""
    return {m.replace(",", "").lower() for m in _NUM.findall(text)} | {_NUM_WORDS[m.lower()] for m in _WORD_NUM.findall(text)}


_RANK = re.compile(r"\b(?:senior|sr\.?|lead|principal|staff|head|director|chief|manager|architect)(?=\s)\s*", re.I)


def drop_unearned_rank(headline: str, resume: Resume) -> str:
    """The job may be for a "Senior" engineer; the headline says so only if one of the candidate's own titles does."""
    titles = " ".join([resume.headline, *(e.title for e in resume.experience)]).lower()
    return _RANK.sub(lambda m: m.group(0) if re.search(r"\b" + re.escape(m.group(0).strip().lower().rstrip(".")) + r"\b", titles) else "", headline).strip()


def claims_senior(text: str, resume: Resume) -> bool:
    return bool(re.search(r"\b(?:senior|principal)\b", text, re.I)) and not re.search(r"\b(?:senior|principal)\b", resume.as_text(), re.I)


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _years(text: str) -> int:
    """The most years mentioned, in digits or in words."""
    digits = _WORD_NUM.sub(lambda m: _NUM_WORDS[m.group(1).lower()], text)
    return max((int(y) for y in _YEARS.findall(digits)), default=0)


def unsupported_claims(text: str, source: str, company: str = "") -> set[str]:
    """Team leadership, degrees, certifications and employers that the source text (the resume) doesn't have."""
    out = {name for name, rx in _CLAIMS.items() if rx.search(text) and not rx.search(source)}
    # Employers come from the resume's entry lines ("Title | Company | ..."): "Google Lighthouse" in a bullet is not a job at Google.
    # Project lines list technologies there, so only the project's title counts.
    head, _, rest = source.partition("\nPROJECTS\n")
    projects, _, education = rest.partition("\nEDUCATION\n")
    entries = [x for x in (head + "\n" + education).split("\n") if " | " in x] + [x.split(" | ")[0] for x in projects.split("\n") if " | " in x]
    entries += _EMPLOYER.findall(source)
    known = "|".join(_squash(x) for x in [*entries, company])
    return out | {f"employer {m}" for m in _EMPLOYER.findall(text) if _squash(m) not in known}


# whole-word patterns, compiled once: a refresh checks about a thousand postings
_TECH_RX = {t: re.compile(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])") for t in KNOWN_TECH}


def _tech_in(text: str) -> set[str]:
    t = " " + norm(text) + " "
    for rx, name in _ALIASES:
        t = rx.sub(name, t)
    found = set()
    for term, rx in _TECH_RX.items():
        # whole-word match; "go" must not match "good", "react" must not match "reaction"
        if term in t and rx.search(t):  # the plain check first: it is much faster, and most terms are absent
            found.add(term)
    # "node" alone is how people write Node.js
    if re.search(r"(?<![a-z0-9])node(?![a-z0-9.])", t):
        found.add("node.js")
    if "next.js" in found or re.search(r"(?<![a-z0-9])nextjs(?![a-z0-9])", t):
        found.add("next.js")
    return found


def resume_tech(resume: Resume) -> set[str]:
    return set(_tech_in_cached(resume.as_text()))


@lru_cache(maxsize=64)
def _tech_in_cached(text: str) -> frozenset[str]:
    return frozenset(_tech_in(text))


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
    if claims := unsupported_claims(rewrite, original):
        return False, f"added claims {sorted(claims)}"
    if len(rewrite) > max(320, len(original) * 1.8):
        return False, "rewrite much longer than the original"
    return True, ""


_IMPLIES = {"next.js": {"react", "javascript"}, "react": {"javascript"}, "typescript": {"javascript"}, "node.js": {"javascript"},
            "express": {"node.js", "javascript"}, "mongoose": {"mongodb"}}


def _entries(resume: Resume) -> list[tuple[re.Pattern, set[str]]]:
    """How a letter would name each job and project, and the technologies the resume lists for it."""
    out = []
    for kind, items in (("job", resume.experience), ("project", resume.projects)):
        for e in items:
            name = e.org.split(",")[0].strip().split(" ")[0] if kind == "job" else e.title.split("(")[0].strip()
            text = " ".join([e.title, e.org, *e.bullets])
            tech = _tech_in(text)
            if re.search(r"\bmern\b", text, re.I):
                tech |= {"mongodb", "express", "react", "node.js"}
            for t in list(tech):
                tech |= _IMPLIES.get(t, set())
            if len(name) >= 4:
                out.append((re.compile(r"\b" + re.escape(name) + r"\b", re.I), tech))
    return out


def misplaced_tech(sentence: str, entries: list[tuple[re.Pattern, set[str]]]) -> set[str]:
    """Technologies the sentence ties to a job or project whose resume entry doesn't mention them."""
    named = [tech for rx, tech in entries if rx.search(sentence)]
    return new_tech(sentence, set().union(*named)) if named else set()


def clean_letter(letter: str, resume: Resume, job_text: str, company: str = "") -> tuple[str, list[str]]:
    """Remove sentences that claim numbers, technologies, titles or employers the resume doesn't have.
    The job's own numbers may appear only in a sentence that isn't about the candidate."""
    text = resume.as_text()
    mine, theirs, my_years = numbers(text), numbers(job_text), _years(text)
    allowed_tech, entries = resume_tech(resume), _entries(resume)
    kept, notes = [], []
    for para in [p for p in letter.split("\n") if p.strip()]:
        out = []
        for sent in re.split(r"(?<=[.!?])\s+", para.strip()):
            about_me = _FIRST_PERSON.search(sent) or _YEARS.search(sent)
            bad_nums = numbers(sent) - (mine if about_me else mine | theirs)
            bad_claims = unsupported_claims(sent, text, company)
            if about_me and _years(sent) > my_years:
                bad_claims.add(f"{_years(sent)} years")
            bad_tech = new_tech(sent, allowed_tech)
            if not bad_tech and (moved := misplaced_tech(sent, entries)):
                notes.append(f"Removed a sentence that placed {sorted(moved)} in a job or project where your resume doesn't list it")
                continue
            if bad_nums or bad_tech or bad_claims:
                notes.append(f"Removed a sentence with claims not in your resume: {sorted(bad_nums | bad_tech | bad_claims)}")
                continue
            out.append(sent)
        if out:
            kept.append(" ".join(out))
    return "\n\n".join(kept), notes


def letter_words(letter: str) -> int:
    """Words in a cover letter without its greeting and sign-off, to catch letters that say nothing."""
    body = re.split(r"\n\s*(?:best regards|kind regards|regards|sincerely)\b", letter, flags=re.I)[0]
    return len(re.sub(r"^\s*dear [^\n]*\n", "", body, flags=re.I).split())


def _proves(r: Requirement, text: str) -> bool:
    """The quote must be real, and a real quote about something else proves nothing."""
    if not quote_in(r.quote, text):
        return False
    tech = _tech_in(r.skill)
    if tech:
        return bool(tech & _tech_in(text))
    return len(norm(r.quote or "").split()) >= 3 or norm(r.skill) in norm(r.quote or "") or norm(r.quote or "") in norm(r.skill)


def _own_evidence(skill: str, text: str) -> str | None:
    """The shortest resume sentence that names every technology of the skill: true even when the model misquotes it."""
    tech = _tech_in(skill)
    parts = [p.strip("- ") for p in re.split(r"\n|(?<=[.!?])\s+", text)]
    return min((p for p in parts if tech and tech <= _tech_in(p)), key=len, default=None)


def _written_out(skill: str, text: str) -> str | None:
    """The skill exactly as the resume writes it, for example "Agile/Scrum"."""
    m = re.search(r"(?<![a-z0-9])" + re.escape(norm(skill)) + r"(?![a-z0-9])", norm(text)) if len(norm(skill)) >= 3 else None
    return plain(skill).strip() if m else None


def verify_requirements(reqs: list[Requirement], resume: Resume) -> list[Requirement]:
    """Also: asking for more years than the resume states is a partial match at best."""
    text = resume.as_text()
    my_years = _years(text)
    out = []
    for r in reqs:
        quote = plain(r.quote) if r.quote else None
        if r.verdict == "no" and _written_out(r.skill, text):
            r = r.model_copy(update={"verdict": "yes"})  # the model overlooked it
        ok = r.verdict != "no" and _proves(r, text)
        if not ok and r.verdict != "no" and (found := _own_evidence(r.skill, text) or _written_out(r.skill, text)):
            ok, quote = True, found
        verdict = "partial" if r.verdict == "yes" and _years(r.skill) > my_years else r.verdict
        out.append(r.model_copy(update={
            "verified": ok,
            "verdict": verdict if ok or verdict == "no" else "no",
            "quote": quote if ok else None,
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
