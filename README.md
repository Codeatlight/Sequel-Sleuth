# SEQUEL Sleuth

Ask a database a question in plain English. The agent finds the right tables, writes the SQL, runs it read-only, fixes its own mistakes and explains the answer, showing every step as evidence. When it isn't sure, it says so instead of guessing.

*SEQUEL was the original name of SQL at IBM in the 1970s; a sleuth is a detective. So: the SQL detective.*

Accuracy is measured on the [BIRD Mini-Dev](https://github.com/bird-bench/mini_dev) benchmark: 500 real questions across 11 databases, scored by running the generated SQL and comparing its results with the correct query's.

**Result: 55.0% execution accuracy on 400 held-out test questions**, using GPT-OSS 120B on Groq's free tier. See [Results](#results).

![The home page: a solved case beside the headline "Answers that show their work"](docs/screenshots/home.png)

## Screenshots

A question opens a case file: each step the agent took is a clue, and the verdict comes with its query and rows.

![The tool page: the case form on the left, a solved Formula 1 case on the right](docs/screenshots/investigate.png)

| Your own data | Look at the data |
| --- | --- |
| ![Three uploaded CSV files shown as one database with their row and column counts](docs/screenshots/your-own-data.png) | ![The circuits table of Formula 1, shown 50 rows a page](docs/screenshots/data-browser.png) |

## Tech stack

Python · FastAPI · LangGraph · Groq (GPT-OSS 120B) · SQLite · sqlglot · React · TypeScript · Vite

## How the agent works

The agent is a LangGraph loop in which the model decides what to do next. It has five tools:

| Tool | What it does |
|---|---|
| `describe_table` | Shows a table's columns, keys, example values and BIRD's column notes |
| `find_values` | Lists the values a column really contains, so text filters match exactly |
| `run_sql` | Runs a trial query and shows the first rows |
| `submit_answer` | Hands in the final query |
| `give_up` | Closes the case as unsolved when the data can't answer the question |

It starts from a list of tables and columns, and then works in whatever order it chooses, for up to 10 tool calls. Errors from tools come back to it as text, so it can read them and adjust. A submitted query that runs is explained in plain English. An agent that runs out of calls, or stops without submitting, gets one final turn to hand in its best tested query or give up. A case that still has no query is marked "unsolved".

## Evaluation

The 500 questions are split once (seed 42) into a **dev set of 98**, used for everyday comparisons, and a **locked test set of 402 entries**, scored once at the end. BIRD Mini-Dev lists questions 137 and 138 twice, so the test set holds 400 distinct questions, and each is scored once. Both keep the same mix of databases and difficulty. The split is in `backend/eval/splits.json`.

Three set-ups are compared, to show what each step up adds:

| Mode | How it works |
|---|---|
| `baseline` | One try, every table, column names and types only |
| `pipeline` | Fixed steps written in code: pick tables, write SQL with example values and notes, retry on errors up to 3 times |
| `agent` | The model chooses its own tools and steps, as above |

```bash
cd backend
python -m eval.run_eval --split dev                          # all three modes
python -m eval.run_eval --split dev --modes agent --limit 20  # a quick check
python -m eval.run_eval --split test --modes agent --final   # once per mode
```

Every model reply is cached, and results are saved one question at a time. If Groq's daily limit stops a run, the same command continues it later. Each mode can be scored on the test split only once; a finished mode refuses a second run.

By default the agent sees BIRD's evidence hints, the standard BIRD setting. `--no-hint` hides them, which is closer to how a real user asks.

## Results

The agent was scored once on the locked test set (5–12 November 2026), with GPT-OSS 120B on Groq's free tier, low reasoning effort and BIRD's evidence hints. Nothing in the agent was changed while the run was in progress.

| Measure | Result |
|---|---|
| Execution accuracy (400 questions) | **55.0%** |
| Simple / moderate / challenging | 65.8% / 55.0% / 39.8% |
| Ended unsolved, with no query submitted | 10.2% |
| Accuracy when it did answer | 61.3% |
| Average SQL queries run per question (trial and final) | 2.86 |

By database:

| Database | Questions | Accuracy |
|---|---|---|
| superhero | 42 | 83.3% |
| codebase_community | 39 | 69.2% |
| student_club | 39 | 64.1% |
| european_football_2 | 41 | 61.0% |
| card_games | 41 | 58.5% |
| thrombosis_prediction | 41 | 58.5% |
| toxicology | 32 | 46.9% |
| california_schools | 24 | 41.7% |
| formula_1 | 53 | 37.7% |
| financial | 24 | 33.3% |
| debit_card_specializing | 24 | 29.2% |

Of the 41 unsolved cases, 36 were the agent getting stuck, not a decision that the data couldn't answer: in 24 the model stopped without submitting a query, and in 12 it used all 10 tool calls. About 41 of the 139 wrong answers returned a different number of columns from the reference query, such as a name where an ID was expected. The final turn and the output rules in the agent's prompt were added after this run to address both; the test score above is from before those changes and stays as the locked result.

Only the agent was scored on the test set, to stay within the free tier. The baseline and pipeline modes can be scored with the same command. The per-question records, including every step and query, are in `reports/eval/`.

## The interface

Each question opens a case file. The agent's steps appear one by one as clues while it works, and each can be opened to show the exact SQL and rows behind it. The answer is filed as the verdict, with its query and result table as evidence. Long results are shown 50 rows a page, up to 1,000 rows. A question the data can't answer is stamped "Case unsolved".

The home page introduces the project and its results; the tool itself is on a second page (`#/investigate`).

Below the case file, **Look at the data** shows any table of the chosen database 50 rows at a time, so an answer can be checked against the rows themselves. Clicking a table name in the table list opens it there. It reads through the same read-only connection, with the same 5-second limit.

The solved cases on the page are real agent runs saved by `scripts/record_examples.py`. Replaying them costs no model requests, so the demo keeps working when the free daily limit is used up. Each visitor can also ask 5 new questions a day; the page shows how many are left. Visitors are counted by IP address, read from the last entry the host's proxy adds to `X-Forwarded-For` (set `TRUSTED_PROXY_HOPS` to the number of proxies in front of the app, or 0 for none), so a visitor can't reset their count by sending a made-up address.

**Your history** lists the visitor's own past questions, kept in their browser (the last 25, with up to 200 result rows each). Reopening one shows the whole case again and costs no model requests.

## Your own data

Visitors can also question their own data. The form first asks for the data source, **Preloaded databases** or **Your own data**, then lists the databases of that kind. A new database is one SQLite file, or CSV and Excel files; each CSV file or Excel sheet becomes a table, with its first row as the column names and column types worked out from the values. The agent then works on it exactly as on the BIRD databases.

A visitor can keep several databases at once and switch between them, and add more CSV or Excel tables to one they already have (`POST /api/uploads/{id}/tables`).

| Limit | Value |
|---|---|
| Size | 25 MB in total, at most 30 tables and 100 columns per table |
| Privacy | Each upload gets an unguessable id, so only the person who uploaded it can query it |
| Lifetime | Deleted one hour after it was first uploaded (adding tables doesn't extend it), or straight away with "Delete this database" |
| Uploads | 10 per visitor per day, counting new databases and added tables, and 50 kept at once on the server |

To try it, run `python scripts/make_sample_data.py`: it writes a small, made-up shop dataset to `sample-data/` (three CSV files and the same tables as one Excel file) and `sample-data/questions.md`, eight questions with their correct answers and the SQL behind them.

The same read-only guards apply to uploads. Uploaded data has no column notes like BIRD's, so clear column names and the optional hint matter more. The code is in `backend/app/uploads.py`, and the limits are settings in `backend/app/config.py`.

## Safety

The agent can only read data, never change it. Two layers enforce this:

1. Every database is opened in SQLite's read-only mode.
2. Every query is parsed with sqlglot before it runs, and anything other than a single `SELECT` is rejected.

Queries also time out after 5 seconds and return at most 200 rows to the agent (1,000 for the final answer shown to the visitor).

## Setup

You need Python 3.11+ and Node 20+.

```bash
# 1. Backend
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows; use source .venv/bin/activate elsewhere
pip install -r requirements.txt

# 2. API key: copy the example and add your Groq key
copy ..\.env.example ..\.env    # Windows; use cp elsewhere

# 3. Data: downloads BIRD Mini-Dev (about 800 MB) into data/bird/
python ../scripts/download_bird.py

# 4. Run the API on http://localhost:8000
uvicorn app.main:app --reload
```

```bash
# Frontend, in a second terminal, on http://localhost:5173
cd frontend
npm install
npm run dev
```

Run the tests from `backend/` with `pytest`.

## Deployment

In production one server runs everything. When `frontend/dist` exists, the API serves the built interface from the same address, so there is no separate frontend host and no cross-origin setup.

```bash
cd frontend && npm run build      # creates frontend/dist
cd ../backend && uvicorn app.main:app --port 8000   # the whole app on http://localhost:8000
```

The `Dockerfile` does the same in one image: it builds the interface, installs the API and downloads the BIRD databases at build time (about 1.4 GB).

**Hugging Face Spaces** (the live demo) builds and runs that image for free, and GitHub deploys to it on every push to `main` (`.github/workflows/deploy-space.yml`):

1. On Hugging Face, create an access token with **Write** access (**Settings → Access Tokens**).
2. In the GitHub repository's **Settings → Secrets and variables → Actions**, add the token as the secret `HF_TOKEN`, and the variable `HF_SPACE` set to `<user>/sequel-sleuth`.
3. Push to `main`, or run the workflow from the **Actions** tab. `scripts/deploy_space.py` creates the Space if needed and uploads the files git tracks, adding the settings block Hugging Face reads (Docker, port 8000) to the Space's copy of this README. Hugging Face then rebuilds the image.
4. In the Space's **Settings → Variables and secrets**, add `GROQ_API_KEY` as a secret. It is stored by Hugging Face and never committed.

The script can also be run by hand after `hf auth login`: `python scripts/deploy_space.py <user>/sequel-sleuth`. `render.yaml` describes the same image as a free web service for [Render](https://render.com), as an alternative (**New → Blueprint**, then enter `GROQ_API_KEY`).

Any host that builds a Dockerfile works the same way; the server listens on the `PORT` the host sets. Each visitor can ask 5 new questions a day (`ASKS_PER_VISITOR_PER_DAY`), and the saved example cases replay without calling the model.

## Project structure

```
SEQUEL-Sleuth/
├── backend/
│   ├── app/
│   │   ├── main.py        API routes
│   │   ├── config.py      Settings from .env
│   │   ├── db.py          Read-only SQLite access and query guard
│   │   ├── uploads.py     Visitors' own SQLite, CSV and Excel files
│   │   └── agent/
│   │       ├── tool_agent.py  The tool-using agent (LangGraph)
│   │       ├── tools.py   The agent's tools
│   │       ├── graph.py   The fixed pipeline and baseline
│   │       ├── investigate.py  One entry point for every mode
│   │       ├── schema.py  Table list and detailed schema text
│   │       ├── prompts.py
│   │       └── llm.py     Model client: cache, rate limits, provider choice
│   ├── eval/              Splits, scoring and the evaluation runner
│   └── tests/
├── frontend/              React + TypeScript interface
├── scripts/
│   ├── download_bird.py   Fetches the benchmark data
│   ├── record_examples.py Saves real agent runs for the demo
│   ├── make_sample_data.py Made-up shop data for trying uploads
│   └── deploy_space.py    Uploads the app to a Hugging Face Space
├── sample-data/           The files it makes, with questions and answers
├── data/                  Downloaded data and the model cache, not committed
├── reports/eval/          Evaluation results
├── docs/
│   ├── design-direction.md
│   └── screenshots/
├── .github/workflows/     Deploys to Hugging Face on every push
├── Dockerfile             One image: API, built interface and databases
└── render.yaml            Hosting blueprint for Render
```

## Data and licence

BIRD Mini-Dev is published by the BIRD team under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). It is downloaded at setup time and not stored in this repository.

The code in this repository is released under the [MIT licence](LICENSE).
