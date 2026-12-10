# Hosting

## GitHub Pages (what's in use)

The web app is published as a static page from the public repo `djentor/table-manager-app`
(https://djentor.github.io/table-manager-app/). The page holds no data. In the browser it reads
and commits the YAML in this private repo through the GitHub API, using a token you paste once
per device. The token stays in that browser's local storage.

**Token:** https://github.com/settings/personal-access-tokens/new
- Repository access: Only select repositories, `djentor/pinball-table-manager`
- Permissions: Contents, Read and write
- Pick an expiry. When it runs out, the page asks you to connect again.

**Publishing app changes:** the app source lives in `manager/static/` here. Copy
`manager/static/index.html` to the root of `table-manager-app` and the rest of
`manager/static/` (app.js, gh-backend.js, js-yaml.min.js, styles.css) into its `static/` folder,
then push. Pages redeploys in a minute or so.

## On the Mac

`manager/start.command` runs the same app with a small Python server, which adds Open folder and
the scan of big local files on the PINBALL drive. See `manager/README.md`.

## Cloud Run (optional, not set up)

If you ever want Google sign-in instead of a token, see `DEPLOY-cloud-run.md`.
