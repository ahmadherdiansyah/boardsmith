# pcb-dashboard: design and plan

**Why.** A pcb-from-scratch project spreads its state over design.toml, reports, pictures and order files. One page
should show how far a board is, what waits for the user, and the reports, without opening files one by one.

**What.** One command opens a page on this computer. Tabs: Overview (stages, holds, approval awaited, unverified
numbers), Checks (five results, skips stand out), Board (pictures; click a finding to see where it is), Power and heat
(voltage per load and temperature against limits), Decisions, Files. It refreshes when project files change.
Indonesian and English.

**Rules.** View only: approvals stay in the conversation with Claude. Local only: listens on 127.0.0.1 and refuses
other host names. Python 3.11 standard library, plain HTML/CSS/JS, no download at run time. A missing or broken report
is shown as missing or broken, never as passed. File text is never run as HTML,
except KiPI's own report (`*.kipi-report.html`), which runs sandboxed: no origin, no network.

**Not in scope.** Editing, approving, starting checks, phones, sharing, accounts.

**Approaches.** (1) Small local server, chosen: live, no dependencies. (2) Generated single HTML file: simple to
send, but stale the moment a file changes. (3) Hosted app: reachable anywhere, but private designs leave the computer
and it needs logins.

## Parts

| Part | Job |
|---|---|
| `pcb-from-scratch/scripts/pcbflow.py` `review(d)` | the only place that decides done, hold and next; `status` prints it, the page shows it |
| `kipi/scripts/solve.py --json FILE --report` | result as `{"schema": "kipi-result/1", "mode": "dc|heat|ac", ...}`, KiPI's report and its maps |
| `pcb-dashboard/scripts/dashboard.py` | `find_projects(roots)`, `read_project(folder)`, `serve(...)` |
| `pcb-dashboard/scripts/web/` | the page |

## Tests that pin it

Backup copies inside a project are not projects. Broken design.toml, broken judge.json and no reports at all still give
a page that says so. Paths outside the project, hidden files and links out of it are refused. A foreign Host header is
refused. Only GET works. Markup in a project name shows as text. A changed file changes the version.
