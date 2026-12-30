# goblin
<img width="581" height="192" alt="image" src="https://github.com/user-attachments/assets/2312e915-3618-433c-86a1-364fef45576e" />

AI-powered **GitHub Project, Plugin & Skill Finder** (plus an SSRF-safe URL scraper) in Python. Give it a project idea and it searches GitHub, inspects top READMEs/files (`SKILL.md`, plugins, MCP configs, notebooks), and curates **Projects**, **Libraries & Plugins**, **Skills & Agent Tools**, and a **Starter Stack**.

## Install

Requires **Python 3.10+** and **Git**.

```bash
git clone https://github.com/madhusatyakumarkatta/goblin.git
cd goblin
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env             # Windows: Copy-Item .env.example .env
python goblin.py
```

Add an optional `NVIDIA_API_KEY` (and `NVIDIA_MODEL=qwen/qwen4-35b-a3b`) in `.env` for LLM ranking & `/prompt` — search still works without a key.

## Usage

In the REPL:
- Type any idea (e.g. `isolation forest`) or `/find <idea>`
- `/lang python`, `/stars 20` — filter results
- `/prompt [focus]` — save a copy-paste build prompt to `prompts/`
- `/save report.md` or `/save output.json` — export findings
- Paste any `http(s)://` URL or `/scrape <url> [goal]` — run the URL scraper
- Other: `/models`, `/model <id>`, `/provider <name>`, `/status`, `/reload`, `/help`, `/exit`

CLI:
```bash
python agent.py --idea "isolation forest" --lang python --output report.md
python agent.py --url https://example.com --goal "Extract the main heading and links"
```

## Optional APIs (`.env`)

| Key | Purpose | Source |
| --- | --- | --- |
| `GITHUB_TOKEN` | Raises GitHub limit (60 → 5,000 req/hr) | https://github.com/settings/tokens |
| `NVIDIA_API_KEY` | Free default LLM (planning, curation, `/prompt`) | https://build.nvidia.com/ |
| `GEMINI_API_KEY` / `OPENAI_API_KEY` | Alternative LLMs | AI Studio / OpenAI |
| `LLM_PROVIDER=ollama` | Local offline LLM | https://ollama.com |
| `FIRECRAWL_API_KEY` | JS-rendered pages in URL scraper | https://firecrawl.dev/ |

## Files

- `goblin.py` — interactive `rich` UI · `goblin_art.py` — ASCII banner
- `github_finder.py` — GitHub search, inspection, curation & Markdown export
- `agent.py` — CLI & multi-step scraping loop · `scraper.py` — SSRF-safe fetcher & HTML parser
- `llm.py` — NVIDIA NIM, Gemini, OpenAI & Ollama adapters · `config.py` — `.env` loader

## Security

Secrets are git-ignored and sent only via headers. Non-localhost API URLs require `https://`. GitHub output is validated against fetched repos; READMEs/pages are treated as untrusted data. `scraper.py` blocks private/loopback/metadata IPs, embedded creds, and unsafe redirects (use `--allow-private` / `--ignore-robots` only for authorized local tests). `/save` blocks `.env*`/`.git` and allows only `.json`, `.txt`, or `.md`.

## Author

Madhu Satyakumar
