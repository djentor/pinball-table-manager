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
