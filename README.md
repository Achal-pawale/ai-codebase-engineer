# AI Codebase Engineer

Point it at a GitHub repository and ask questions in plain English. It clones the repo, splits the
Python code into functions and classes, retrieves the relevant ones, and has Gemini answer **using only
that code, with the source files shown as evidence**. It can also investigate bugs, plan features,
propose a diff, and run the repo's own tests.

**Stack:** FastAPI · Python (`ast`) · Gemini · React + TypeScript + Vite + Tailwind · Docker · GitHub Actions

---

## What it does

| Page in the UI | What happens behind it |
|---|---|
| Connect Repository | `POST /ingest` shallow-clones a GitHub URL, `POST /chunk` parses Python files into chunks |
| Overview | `POST /analyze` summarizes files, languages, directories and key project files |
| Ask Codebase | `POST /retrieve` finds relevant chunks, `POST /ask` answers from them with cited sources |
| Investigate | `POST /investigate` takes a bug description and returns a grounded analysis |
| Plan Changes | `POST /plan` turns a feature request into an implementation plan |
| Changes | `POST /propose-change` returns a unified diff for one file |
| Tests | `POST /detect-tests` and `POST /validate` find and run pytest, npm, Maven or Gradle tests |

Also: `POST /relationships` (what a symbol depends on and what uses it), `POST /engineer` (ingest, chunk and
ask/investigate/plan in one call), `GET /metrics` (request counts, latency, errors).

```text
GitHub URL -> clone -> analyze -> AST chunks -> retrieve (top-k) -> Gemini prompt -> answer + evidence
                                                                        |-> plan / diff -> detect tests -> validate
```

The model is told not to invent files, functions or behavior. Answers return the retrieved chunks
so you can check them.

## Quick start

**Backend**
```bash
cd backend
python -m venv venv
venv\Scripts\activate            # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env, then add GEMINI_API_KEY
python -m uvicorn app.main:app   # API on http://localhost:8000, docs at /docs
```
Use `--reload` only while editing code. Ingesting a repo writes thousands of files into `backend/workspace/`,
which restarts a reloading server mid-request.

**Frontend**
```bash
cd frontend
npm install
cp .env.example .env             # points at http://localhost:8000 by default
npm run dev                      # http://localhost:5173
```

**Docker (backend)**
```bash
cd backend
docker build -t ai-codebase-engineer .
docker run --env-file .env -p 8000:8000 ai-codebase-engineer
```

## How to use the app

Start the backend and the frontend (see Quick start), then open **http://localhost:5173**.

**1. Connect a repository**
1. On the first screen, paste a public GitHub URL, for example `https://github.com/pallets/click`.
2. Click **Analyze Repository**.
3. Wait while it runs through *Cloning repository*, *Analyzing codebase*, and *Indexing & mapping relationships*.
   A small repository usually takes under a minute. When it says *Ready*, the app opens the Overview.

Start with a small Python repository. Code is chunked only for Python files.

**2. Read the Overview**
The cards show how many code files, functions, classes, chunks, test files and unique imports were found.
The quick-action buttons jump to Ask, Investigate and Plan.

**3. Ask the codebase** (sidebar: *Ask Codebase*)
1. Type a question such as "Where are HTTP redirects handled?" or pick one of the suggested questions.
2. Press send. The answer is built only from retrieved code.
3. Open the evidence panel next to the answer to see the exact files and lines it used. If the evidence does not
   support the answer, do not trust the answer.

**4. Investigate a bug** (sidebar: *Investigate*)
Describe the problem, for example "Users get a 500 error when the repository is large", then click **Investigate**.
You get an analysis with the related code and the files involved.

**5. Plan a change** (sidebar: *Plan Changes*)
Describe a feature, for example "Add rate limiting to the /ask endpoint", then click **Generate Plan**.
The plan is based on the existing code and lists the files and symbols involved.

**6. Propose a code change** (sidebar: *Changes*)
1. Enter a file path from the repository, for example `src/click/utils.py`.
2. Enter an instruction, for example "Add a docstring to the echo function".
3. Click **Propose Change** and review the diff. Nothing is applied to the cloned repository; the proposed version
   is kept separately so you can review it.

**7. Run the repository's tests** (sidebar: *Tests*)
The page detects the test framework (pytest, npm, Maven or Gradle) and shows the command it would run.
Click **Run Tests** to execute it and read the result. This runs the cloned project's own test command on the
machine hosting the backend, so use it only on repositories you trust.

**8. Switch repository**
Use *Disconnect repository* in the top bar, then connect another one.

**If something goes wrong**

| What you see | What to do |
|---|---|
| "Request timed out" on an AI page | Gemini may be busy. Wait a minute and try once more; the backend retries on its own |
| The page cannot reach the backend | Check that the backend is running on port 8000 and that `CORS_ORIGINS` includes the frontend address |
| No answer or empty evidence | Rephrase using words that appear in the code (function, class or file names) |
| Repository fails to connect | Use a public GitHub URL and check your internet connection |

## Configuration

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | Gemini credential. Stays on the backend, never in frontend code |
| `GEMINI_MODEL` | Model used for answers (default `gemini-3.5-flash-lite`) |
| `ALLOW_TEST_EXECUTION` | `false` blocks `/validate`, which runs a cloned repo's own tests. Set it on any public deployment (default `true` for local use) |
| `CORS_ORIGINS` | Comma-separated allowed origins (default: localhost 3000 and 5173) |
| `LOG_LEVEL` | Logging level |

Gemini calls retry up to 3 times on temporary 503 errors. Rate limiting uses SlowAPI (60 requests per minute by
default; `/ingest`, `/ask`, `/investigate` and `/plan` allow 10 per minute, `/retrieve` 30).

## Retrieval evaluation

A fixed set of 41 questions over two open-source repositories (`psf/requests`, `pallets/click`), each with a
known expected file. Eleven are phrased as "how does...?" so the results are not tuned to one wording.

```bash
# with the backend running:
python eval/run_eval.py --questions eval/eval_questions_41.jsonl --label run1
```

The script ingests and chunks each repo, calls `/retrieve`, and reports hit@1, recall@5, MRR and latency,
plus a per-question CSV (see `eval/results/`).

| Version (original 30 questions) | hit@1 | recall@5 | MRR |
|---|---|---|---|
| Baseline keyword scoring | 0.07 | 0.50 | 0.22 |
| + test-path penalty | 0.47 | 0.77 | 0.58 |
| + query normalization | 0.80 | 0.90 | 0.83 |

Final version on all 41 questions: hit@1 **0.80**, recall@5 **0.93**, MRR **0.85**
(rephrased subset: 0.82 / 1.00 / 0.89).

**What the eval found**
- Chunks from `tests/` outranked the real source files because they are large and mention many words.
- Filler words ("where", "the", "is") matched almost every chunk and drowned the real signal.

**Fixes** (`backend/app/services.py`, `score_chunks`): a score penalty for files under `tests/`, and
stopword and punctuation removal from the query. Both are covered by regression tests.

## Tests and CI

```bash
cd backend
python -m pytest tests --cov=app     # 108 tests
```
Always pass `tests`: `backend/workspace/` holds cloned repos whose own tests would break collection.
Gemini is mocked, so the suite runs offline. GitHub Actions (`.github/workflows/ci.yml`) runs the suite
with coverage on every push and pull request.

## Project structure

```text
backend/
  app/main.py            routes, request models, rate limiting, metrics middleware
  app/services.py        ingest, AST chunking, retrieval scoring, Gemini calls, test detection
  tests/                 pytest suite (108 tests)
  Dockerfile
frontend/
  src/pages/             Connect, Overview, Ask, Investigate, Plan, Changes, Tests
  src/api/               typed client for each backend route
  src/components/        layout, code viewer, diff viewer, evidence panel
eval/
  run_eval.py            retrieval evaluation harness
  eval_questions_41.jsonl
  results/               per-question CSVs for each experiment
.github/workflows/ci.yml
LEARNINGS.md
```

## Limitations

- **Retrieval is keyword scoring, not embeddings.** Questions that share words with several files equally
  can still rank the wrong file first.
- **AST chunking supports Python only.** Other languages are listed in the analysis but not chunked.
- **`/validate` executes the cloned repository's own test command.** It is blocked when
  `ALLOW_TEST_EXECUTION=false`; use that on any public deployment, and otherwise run it only in a sandbox.
- Repository URLs must be `https://github.com/<owner>/<repo>`, and `repo_path` values must sit inside the
  `backend/workspace/` folder.
- Evaluation covers two repositories and uses hand-chosen expected files.
- AI answers can still exceed the frontend's 3 minute wait when Gemini is badly overloaded.
- The evaluation checks that the right *file* ranks well, not the exact chunk: for "where is class X defined?" the
  right file can rank first while the class itself is not among the retrieved chunks.
- `/propose-change` asks the model for the whole updated file and diffs it, so a proposal can touch unrelated lines.
  Always review the diff.

## Roadmap

Embedding-based retrieval compared against the current baseline on the same eval, support for more languages,
and sandboxed test execution.
