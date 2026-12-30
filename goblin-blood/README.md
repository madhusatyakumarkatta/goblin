# goblin (Blood Port)

A port of **goblin** — the AI-powered GitHub Project, Plugin & Skill Finder and SSRF-safe URL scraper — written in **[Blood](https://blood-lang.org/)** (`anomalyco/blood`).

The original Python files in the repository root are untouched; this port lives in `goblin-blood/`.

## Structure

| Blood file | Python equivalent | Role |
| --- | --- | --- |
| `package.blood` | `requirements.txt` | Package manifest, dependency & host capability declarations (`caps`) |
| `src/main.blood` | `agent.py` (`main`) + `goblin.py` (`main`) | Host capability wiring (`provide`), CLI & REPL dispatch |
| `src/art.blood` | `goblin_art.py` | LazyVim-style ANSI Shadow `GOBLIN` banner & dark-green box renderer |
| `src/config.blood` | `config.py` | `.env` parser/loader, `Settings`, URL parser, HTTPS/loopback validation, bounds clamping |
| `src/llm.blood` | `llm.py` | `<think>` & fenced JSON extractor + NVIDIA NIM, Gemini, OpenAI, and Ollama adapters |
| `src/scraper.blood` | `scraper.py` | `ScrapedPage`, IPv4/IPv6 SSRF guard, per-hop redirect validation, `robots.txt`, pure-Blood HTML parser, Firecrawl adapter |
| `src/github_finder.blood` | `github_finder.py` | GitHub REST API search, README/artifact inspection, LLM query planning & curation, Markdown formatter, `/prompt` generator |
| `src/agent.blood` | `agent.py` | Multi-step URL scraping loop, `--same-domain` guard, CLI argument parser |
| `src/repl.blood` | `goblin.py` | Interactive REPL and slash commands (`/find`, `/prompt`, `/lang`, `/stars`, `/scrape`, `/goal`, `/provider`, `/models`, `/model`, `/steps`, `/robots`, `/save`, `/last`, `/status`, `/reload`, `/clear`, `/help`, `/exit`) |

## Blood Features Used

- **Explicit typed effects (`needs` / `fails`)**: Every function that touches stdio, files, environment variables, DNS, or HTTP declares them explicitly in its signature — making pure helpers directly testable and I/O functions mockable via `provide { ... }` (e.g. `std.sys.MemFs`, `http.Client.Stub`).
- **No semicolons, no `let mut`, no `impl` blocks**: Methods use `pub fn Type.method(...)` dot-syntax; `let` bindings are mutable by default.
- **`@derive(std.Json, Show, Eq)`**: Automatic serialization/deserialization for request/response payloads and reports.
- **Inline `test "..." { ... }` blocks**: Unit tests live directly alongside the modules covering `.env` parsing, API URL validation, bounds clamping, `<think>`/fence JSON extraction, SSRF IP blocking, `robots.txt`, HTML parsing, repo-name validation, `slugify`, protected path checks, CLI parsing, and REPL command routing.

## Security Safeguards Preserved

- Secrets (`NVIDIA_API_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `GITHUB_TOKEN`, `FIRECRAWL_API_KEY`) are sent exclusively in HTTP headers.
- Non-loopback LLM API base URLs must use `https://`.
- Hardcoded `https://api.github.com` base URL, strict `owner/repo` validation (no `..`), rate-limit handling (403/429), and post-validation ensuring LLM curation only returns repos actually fetched from GitHub.
- SSRF guard blocks `localhost`, `localhost.localdomain`, `.local`, embedded URL credentials, control chars, IPv4-mapped IPv6 (`::ffff:*`), private/loopback/link-local/metadata/multicast/reserved/unspecified IPs, enforces max 5 redirects with per-hop validation, 2 MB response cap, and allowed content types.
- Firecrawl always forces `allow_private: false`.
- Untrusted-data prompt-injection framing on all LLM prompts, `--max-steps` capped at `1..20`, and `--same-domain` host restriction.
- `/save` and `save_prompt_file` refuse `.env*` / `.git` paths, and `/save` restricts output extensions to `.json`, `.txt`, or `.md`.

## Building & Running

> **Pre-alpha & Windows note:** Blood is in early pre-alpha, and native Windows support is experimental. On Windows, the Blood maintainers recommend installing and running Blood inside **WSL (Ubuntu)** with `clang` and `lld`.
>
> Because no `blood` compiler was installed in this environment, this port has **not** been compiled or executed with `blood check` / `blood test` yet.

```bash
# Install Blood (Linux / macOS / WSL Ubuntu)
curl -fsSL https://blood-lang.org/install.sh | sh
export PATH="$HOME/.blood/bin:$PATH"

cd goblin-blood
blood check
blood test

# Interactive REPL
blood run

# CLI mode
blood run -- --idea "i wanna build a project on isolation forest" --lang python --output report.md
blood run -- --url https://example.com --goal "Extract the main heading and links"
```

### Stdlib / Package Signatures to Verify Locally

Because Blood's pre-alpha standard library evolves rapidly, use `blood guide` and `blood show <symbol>` if `blood check` flags any API name differences:

- `package.blood` manifest syntax (`deps` / `caps` / `entry`)
- `http.Client.get`, `http.Client.get_no_redirect`, `http.Client.post`, `http.url_encode`, `http.DnsLookup.resolve`, `http.ClientFetchConfig`
- `std.Json.parse`, `std.Json.decode<T>`, `std.Json.stringify`, `std.Json.stringify_pretty`, and `std.Json.Value` helper methods (`get_str`, `get_u64`, `get_array`, `get_object`, `get_path_str`, `get_path_array`)
- `std.sys.Fs` (`read_to_string`, `write_string`, `create_dir_all`), `std.sys.Env.get`, `std.sys.Args.get_all`, `std.io.StdinLineReader`
- Note on `--allow-private`: `main.blood` passes `allow_private_ips: false` to `http.ClientFetchConfig`. If you pass `--allow-private` for authorized local testing, construct `http.ClientFetchConfig` with `allow_private_ips: true` in that branch (or enable it only when running against local Ollama).
- Note on Blood's pre-alpha warning: per `blood-lang.org` / `anomalyco/blood`, Blood's TLS/crypto modules are not yet production-audited.
