const TOOLS: [string, string][] = [
  ['Examine a table', 'Reads a table’s columns, keys, example values and notes on what each column means.'],
  ['Check a spelling', 'Lists the values a column really holds, so “Delhi” matches “New Delhi”.'],
  ['Test a query', 'Runs a trial query and reads the first rows before trusting it.'],
  ['Submit the answer', 'Hands in one final query, which runs read-only and is explained in plain English.'],
  ['Close it unsolved', 'Stops and says why when the data can’t answer the question, instead of guessing.'],
]

export function HowItWorks() {
  return (
    <section id="how" className="how container" aria-labelledby="how-title">
      <div className="how__intro" data-reveal-group>
        <h2 id="how-title">How the agent works</h2>
        <p>
          The agent starts with a list of the database’s tables. From there it decides which of its five tools to use,
          in any order, for up to ten steps. Every query is read-only: the database is opened so that it can’t be
          changed, and anything other than one SELECT is refused before it runs.
        </p>
        <p>
          Accuracy is measured on BIRD Mini-Dev, a public benchmark of real questions about these databases. An answer
          counts only when its query returns the same rows as the correct one. Final scores come from a locked set of
          402 questions that is scored once.
        </p>
      </div>
      <dl className="tools ruled" data-reveal-group>
        {TOOLS.map(([name, what]) => (
          <div key={name} className="tools__row">
            <dt>{name}</dt>
            <dd>{what}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

export function Footer() {
  return (
    <footer className="footer">
      <div className="container footer__inner">
        <p className="footer__mark">SEQUEL Sleuth</p>
        <p className="footer__credits">
          Built by Parth Shandilya. SEQUEL was SQL’s original name; a sleuth is a detective. Databases and questions from{' '}
          <a href="https://github.com/bird-bench/mini_dev" rel="noreferrer">
            BIRD Mini-Dev
          </a>{' '}
          (CC BY-SA 4.0). Answers by GPT-OSS 120B on Groq.
        </p>
      </div>
    </footer>
  )
}
