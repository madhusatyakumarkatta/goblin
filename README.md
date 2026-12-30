# goblin
<img width="581" height="192" alt="image" src="https://github.com/user-attachments/assets/2312e915-3618-433c-86a1-364fef45576e" />
<img width="1457" height="755" alt="image" src="https://github.com/user-attachments/assets/b503dc8b-c576-496b-970f-29ef657d61f8" />


An AI-powered **GitHub Project, Plugin & Skill Finder** (plus a basic URL scraper) in Python.

Give it a project idea — like `"i wanna build a project on isolation forest"` — and it searches the official GitHub REST API, inspects top READMEs and repo files (detecting `SKILL.md`, plugins, MCP configs, notebooks, and examples), and uses your configured LLM (NVIDIA NIM by default) to return curated **Projects**, **Libraries & Plugins**, **Skills & Agent Tools**, **Skills to Learn**, and a **Starter Stack**.

## Installation

### Prerequisites
- **Python 3.10+**
- **Git**
- *(Optional)* A free **NVIDIA NIM** API key from https://build.nvidia.com/ for smart ranking, summaries, and `/prompt` generation (search still works without a key)

### 1. Clone the repository

```powershell
git clone https://github.com/madhusatyakumarkatta/goblin.git
cd goblin
```

### 2. Create and activate a virtual environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```powershell
pip install -r requirements.txt
```

### 4. Configure environment variables

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env
```

**macOS / Linux:**
```bash
cp .env.example .env
```

Open `.env` and add your free API key (optional — leave blank for basic no-LLM search):

```env
NVIDIA_API_KEY=nvapi-your-key-here
NVIDIA_MODEL=qwen/qwen4-35b-a3b
```

*(Optional: add `GITHUB_TOKEN` to raise GitHub's rate limit from 60 to 5,000 req/hr.)*

### 5. Run Goblin

```powershell
python goblin.py
```

## Quick Start

Inside the interactive terminal:
- Type **any project idea** directly (e.g. `i wanna build a project on isolation forest`) or `/find <idea>`
- Filter with `/lang python` and `/stars 20`
- Build a copy-paste project prompt from those repos with `/prompt` (or `/prompt build a fraud dashboard with Streamlit`) — automatically saved to `prompts/<slug>_prompt.md`
- Save raw findings with `/save report.md` (formatted Markdown) or `/save output.json` (full JSON)
- Paste any `http(s)://` URL directly (or `/scrape <url> [goal]`) to use the general URL scraper
- Other commands: `/models`, `/model <id>`, `/provider <name>`, `/status`, `/reload`, `/help`

### CLI Usage

```powershell
# Find GitHub projects, libraries, plugins & skills
python agent.py --idea "i wanna build a project on isolation forest" --lang python --output report.md

# Scrape a specific URL
python agent.py --url https://example.com --goal "Extract the main heading and links"
```

Pass `--ignore-robots` / `--allow-private` only for authorized local testing.

## APIs Needed — When & Where

| API | When you need it | Where to get it | Where to put it |
| --- | --- | --- | --- |
| **GitHub API** | Always used by the project/skill finder — **no key required** for public repos (~10 searches/min, 60 core req/hr) | Optional: https://github.com/settings/tokens | Optional `GITHUB_TOKEN` in `.env` (raises limit to 5,000 req/hr) |
| **NVIDIA NIM** *(recommended free cloud)* | Query planning, README analysis, ranking & categorizing results | https://build.nvidia.com/ | `NVIDIA_API_KEY` in `.env` (starts with `nvapi-`) |
| **Gemini / OpenAI** *(alternatives)* | Same as NVIDIA NIM | AI Studio / OpenAI Platform | `GEMINI_API_KEY` or `OPENAI_API_KEY` in `.env` |
| **Ollama** *(local, free)* | Offline LLM mode | https://ollama.com | Set `LLM_PROVIDER=ollama` in `.env` |
| **Firecrawl** *(optional)* | Only for JS-rendered SPAs in the URL scraper | https://firecrawl.dev/ | `FIRECRAWL_API_KEY` in `.env` |

## Project Files

- `github_finder.py` — GitHub REST API search, README/artifact inspection, LLM query planning & curation, Markdown formatter
- `agent.py` — CLI (`--idea` and `--url`) and multi-step URL scraping loop
- `goblin.py` — interactive `rich` terminal UI
- `goblin_art.py` — LazyVim-style ANSI Shadow GOBLIN banner in dark green
- `scraper.py` — SSRF-safe `httpx` fetcher, `robots.txt` check, `lxml` parser, optional Firecrawl hook
- `llm.py` — minimal REST adapters for NVIDIA NIM, Gemini, OpenAI, and Ollama
- `config.py` — lightweight `.env` loader and settings validation

## Security Safeguards

- **Secrets hygiene:** `.env`, `.env.*` (except `.env.example`), `*.key`, `*.pem`, logs, `prompts/`, and `output*.json` are git-ignored. API keys are always sent via HTTP headers, never URL query strings.
- **GitHub API safety:** Hardcoded `https://api.github.com` base URL, strict `owner/repo` regex validation, rate-limit handling, and post-validation ensuring LLM output only references repos actually returned by GitHub.
- **SSRF protection:** `scraper.py` blocks `localhost`, private/internal/link-local/metadata IPs, embedded URL credentials, and unsafe redirect hops (max 5). Pass `--allow-private` only for authorized local testing.
- **Prompt-injection & scope limits:** Both scraped pages and GitHub READMEs/descriptions are explicitly treated as untrusted data; `--max-steps` is capped at `20`; `--same-domain` restricts URL crawling to the starting host.
- **Safe transport & export:** Non-localhost API base URLs require `https://`, and `/save` refuses to overwrite `.env*` or `.git` paths (allowing only `.json`, `.txt`, or `.md`).

## Author

Madhu Satyakumar
