# Record Label Radar

One independent music feed (22 labels) and a separate comedy feed (7 sources). No paid RSS service or API key. GitHub Actions checks once daily around 13:23 UTC, also manually. The first run discovers a backlog, not necessarily new releases. Native feeds are preferred where configured; otherwise public listing pages are scanned. Undated entries are tagged by discovery date. News may include singles and non-album announcements. Product links may include old items/restocks; titles are not guaranteed to be exact release names. No cross-label deduplication; repeated links within a label keep stable IDs. Sources can change or block automated requests; review the status table. No live deployment or live endpoint validation has been performed from the development environment.

## GitHub setup
1. Create a new **public** repository named `record-label-radar` in your GitHub account (separate from WFMU Record Radar).
2. Upload the contents of this ZIP to the repository root, including `.github/workflows/update.yml`. If the browser hides the `.github` folder, use Add file > Create new file and enter `.github/workflows/update.yml`, paste its contents, and commit. The `main` branch is expected.
3. In Settings > Pages > Build and deployment, choose **GitHub Actions** as Source.
4. In Settings > Actions > General > Workflow permissions, enable Read and write permissions if available. The workflow needs permission to commit history to main; branch protection must permit this.
5. Open Actions > Update Record Label Radar > Run workflow > main. After the green check, open Settings > Pages for the actual published address.
6. Add `/feed.xml` (music) or `/comedy.xml` (comedy) to the published address, then paste into Manual Play. The root page has both links and live source diagnostics.

The default site URL is `https://YOUR-USERNAME.github.io/record-label-radar/`. For a custom domain or Netlify, set repository Settings > Secrets and variables > Actions > Variables > `SITE_URL` to your public site URL, without a trailing slash. Netlify can publish the `public` directory from the repository; GitHub Pages is simplest and already configured by this workflow. No server needs to run on your computer. GitHub may disable schedules after 60 days of no repository activity, and schedules can be delayed; check Actions if updates stop. To add a source, edit `sources.json` and set `group` to `comedy` for comedy or omit for music. Respect each site's terms and access restrictions; do not bypass blocked sources.
