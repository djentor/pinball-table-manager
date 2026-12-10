# Pinball Table Manager

A small local app for managing every table (swappable playfield) in the modular machine.
It runs on your Mac and opens in your browser. All data is plain YAML in the PINBALL folder,
so you, Claude in the project, and the app can all edit the same files.

## Start it

Double-click `start.command` in Finder (or run `./start.command` in Terminal).
The first run sets up a tiny Python environment with PyYAML, then opens http://127.0.0.1:8420.
Stop it with Ctrl+C in the Terminal window.

If macOS blocks the double-click, right-click the file and choose Open once.

## Where the data lives

The data source of truth is the GitHub repo `djentor/pinball-table-manager` (the hosted app commits
every edit there). On the Mac you can run the app two ways:

- **Against GitHub (recommended):** create `manager/.env` with
  ```
  TM_BACKEND=github
  TM_REPO=djentor/pinball-table-manager
  GITHUB_TOKEN=<your token>
  ```
  You see the same data as the hosted app, and the Open folder buttons and local asset scan
  still work for big files on the PINBALL drive.
- **Local files:** without `.env`, the app reads YAML next to `manager/` in whatever folder it's in.

Paths in the data (mockup, resources_folder, link paths) are relative to the PINBALL folder,
except small images in `tables/<id>/media/`, which live in the repo.

See the repo README for the file layout and DEPLOY.md for hosting.
