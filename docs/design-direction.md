# Design direction

Chosen at setup, before any interface is built. Both design skills were used: Hallmark (web-design-2) for the look, tasteskill (web-design) for the app-screen rules.

## The idea

Every question opens a **case file**. While the agent works, each step is filed as a clue: the tables it searched, the SQL it drafted, any error it fixed, the rows it checked. The answer is the **verdict**, printed large, with the SQL and result table underneath as evidence. If the agent isn't sure, the file is marked **"Case unsolved"** instead of a guessed answer.

**The interactive part:** watch the case file fill up step by step as the agent streams its work. Then open any clue to see the exact SQL and rows behind it.

This is what makes the interface specific to this project and not a generic chat window. The detective theme is where the fun comes from. The evidence is what makes the agent's answers trustworthy.

## Look: Hallmark theme "Halftone" (cream and vermilion)

Dealt 3/3 from seed `sql-sleuth-agent-tool-15fd·38fcecb4·2026-11-03·r0`, genre playful. Sticker and Werkstatt were the other two. Halftone was picked because its one-ink, screen-printed newspaper look suits old detective case files, and its "label panel" layout (a heavy rule, then name-value rows) fits a verdict with its evidence.

- **Paper and ink:** butter-cream paper, brown-black ink, one vermilion spot colour.
- **Type:** Ultra (a fat slab serif) for headings and the verdict; Chivo for everything else. Both are free on Google Fonts.
- **Surfaces:** 3px ink rules instead of boxes, square wells, no shadows, no gradients.
- **The dot screen:** a vermilion halftone dot pattern on one band or well per screen, never behind text.

Theme tokens are in the skill at `references/themes/halftone.md`. Generate them with `theme.mjs scaffold halftone --scope app` when the frontend is built.

## Behaviour: tasteskill app-screen rules

From `references/app-screens.md` (the "achromatic ledger" style was the closest of the three dealt):

- **Colour goes on data and actions only:** the primary button, the current selection, and good or bad states. The chrome itself stays ink on cream.
- **Result tables:** rules and alignment, numbers right-aligned in tabular figures, no zebra stripes.
- **Every data area has four states:** loading, empty, error and full. "Case unsolved" is a real state, not an error.
- **Motion shows state only:** a clue appearing as it is filed, a button pressing. Nothing decorative.
- **Layout:** a top bar (no sidebar); the case file in the centre; the database's tables in a side panel to browse.

## Checks before calling the UI done

- Run `sloplint.mjs --scope app --render` from web-design-2 and `inspect.mjs --app` from web-design; fix every FAIL.
- Then review against web-design's `references/web-interface-guidelines.md` for focus, keyboard use and contrast.
