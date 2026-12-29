"""Tailored resume as a clean one-column PDF (fpdf2: pure Python, small enough for a Vercel function)."""

import unicodedata

from fpdf import FPDF

from app.domain.honesty import plain
from app.domain.models import Entry, Resume, Tailored

NAVY = (23, 37, 84)
BLUE = (37, 99, 235)
GREY = (75, 85, 99)


def _t(s: str) -> str:
    """Core PDF fonts are Latin-1. Use plain punctuation, then the base letter, and drop what has neither (never "?")."""
    s = plain(s)
    try:
        return s.encode("latin-1").decode("latin-1")
    except UnicodeEncodeError:
        out = "".join(c if ord(c) < 256 else unicodedata.normalize("NFKD", c) for c in s)
        return out.encode("latin-1", "ignore").decode("latin-1")


def apply_tailoring(resume: Resume, t: Tailored | None) -> Resume:
    """The resume with the tailored headline, summary, skill order and bullet order/wording."""
    if not t:
        return resume
    by_id = {b.id: b.text for b in t.bullets}
    order = [b.id for b in t.bullets]

    def entries(prefix: str, items: list[Entry]) -> list[Entry]:
        out = []
        for i, e in enumerate(items):
            ids = [f"{prefix}{i}.{j}" for j in range(len(e.bullets))]
            ids.sort(key=lambda x: order.index(x) if x in order else 999)
            out.append(e.model_copy(update={"bullets": [by_id.get(x, e.bullets[int(x.split(".")[1])]) for x in ids]}))
        return out

    return resume.model_copy(update={
        "headline": t.headline or resume.headline,
        "summary": t.summary or resume.summary,
        "skills": t.skills or resume.skills,
        "experience": entries("e", resume.experience),
        "projects": entries("p", resume.projects),
    })


class _Doc(FPDF):
    def section(self, title: str) -> None:
        self.ln(1.2)
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(*NAVY)
        self.cell(0, 6, title.upper(), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*NAVY)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(1.5)

    def entry(self, e: Entry, inline_org: bool = False) -> None:
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(17, 24, 39)
        w = self.w - self.l_margin - self.r_margin
        if inline_org and e.org:  # projects: "DevFlow | Next.js, TypeScript, ..." on one line
            title_w = self.get_string_width(_t(e.title)) + 1
            self.cell(title_w, 5, _t(e.title))
            self.set_font("Helvetica", "", 8.5)
            self.set_text_color(*GREY)
            self.cell(w * 0.72 - title_w, 5, _t(" | " + ", ".join(x for x in (e.org, e.location) if x)))
            e = e.model_copy(update={"org": "", "location": ""})
        else:
            self.cell(w * 0.72, 5, _t(e.title))
        self.set_font("Helvetica", "", 9)
        self.set_text_color(*GREY)
        self.cell(w * 0.28, 5, _t(e.dates), align="R", new_x="LMARGIN", new_y="NEXT")
        sub = " | ".join(x for x in (e.org, e.location) if x)
        if sub:
            self.set_font("Helvetica", "I", 9)
            self.set_text_color(*BLUE)
            self.cell(0, 4.2, _t(sub), new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 9)
        self.set_text_color(31, 41, 55)
        for b in e.bullets:
            self.set_x(self.l_margin + 3)
            self.multi_cell(w - 3, 4.0, _t("- " + b), align="L", new_x="LMARGIN", new_y="NEXT")
        self.ln(0.6)


def render(resume: Resume) -> bytes:
    d = _Doc(format="A4")
    d.set_margins(13, 10, 13)
    d.set_auto_page_break(True, 10)
    d.add_page()
    d.set_font("Helvetica", "B", 18)
    d.set_text_color(17, 24, 39)
    d.cell(0, 8, _t(resume.name.upper()), align="C", new_x="LMARGIN", new_y="NEXT")
    d.set_font("Helvetica", "B", 10.5)
    d.set_text_color(*BLUE)
    d.cell(0, 5.5, _t(resume.headline), align="C", new_x="LMARGIN", new_y="NEXT")
    d.set_font("Helvetica", "", 8.5)
    d.set_text_color(*GREY)
    d.multi_cell(0, 4.2, _t("  |  ".join(resume.contact)), align="C", new_x="LMARGIN", new_y="NEXT")
    if resume.summary:
        d.section("Professional Summary")
        d.set_font("Helvetica", "", 9)
        d.set_text_color(31, 41, 55)
        d.multi_cell(0, 4.1, _t(resume.summary), align="L", new_x="LMARGIN", new_y="NEXT")
    if resume.skills:
        d.section("Technical Skills")
        for g in resume.skills:
            d.set_font("Helvetica", "B", 9)
            d.set_text_color(17, 24, 39)
            d.cell(28, 4.3, _t(g.group + ":"))
            d.set_font("Helvetica", "", 9)
            d.set_text_color(31, 41, 55)
            d.multi_cell(0, 4.3, _t(", ".join(g.items)), align="L", new_x="LMARGIN", new_y="NEXT")
    for title, items in (("Professional Experience", resume.experience), ("Projects", resume.projects), ("Education", resume.education)):
        if items:
            d.section(title)
            for e in items:
                d.entry(e, inline_org=title in ("Projects", "Education"))
    return bytes(d.output())
