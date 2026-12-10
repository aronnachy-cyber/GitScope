# GitScope

GitScope is a lightweight repository explorer. Analyze a public GitHub repository or upload a local repository as a ZIP archive.

## Features
- Expandable repository file tree
- File and folder counts, repository size, and language breakdown
- Largest files overview
- In-browser file preview with syntax-aware highlighting
- Public GitHub URL analysis and local ZIP upload
- No API key required for public repositories

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000.

## Local repository support
Create a ZIP of your project folder and upload it in GitScope. The archive is scanned in memory; it is not extracted to an arbitrary filesystem path.

## Deploy on Render
This repository includes a `render.yaml` Blueprint.

## Limits
GitHub analysis currently supports public repositories. The scanner skips common dependency/build folders and caps the number of indexed files to keep requests responsive.

## License
MIT
