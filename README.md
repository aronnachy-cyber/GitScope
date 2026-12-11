# GitScope

GitScope is an open-source repository intelligence workspace. Analyze public GitHub repositories or upload local repository ZIP archives.

## Features
- File/folder totals, repository size, default branch and stars.
- Expandable file explorer, file sizes and filename filtering.
- Read-only source preview for GitHub and local ZIP files.
- Language distribution and largest-file overview.
- Dependency inventory for package.json, requirements.txt, pyproject.toml, Cargo.toml, go.mod, Gemfile, composer.json, Maven, Gradle and Pub manifests.
- Recent commits, contributors and branches for public GitHub repositories.
- Responsive dark interface; no API key required for public repositories.

## Run locally
Python 3.10+ recommended.
\`\`\`bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
\`\`\`
Open http://127.0.0.1:5000.

## GitHub Pages frontend
The static frontend is published from `docs/` using `.github/workflows/pages.yml`. Set the repository Pages source to **GitHub Actions** if GitHub asks for it. The frontend calls the Flask API at `https://gitscope.onrender.com` by default. Deploy the backend on Render using the Blueprint below before expecting analysis, ZIP uploads and previews to work. If your Render URL differs, set `window.GITSCOPE_API_BASE` before `app.js` in `docs/index.html`.

## Render
Connect this repository to Render and create a Blueprint from render.yaml. Gunicorn serves the app and /health is the health check.

## API
- GET /health
- POST /api/analyze/github with JSON {"url":"https://github.com/owner/repo"}
- POST /api/analyze/zip with multipart field archive
- POST /api/file for source preview; local previews use preview_token returned by ZIP analysis.

## Limits and notes
- Public GitHub repositories only.
- ZIP upload: 30 MB; expanded archive: 120 MB; at most 3,000 indexed files.
- Individual source preview limit: 700 KB.
- Common dependency/build directories are skipped.
- ZIP contents are read in memory, not extracted to arbitrary filesystem paths.
- Local preview tokens are short-lived and held in process memory. For multi-worker hosting, use one worker or add shared storage.
- Dependency parsing is heuristic, not a full package-manager lockfile resolver. GitHub API rate limits apply.
- GitScope is not a security scanner.

## Tests
python -m unittest discover -s tests -v

## License
MIT
