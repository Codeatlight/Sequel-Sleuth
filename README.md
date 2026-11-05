# SEQUEL Sleuth

Ask a database a question in plain English. The agent finds the right tables, writes the SQL, runs it read-only, fixes its own mistakes and explains the answer, showing every step as evidence. When it isn't sure, it says so instead of guessing.

*SEQUEL was the original name of SQL at IBM in the 1970s; a sleuth is a detective. So: the SQL detective.*

Accuracy is measured on the [BIRD Mini-Dev](https://github.com/bird-bench/mini_dev) benchmark: 500 real questions across 11 databases, scored by running the generated SQL and comparing its results with the correct query's.

> Work in progress. The agent, the evaluation tool and the interface are built; the locked benchmark run is in progress.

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

It starts from a list of tables and columns, and then works in whatever order it chooses, for up to 10 tool calls. Errors from tools come back to it as text, so it can read them and adjust. A submitted query that runs is explained in plain English; a case it gives up on, or runs out of calls on, is marked "unsolved" instead of guessed.

## Evaluation

The 500 questions are split once (seed 42) into a **dev set of 98**, used for everyday comparisons, and a **locked test set of 402**, scored once at the end. Both keep the same mix of databases and difficulty. The split is in `backend/eval/splits.json`.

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
