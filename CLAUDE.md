# Notes for Claude: Table Manager repo

This repo is the source of truth for the Table Manager's data. The web app (GitHub Pages) commits every edit
here. When Mat asks you to add notes, tasks, parts or modes, edit these YAML files and commit
(pull first; the app may have committed since). Keep YAML valid and keep keys in these shapes.

## Tasks: `planner/tasks.yaml`
```yaml
tasks:
- id: t-<short unique>        # e.g. t-20261210a
  text: One line, starts with a verb
  details: optional longer text
  table: it-derry             # table folder id, core, or '' for general
  done: false
  priority: normal            # high, normal, low
  source: claude              # claude or manual
  source_link: https://claude.ai/...   # the chat or doc it came from
  note_ids: [n-002]           # optional links to notes
  created: '2026-12-10'
```

## Notes: `planner/notes.yaml`
```yaml
notes:
- id: n-<short unique>
  title: Short title
  table: it-derry             # or core, or ''
  tags: [ideas]
  body: Markdown text
  created: '2026-12-10'
  updated: '2026-12-10'
```
A task links to notes through `note_ids`; the note side is derived, so only edit the task.

## Tables
`tables/<id>/` holds `table.yaml`, `hardware.yaml`, `rules.yaml`, `visuals.yaml`. `unit_cost` is a
number or null. Part `status` is one of: owned, to buy, ordered, to make. Mode `type` is one of:
location, multiball, feature, wizard.

Style for anything Mat reads: plain, conversational, no em dashes.

## Sim logic: `tables/<id>/sim.yaml`
A quick design model for the Sim tab, loosely based on MPF ideas. It is not MPF code.
```yaml
settings:
  balls: 3
  multiplier_var: losers        # score multiplier = 1 + this player variable
  vars: {losers: 0}             # player variables at game start
  var_max: {losers: 7}
  stack_locations: false        # only one location mode runs at a time
  crop: [0.04, 0.10, 0.50, 0.96] # optional zoom to the playfield on the mockup (left, top, right, bottom)
components:                     # things you can hit; x/y are 0 to 1 on the full mockup image
- {id: witcham_bank, name: Witcham 3-bank, kind: drop, score: 500, x: 0.11, y: 0.61}
logic:                          # keyed by the mode id in rules.yaml
  georgie:
    light_when: {hits: witcham_bank, count: 3}   # or {var: losers, gte: 7}; leave out = lit at game start
    start: red_gate             # component id(s), or game_start, ball_start, lit (start the moment it lights)
    timer: 45                   # seconds, optional
    hurry: {from: 2000000, to: 250000}   # value counts down over the timer; use score: hurry in a step
    balls: 3                    # multiball: balls in play when it starts, ends when back to one ball
    steps:                      # done in order
    - {text: Hit the paper boat, hits: paper_boat, count: 3, score: 100000}   # hits can be a list (any of)
    complete: {score: 500000, add: {losers: 1}, say: Bill joins the Losers' Club}
    repeat: false               # true = goes back to unlit after completing
    fail: lit                   # where it goes on timeout or drain: lit or off
    persist: false              # true = survives drains (always-on features)
    on_drain: {add: {losers: -1}, say: A Loser falls}
    extra_time: {neibolt_well: 10}
    hit_scores: {pops: 5000}    # extra points while running
    combos: [{name: Captive orbit bonus, hits: [captive_ball, orbit], within: 2, score: 150000}]
```
