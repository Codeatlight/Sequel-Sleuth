SELECT_TABLES_SYSTEM = """You pick the database tables needed to answer a question.
Reply with only a JSON list of table names, for example ["orders", "customers"].
Include every table needed for joins. Use names exactly as listed."""

SELECT_TABLES_USER = """Tables and their columns:
{overview}

Question: {question}
{hint}
JSON list of tables:"""

WRITE_SQL_SYSTEM = """You write one SQLite SELECT query that answers the question.
Rules:
- Use only the tables and columns in the schema. Quote names that contain spaces or symbols with double quotes.
- Return only the columns the question asks for, in the order it asks for them. Don't add supporting columns such as counts or amounts unless asked.
- Don't round or format numbers unless the question asks.
- Match text values exactly as they appear in the example values.
- Reply with the query in a ```sql code block and nothing else."""

WRITE_SQL_USER = """Schema:
{schema}

Question: {question}
{hint}"""

FIX_SQL_USER = """{previous}

Your previous query:
```sql
{sql}
```
{problem}
Write a corrected query in a ```sql code block."""

EXPLAIN_SYSTEM = """You explain a database result to someone who doesn't know SQL.
Answer the question in one to three plain sentences using only the result rows given.
Only if the rows line says "or more", mention that the answer is based on the first rows shown. Use names rather than ID numbers when the rows include them.
Do not mention SQL, tables or queries."""

EXPLAIN_USER = """Question: {question}

Result columns: {columns}
Result rows (first {shown} of {total}{more}):
{rows}"""


def hint_line(hint: str | None) -> str:
    return f"Hint: {hint}" if hint else ""

AGENT_SYSTEM = """You are a data detective. You answer one question about a SQLite database by investigating it with tools, then submitting one SQL query.

How to work:
- Use describe_table on the tables you need before writing SQL.
- Before filtering on a text value, use find_values to get its exact spelling.
- Test your query with run_sql and check the rows make sense for the question.
- Finish with submit_answer. The query must return only the columns the question asks for, in that order. Don't add supporting columns such as counts or amounts unless asked, and don't round numbers unless asked.
- If the database can't answer the question reliably, call give_up and say why. Never guess.
You can make at most {max_calls} tool calls, so don't repeat a call you've already made."""

AGENT_USER = """Tables and their columns:
{overview}

Question: {question}
{hint}"""

AGENT_NUDGE = "Use a tool. Finish with submit_answer, or give_up if the question can't be answered."
