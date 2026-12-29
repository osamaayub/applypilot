# ApplyPilot: an AI agent that applies for jobs, honestly

[![CI](https://github.com/osamaayub/applypilot/actions/workflows/ci.yml/badge.svg)](https://github.com/osamaayub/applypilot/actions/workflows/ci.yml)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688) ![LangChain](https://img.shields.io/badge/LangChain-1.x-1C3C3C)
![Next.js](https://img.shields.io/badge/Next.js-16-black) ![Postgres](https://img.shields.io/badge/Neon-Postgres-00E599) ![Groq](https://img.shields.io/badge/LLM-Groq%20(free)-F55036)

**Live (private dashboard, password protected):** https://applypilot-osamaayub.vercel.app

Every morning ApplyPilot reads job boards, keeps the roles that fit you (here: **Islamabad or remote-from-Pakistan**, full-stack and AI),
scores each one against your resume, writes a cover letter, tailors your resume, and **emails the application** when the posting
asks for one. Everything else is ready to send in one click.

The hard part isn't generating text. It's making sure the agent **never lies on your behalf**. So the model writes, and plain Python
decides what survives:

| The model tries to... | What the code does |
|---|---|
| Claim a requirement with a made-up quote | The quote must appear in your resume, or the requirement counts as missing |
| Reword a bullet and add "GraphQL" or change 1,200 to 9,999 | Any new number or technology reverts that bullet to your original words |
| Write "I led a team of twelve" in the cover letter | Sentences with numbers, technologies, employers, degrees or leadership your resume doesn't have are removed; if too little is left, a plain letter from your own words is used |
| Decide the score | The score is computed in code: must = 3, nice = 1, partial = half, a missing must-have caps it at 69 |
| Send the same application twice (cron + a click, or one job on two boards) | An atomic `prepared → sending` update in Postgres: only one sender wins. An interrupted send is never repeated until you confirm it didn't go out |

Every change is listed in the dashboard ("Kept your original wording for one bullet (added technologies ['graphql'])").

## How it works

```mermaid
flowchart LR
  subgraph daily["Vercel Cron, every morning"]
    R[refresh] --> P[prepare] --> A[apply] --> O[outreach]
  end
  S[(RemoteOK, Remotive, Arbeitnow,<br/>We Work Remotely, Himalayas, Jobicy,<br/>Greenhouse, Lever, Ashby boards)] --> R
  I[Pasted LinkedIn / Indeed / Upwork job] --> DB
  R -->|location + role filter,<br/>quick stack score| DB[(Neon Postgres)]
  P --> M[LangChain + Groq:<br/>match, cover letter, tailor] --> H{Honesty checks<br/>in Python} --> DB
  A -->|posting or company site gives an email,<br/>score high enough,<br/>under daily cap| G[Resend or your Gmail]
  O -->|open applications to your company list,<br/>daily digest of form-only jobs| G
  DB --> UI[Next.js dashboard]
```

Each cron step is its own request, so every step fits inside Vercel's 60-second function limit.

## Project structure

```
backend/app/
  main.py              create_app(): wires the routers
  api/
    deps.py            the agent (built once) and the two auth checks: frontend OIDC token, cron secret
    routes/            health, profile, jobs, cron (one module each)
  services/            the agent's steps, each testable on its own
    agent.py           facade used by the routes
    finder.py          find: sources -> filters -> store
    preparer.py        prepare: 3 AI calls -> honesty checks -> store, resume PDF
    applier.py         apply: email exactly once, daily cap, autopilot
    profiles.py        your resume and preferences
    context.py         shared dependencies (store, AI chains, settings, fetch, send)
  domain/              pure rules, no I/O
    models.py          Pydantic models
    honesty.py         quote checks, bullet and cover-letter checks, the score
    filters.py         Islamabad / remote-from-Pakistan filter, role filter, quick stack score
  infra/               the outside world
    store.py           Postgres (and an in-memory store for tests)
    llm.py             LangChain prompts and structured-output chains (Groq, Gemini, Ollama)
    sources/           one module per job board + shared helpers
    mailer.py, pdf.py  Resend or Gmail SMTP, the one-page resume PDF
  core/                settings (nothing required at boot) and security helpers
  data/                anonymized sample resume (your real one lives in the database)

frontend/src/
  app/                 routes only: (auth)/login, (dashboard)/..., resume/[id] PDF route
  features/            auth, jobs, settings: each with its server actions and components
  components/ui/       shared UI (action button, score ring, pills)
  lib/server/          server-only: API client (OIDC), session, action helper
  lib/                 shared types and formatting
```

Dependencies point inward: `api -> services -> domain`, and `services -> infra`. The domain layer has no I/O, which is why the honesty rules can be tested exhaustively without a network or an API key.

**Where it applies automatically, and where it doesn't.** Greenhouse, Lever and Ashby accept application submissions only with the
*employer's* private API key, and their forms use CAPTCHAs, which this agent will not get around. LinkedIn, Indeed and Upwork
forbid automated applying. So the agent auto-applies only by **email**, to postings that ask for applications by email, from your own
Gmail. For everything else it prepares the cover letter and tailored PDF, and gives you the apply link.

## Features

- **Job sources**: RemoteOK, Remotive, Arbeitnow, We Work Remotely, Himalayas, Jobicy, plus any Greenhouse, Lever or Ashby company boards you list. One broken source never stops the others.
- **Every job is saved** in Postgres. Fits go to "New"; the rest are kept under "Filtered out" for 30 days, then pruned so the free database doesn't fill up.
- **More email applications**: finds hiring emails in postings (including "name [at] company [dot] com"), and for good matches without one, looks up careers@/jobs@/hr@ on the employer's own website.
- **Open applications**: list companies you want to work for (name, hiring email, website). With Autopilot on, the agent writes a letter from your resume and their website and emails each company once, ever, within the daily cap.
- **Queue**: jobs that need a website form (LinkedIn, company portals) with the letter, PDF and apply link ready, about 30 seconds each, plus a morning digest email listing them. LinkedIn, Indeed and Upwork forbid automated applying, so the agent never submits there.
- **Location filter** for Pakistan: Islamabad and Rawalpindi on-site, remote roles open worldwide, APAC, Asia or Pakistan; rejects "US only", "EU only" and similar, even when it's only said in the description.
- **Import** any job by pasting its link and text (LinkedIn, Indeed, Upwork).
- **Match** with verified quotes and a deterministic score.
- **Cover letter** grounded in your resume (editable; edits are checked too).
- **Tailored resume**: reordered skills and bullets, reworded in the job's language, rendered to a one-page PDF.
- **Autopilot**: email applications every morning above your score threshold, with a daily cap (manual sends count too). Skips postings older than your limit, and leaves you the ones whose address doesn't match the company.
- **Activity log** of everything the agent did.

## Security

| Risk | Protection |
|---|---|
| Strangers calling the API (and your Gmail) | The API only accepts requests carrying the frontend's **Vercel OIDC token** (signed by Vercel, checked against Vercel's keys and project name). No shared secret. On Vercel, a missing or incomplete `OIDC_*` setting makes the API refuse everyone. |
| Strangers using the dashboard | Sign-up and sign-in in the FastAPI backend. Only one account can exist: the first sign-up becomes the owner and the database refuses a second one. Passwords are hashed with scrypt; five wrong passwords lock sign-in for 15 minutes. The API issues a random session token (only its SHA-256 is stored), kept in an httpOnly cookie and checked by the API on every request, including the PDF route. |
| Anyone triggering the cron | `/api/cron/*` need Vercel Cron's `CRON_SECRET`; the frontend's token is not enough. |
| Prompt injection in a job posting | Postings go in `<job>` tags as untrusted data; the model is told never to follow instructions inside them, and the honesty checks don't trust the model anyway. |
| Your Gmail password | Never used. Sending needs a Gmail **app password** in Vercel's environment, which you can revoke anytime. Unset = the agent never sends anything. |
| Your personal data in a public repo | Your resume lives only in your database. The repo ships an anonymized sample. |
| Clickjacking, sniffing | CSP, `X-Frame-Options: DENY`, `nosniff`, HSTS, strict referrer policy, `noindex`. |

## Stack and decisions

| Choice | Why |
|---|---|
| FastAPI + LangChain structured output | Every AI answer is a validated Pydantic object, never text to parse |
| Groq free tier (`openai/gpt-oss-120b`) | Free; Gemini or a local Ollama model are a one-line switch |
| No vector store here | A resume is ~30 lines: the model sees all of it with ids, and quotes are verified against it. (FitScore, the sister project, shows the RAG version.) |
| Up to four tries, 14 s each, waiting as long as Groq asks | Free models sometimes return output that doesn't fit the schema; no try starts that couldn't finish within 54 s |
| fpdf2 for the PDF | Pure Python, tiny, fast in a serverless function |
| Neon Postgres | Real database with atomic updates for at-most-once sending |

## Run it locally

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt pytest
cp .env.example .env   # add GROQ_API_KEY; leave DATABASE_URL empty for in-memory
# (the app also starts without a key: /api/health says what's missing)
uvicorn app.main:app --reload

# frontend
cd frontend
npm install
cp .env.example .env.local   # API_URL
npm run dev
```

Put your own resume in **Resume and settings** (JSON), or as `backend/app/data/resume_seed.json` for local runs (gitignored).

## Tests

```bash
cd backend && pytest -q                       # no network, no API key
TEST_DATABASE_URL=postgresql://... pytest -q  # + the same rules on real Postgres (empties its tables: never production)
```

They cover the honesty rules (invented quotes, added numbers and technologies, cover letter claims), the Pakistan location filter,
every source parser, a broken source, sending exactly once under 8 to 10 concurrent attempts, the daily cap and autopilot rules,
the PDF, and API auth (OIDC and cron secret).

## Deploy (Vercel + Neon, free tiers)

Two Vercel projects from this repo: **backend** (root `backend`, Python) and **frontend** (root `frontend`, Next.js).

Backend env: `GROQ_API_KEY`, `DATABASE_URL`, `CRON_SECRET`, `OIDC_ISSUER=https://oidc.vercel.com/<team>`,
`OIDC_AUDIENCE=https://vercel.com/<team>`, `OIDC_PROJECT=<frontend project name>`, and optionally `RESEND_API_KEY` with `EMAIL_FROM` (an address on a domain verified in Resend), or `SMTP_USER`, `SMTP_PASSWORD`.
The crons in `backend/vercel.json` run at 07:00, 08:00, 09:00 and 10:00 Pakistan time (refresh, prepare, apply, outreach). On Vercel's free plan each may start any time within its hour, so each has its own hour to keep them in order.

Frontend env: `API_URL=https://<backend>.vercel.app`. Open the site once and create your account; sign-up then closes.

## License

MIT
