import type { Step } from './api'

/** Plain names for BIRD's database ids, with what each holds. */
export const DATABASES: Record<string, { name: string; about: string }> = {
  california_schools: { name: 'California schools', about: 'Schools, SAT scores and free-meal eligibility' },
  card_games: { name: 'Magic: The Gathering', about: 'Cards, sets, rulings and legality' },
  codebase_community: { name: 'Statistics Q&A site', about: 'Posts, users, votes and comments' },
  debit_card_specializing: { name: 'Fuel card payments', about: 'Customers, gas stations and transactions' },
  european_football_2: { name: 'European football', about: 'Matches, teams and player ratings' },
  financial: { name: 'Czech bank', about: 'Accounts, clients, loans and payments' },
  formula_1: { name: 'Formula 1', about: 'Races, drivers, results and lap times' },
  student_club: { name: 'Student club', about: 'Members, events, attendance and budgets' },
  superhero: { name: 'Superheroes', about: 'Heroes, powers, publishers and attributes' },
  thrombosis_prediction: { name: 'Thrombosis patients', about: 'Patients, examinations and lab results' },
  toxicology: { name: 'Toxic molecules', about: 'Molecules, atoms and the bonds between them' },
}

// Names of visitors' own uploads, which have server ids such as "u_3f9c..."
const uploadNames: Record<string, string> = {}
export const nameUpload = (id: string, name: string) => {
  uploadNames[id] = name
}

export const dbName = (id: string) => DATABASES[id]?.name ?? uploadNames[id] ?? id

/** What a clue says in the case file, in plain words. */
export function clueTitle(step: Step): string {
  const args = (step.args ?? {}) as Record<string, string>
  const failed = (step.output ?? '').startsWith('Error')
  switch (step.tool ?? step.kind) {
    case 'describe_table':
      return failed ? `Looked for a table called ${args.table}` : `Examined the ${args.table} table`
    case 'find_values':
      return args.contains
        ? `Checked how ${args.column} spells “${args.contains}”`
        : `Listed the values in ${args.column}`
    case 'run_sql':
      return failed ? 'Tried a query that failed' : 'Tested a query'
    case 'submit_answer':
      return failed ? 'Submitted a query that failed' : 'Submitted the final query'
    case 'give_up':
      return 'Decided the data can’t answer this'
    // Steps from the fixed pipeline
    case 'tables':
      return `Picked the tables: ${(step.tables ?? []).join(', ')}`
    case 'sql':
      return 'Wrote a query'
    case 'fix':
      return 'Rewrote the query'
    case 'run':
      return step.ok ? 'Ran the query' : 'Ran a query that failed'
    case 'note':
      return step.text ?? 'Note'
    default:
      return step.kind
  }
}

/** The SQL a clue carries, if any, for showing as evidence. */
export function clueSql(step: Step): string | null {
  const sql = (step.args as Record<string, unknown> | undefined)?.sql ?? step.sql
  return typeof sql === 'string' ? sql : null
}

/** Steps worth filing as clues. The model's own notes are mostly scratch work. */
export const isClue = (step: Step) =>
  !['verdict', 'unsolved', 'crash'].includes(step.kind) && !(step.kind === 'note' && !step.text?.includes('invalid'))
