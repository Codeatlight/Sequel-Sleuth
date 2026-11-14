# SEQUEL Sleuth

Ask a database a question in plain English. The agent finds the right tables, writes the SQL, runs it read-only, fixes its own mistakes and explains the answer, showing every step as evidence. When it isn't sure, it says so instead of guessing.

*SEQUEL was the original name of SQL at IBM in the 1970s; a sleuth is a detective. So: the SQL detective.*

Accuracy is measured on the [BIRD Mini-Dev](https://github.com/bird-bench/mini_dev) benchmark: 500 real questions across 11 databases, scored by running the generated SQL and comparing its results with the correct query's.

**Result: 55.0% execution accuracy on 400 held-out test questions**, using GPT-OSS 120B on Groq's free tier. See [Results](#results).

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

Each question opens a case file. The agent's steps appear one by one as clues while it works, and each can be opened to show the exact SQL and rows behind it. The answer is filed as the verdict, with its query and result table as evidence. A question the data can't answer is stamped "Case unsolved".

The solved cases on the page are real agent runs saved by `scripts/record_examples.py`. Replaying them costs no model requests, so the demo keeps working when the free daily limit is used up. Each visitor can also ask 5 new questions a day.

## Safety

The agent can only read data, never change it. Two layers enforce this:

1. Every database is opened in SQLite's read-only mode.
2. Every query is parsed with sqlglot before it runs, and anything other than a single `SELECT` is rejected.

Queries also time out after 5 seconds and return at most 200 rows.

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

## Project structure

```
SEQUEL-Sleuth/
├── backend/
│   ├── app/
│   │   ├── main.py        API routes
│   │   ├── config.py      Settings from .env
│   │   ├── db.py          Read-only SQLite access and query guard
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
│   └── record_examples.py Saves real agent runs for the demo
├── data/                  Downloaded data and the model cache, not committed
├── reports/eval/          Evaluation results
└── docs/
    └── design-direction.md
```

## Data and licence

BIRD Mini-Dev is published by the BIRD team under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). It is downloaded at setup time and not stored in this repository.
