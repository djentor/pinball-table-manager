# Pinball Table Manager

One place to document and manage every table (swappable playfield) of the modular homebrew
pinball machine: overview, hardware and costs, rules and modes, visuals, notes, tasks and resources.

This repo holds both the app (`manager/`) and its data (plain YAML). Every save in the hosted app
is a commit here, so you get full history, and any Claude chat can edit the same files.

| Path | What it holds |
| --- | --- |
| `tables/<id>/table.yaml` | Name, tagline, description, tags, version, status, links, decision log, `code_repo` |
| `tables/<id>/hardware.yaml` | Parts: name, category, part_no, vendor, url, unit_cost, qty, status, notes |
| `tables/<id>/rules.yaml` | Modes and features |
| `tables/<id>/visuals.yaml` | Pinned asset folders and files |
| `tables/<id>/media/` | Small images the hosted app shows (mockups) |
| `core/` | The Core System (cabinet, lower third, CobraPin), same files as a table |
| `planner/tasks.yaml`, `planner/notes.yaml` | Tasks and notes for every table |
| `resources/resources.yaml` | Shared resource library |

Each game's code lives in its own repo (the IT table uses `djentor/pin-base`).
Big files (STLs, art, video) stay on the Mac's PINBALL drive.

- Hosting on Google Cloud Run: see [DEPLOY.md](DEPLOY.md).
- Running on the Mac: see [manager/README.md](manager/README.md).
