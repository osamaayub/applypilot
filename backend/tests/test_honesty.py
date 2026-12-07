from app.domain import honesty
from app.domain.models import Requirement


def test_quote_must_be_in_resume(resume):
    reqs = [Requirement(skill="React", importance="must", verdict="yes", quote="custom hooks, improving page rendering"),
            Requirement(skill="GraphQL", importance="must", verdict="yes", quote="Built GraphQL APIs")]
    out = honesty.verify_requirements(reqs, resume)
    assert out[0].verified and out[0].verdict == "yes"
    assert not out[1].verified and out[1].verdict == "no" and out[1].quote is None


def test_bullet_rewrite_rules(resume):
    allowed = honesty.resume_tech(resume)
    orig = "Implemented Clerk role-based access control (RBAC), reducing unauthorized API endpoint requests by 30%."
    assert honesty.check_bullet(orig, "Secured API endpoints with Clerk RBAC, cutting unauthorized requests by 30%.", allowed)[0]
    ok, why = honesty.check_bullet(orig, "Implemented Clerk RBAC, reducing unauthorized requests by 45%.", allowed)
    assert not ok and "45" in why
    ok, why = honesty.check_bullet(orig, "Implemented RBAC in Kubernetes, reducing unauthorized requests by 30%.", allowed)
    assert not ok and "kubernetes" in why
    # a technology from elsewhere in the resume is fine (it's true), only new ones are blocked
    assert honesty.check_bullet(orig, "Implemented Clerk RBAC for a Next.js app, reducing unauthorized requests by 30%.", allowed)[0]


def test_common_words_are_not_technologies(resume):
    allowed = honesty.resume_tech(resume)
    assert not honesty.new_tech("A good reaction to go live with a solid spring release", allowed)


def test_letter_removes_unsupported_claims(resume):
    letter = "I built React apps at SensViz. I led a team of 12 engineers. I have used Kubernetes daily. I would love to talk."
    text, notes = honesty.clean_letter(letter, resume, "We use React and Kubernetes.")
    assert "12 engineers" not in text and "Kubernetes daily" not in text
    assert "React apps at SensViz" in text and "love to talk" in text
    assert len(notes) == 2


def test_score_and_cap():
    yes = lambda imp: Requirement(skill="x", importance=imp, verdict="yes")  # noqa: E731
    no = lambda imp: Requirement(skill="y", importance=imp, verdict="no")  # noqa: E731
    assert honesty.score([yes("must"), yes("nice")]) == (100, False)
    assert honesty.score([yes("must")] * 9 + [no("must")]) == (69, True)
    assert honesty.score([]) == (0, False)
