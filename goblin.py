"""Interactive terminal UI for the goblin GitHub Project/Skill Finder & URL scraper.

Launch with:
    python goblin.py
"""

from __future__ import annotations

import json
import shlex
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from agent import run_agent
from config import Settings, get_settings, load_dotenv
from github_finder import (
    build_project_prompt,
    find_github_resources,
    format_report_markdown,
    save_prompt_file,
)
from goblin_art import render_goblin_banner
from llm import list_nvidia_models

VALID_PROVIDERS = ("auto", "nvidia", "gemini", "openai", "ollama", "none")
DEFAULT_GOAL = "Extract the page title, summary, key headings, and main links."


def _current_settings(state: dict[str, Any]) -> Settings:
    settings = get_settings(provider_override=state["provider_override"])
    if state.get("nvidia_model_override"):
        settings = replace(settings, nvidia_model=state["nvidia_model_override"])
    return settings


def _mask_status(value: str, optional: bool = False) -> str:
    if value:
        return "[green]set[/green]"
    return "[dim]not set (optional)[/dim]" if optional else "[dim]not set[/dim]"


def _render_status(console: Console, settings: Settings, state: dict[str, Any]) -> None:
    table = Table(title="Agent Configuration", show_header=False, box=None, pad_edge=False)
    table.add_column("Setting", style="cyan bold")
    table.add_column("Value")

    provider_override = state["provider_override"] or "auto"
    table.add_row("Provider", f"[bold]{settings.llm_provider}[/bold] (mode: {provider_override})")
    table.add_row("Language filter", state["language"] or "any")
    table.add_row("Min stars", str(state["min_stars"]))
    table.add_row("URL scraper goal", state["goal"])
    table.add_row("Max steps", str(state["max_steps"]))
    table.add_row("Respect robots.txt", "[green]on[/green]" if state["respect_robots"] else "[yellow]off[/yellow]")
    table.add_row("NVIDIA_API_KEY", _mask_status(settings.nvidia_api_key))
    table.add_row("NVIDIA_MODEL", settings.nvidia_model)
    table.add_row("GITHUB_TOKEN", _mask_status(settings.github_token, optional=True))
    table.add_row("GEMINI_API_KEY", _mask_status(settings.gemini_api_key, optional=True))
    table.add_row("OPENAI_API_KEY", _mask_status(settings.openai_api_key, optional=True))
    table.add_row("FIRECRAWL_API_KEY", _mask_status(settings.firecrawl_api_key, optional=True))
    console.print(Panel(table, border_style="cyan", expand=False))


def _render_help(console: Console) -> None:
    table = Table(title="Commands", show_header=True, header_style="bold magenta", box=None)
    table.add_column("Command", style="cyan")
    table.add_column("Description")
    rows = [
        ("<project idea>", "Search GitHub for relevant projects, plugins & skills"),
        ("/find <idea>", "Explicitly run the GitHub project/plugin/skill finder"),
        ("/prompt [focus]", "Turn last/saved repos into a ready-to-paste project prompt"),
        ("/lang <name|any>", "Filter GitHub results by language (e.g. /lang python)"),
        ("/stars <n>", "Set minimum GitHub stars filter (default: 0)"),
        ("<url> [goal]", "Direct URL scraper (fallback mode)"),
        ("/scrape <url> [goal]", "Same as pasting an http(s):// URL"),
        ("/goal <text>", "Set the default URL scraper goal"),
        ("/provider <name>", f"Switch provider: {', '.join(VALID_PROVIDERS)}"),
        ("/models", "List available NVIDIA NIM models"),
        ("/model <id>", "Switch NVIDIA model for this session"),
        ("/steps <n>", "Set max URL-agent steps (1-20)"),
        ("/robots <on|off>", "Toggle robots.txt enforcement"),
        ("/save [path]", "Save last result (.json or .md; default: output.json)"),
        ("/last", "Show the last result again"),
        ("/status", "Show current settings and API key status"),
        ("/reload", "Reload .env from disk"),
        ("/clear", "Clear the terminal screen"),
        ("/help", "Show this help table"),
        ("/exit", "Quit the terminal"),
    ]
    for cmd, desc in rows:
        table.add_row(cmd, desc)
    console.print(table)


def _render_repo_table(console: Console, title: str, items: list[dict[str, Any]], tag_key: str) -> None:
    if not items:
        return
    table = Table(title=title, show_header=True, header_style="bold cyan", expand=True)
    table.add_column("Repository", style="bold green", no_wrap=True)
    table.add_column("Stars", justify="right", style="yellow", width=7)
    table.add_column("Lang", width=10)
    table.add_column("Type/Role", width=18)
    table.add_column("Why relevant")
    for item in items:
        stars = str(item.get("stars", 0))
        lang = str(item.get("language", ""))
        tag = str(item.get(tag_key) or "")
        why = str(item.get("why_relevant") or "")
        url = str(item.get("url") or "")
        repo_cell = f"{item.get('name', '')}\n[dim]{url}[/dim]"
        artifacts = item.get("artifacts") or []
        if artifacts:
            why += f"\n[dim]Files: {', '.join(artifacts[:6])}[/dim]"
        table.add_row(repo_cell, stars, lang, tag, why)
    console.print(table)


def _render_github_report(console: Console, result: dict[str, Any]) -> None:
    queries = ", ".join(result.get("queries_used") or [])
    header = f"[bold green]GitHub Findings[/bold green] ({result.get('mode', '')})"
    if result.get("summary"):
        header += f"\n{result['summary']}"
    if queries:
        header += f"\n[dim]Queries: {queries}[/dim]"
    console.print(Panel(header, title=str(result.get("idea") or "Results"), border_style="green"))

    _render_repo_table(console, "Projects", result.get("projects") or [], "best_for")
    _render_repo_table(console, "Libraries & Plugins", result.get("libraries_plugins") or [], "type")
    _render_repo_table(console, "Skills & Agent Tools", result.get("skills_agent_tools") or [], "type")

    skills = result.get("skills_to_learn") or []
    stack = result.get("recommended_starter_stack") or []
    if skills or stack:
        lines: list[str] = []
        if skills:
            lines.append("[bold cyan]Skills to learn:[/bold cyan] " + ", ".join(skills))
        if stack:
            lines.append("[bold cyan]Starter stack:[/bold cyan] " + ", ".join(stack))
        console.print(Panel("\n".join(lines), border_style="cyan"))


def _render_result(console: Console, result: dict[str, Any]) -> None:
    if str(result.get("mode", "")).startswith("github:"):
        _render_github_report(console, result)
        return

    summary = str(result.get("summary") or "").strip()
    mode = str(result.get("mode") or "")
    header = f"[bold green]Done[/bold green] ({mode})"
    if "steps_used" in result:
        header += f" — steps: {result['steps_used']}"
    console.print(Panel(f"{header}\n{summary}" if summary else header, border_style="green"))

    payload = json.dumps(result, indent=2, ensure_ascii=False)
    preview = payload if len(payload) <= 6000 else payload[:6000] + "\n... [truncated — use /save to inspect full JSON]"
    console.print(Syntax(preview, "json", theme="monokai", word_wrap=True))


def _parse_url_and_goal(raw_args: str, default_goal: str) -> tuple[str, str]:
    stripped = raw_args.strip()
    if not stripped:
        raise ValueError("Please provide a URL (e.g. https://example.com).")
    parts = stripped.split(None, 1)
    url = parts[0]
    goal = parts[1].strip() if len(parts) > 1 and parts[1].strip() else default_goal
    return url, goal


def handle_command(
    line: str,
    console: Console,
    state: dict[str, Any],
) -> bool:
    """Process one terminal input line. Return False to exit the loop."""
    text = line.strip()
    if not text:
        return True

    if text.startswith("http://") or text.startswith("https://"):
        cmd = "/scrape"
        rest = text
    elif text.startswith("/"):
        parts = text.split(None, 1)
        cmd = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
    else:
        cmd = "/find"
        rest = text

    if cmd in ("/exit", "/quit"):
        return False

    if cmd == "/help":
        _render_help(console)
        return True

    if cmd == "/clear":
        console.clear()
        return True

    if cmd == "/status":
        _render_status(console, _current_settings(state), state)
        return True

    if cmd == "/lang":
        choice = rest.strip()
        if not choice:
            console.print(f"Current language filter: [bold]{state['language'] or 'any'}[/bold]")
        elif choice.lower() in ("any", "all", "none"):
            state["language"] = None
            console.print("[green]Language filter cleared (searching all languages).[/green]")
        else:
            state["language"] = choice
            console.print(f"[green]Language filter set to:[/green] [bold]{choice}[/bold]")
        return True

    if cmd == "/stars":
        try:
            n = int(rest.strip())
            if n < 0:
                raise ValueError
        except ValueError:
            console.print("[red]Please enter a non-negative integer (e.g. /stars 10).[/red]")
            return True
        state["min_stars"] = n
        console.print(f"[green]Minimum stars set to:[/green] {n}")
        return True

    if cmd == "/models":
        settings = _current_settings(state)
        try:
            with console.status("[cyan]Fetching available NVIDIA models...[/cyan]"):
                models = list_nvidia_models(settings, limit=60)
        except Exception as exc:
            console.print(f"[red]Error:[/red] {type(exc).__name__}: {exc}")
            return True
        if not models:
            console.print("[dim]No models returned.[/dim]")
        else:
            console.print(Panel("\n".join(models), title="NVIDIA NIM Models", border_style="cyan", expand=False))
            console.print("[dim]Use /model <id> to switch for this session.[/dim]")
        return True

    if cmd == "/model":
        model_id = rest.strip()
        if not model_id:
            console.print(f"Current NVIDIA model: [bold]{_current_settings(state).nvidia_model}[/bold]")
            return True
        state["nvidia_model_override"] = model_id
        console.print(f"[green]NVIDIA model set to:[/green] [bold]{model_id}[/bold]")
        return True

    if cmd == "/reload":
        load_dotenv(override=True)
        settings = _current_settings(state)
        console.print(f"[green]Reloaded .env.[/green] Active provider: [bold]{settings.llm_provider}[/bold]")
        return True

    if cmd == "/goal":
        if not rest.strip():
            console.print(f"Current URL scraper goal: [bold]{state['goal']}[/bold]")
        else:
            state["goal"] = rest.strip()
            console.print(f"[green]Default URL scraper goal updated:[/green] {state['goal']}")
        return True

    if cmd == "/provider":
        choice = rest.strip().lower()
        if choice not in VALID_PROVIDERS:
            console.print(f"[red]Invalid provider.[/red] Choose one of: {', '.join(VALID_PROVIDERS)}")
            return True
        state["provider_override"] = None if choice == "auto" else choice
        settings = _current_settings(state)
        console.print(f"[green]Provider set to:[/green] [bold]{settings.llm_provider}[/bold] (mode: {choice})")
        return True

    if cmd == "/steps":
        try:
            n = int(rest.strip())
            if not 1 <= n <= 20:
                raise ValueError
        except ValueError:
            console.print("[red]Please enter a number between 1 and 20.[/red]")
            return True
        state["max_steps"] = n
        console.print(f"[green]Max steps set to:[/green] {n}")
        return True

    if cmd == "/robots":
        choice = rest.strip().lower()
        if choice not in ("on", "off"):
            console.print("[red]Usage:[/red] /robots on  or  /robots off")
            return True
        state["respect_robots"] = choice == "on"
        console.print(f"[green]robots.txt enforcement:[/green] {choice}")
        return True

    if cmd == "/last":
        if state["last_result"] is None:
            console.print("[dim]No results yet. Type a project idea or /scrape <url> first.[/dim]")
        else:
            _render_result(console, state["last_result"])
        return True

    if cmd == "/save":
        if state["last_result"] is None:
            console.print("[dim]Nothing to save yet.[/dim]")
            return True
        raw_path = rest.strip()
        if raw_path:
            if len(raw_path) >= 2 and raw_path[0] == raw_path[-1] and raw_path[0] in ("'", '"'):
                target = Path(raw_path[1:-1])
            else:
                target = Path(shlex.split(raw_path, posix=False)[0])
        else:
            target = Path("output.json")
        resolved = target.resolve()
        if resolved.name.lower().startswith(".env") or ".git" in resolved.parts:
            console.print("[red]Refusing to overwrite protected file (.env / .git).[/red]")
            return True
        if resolved.suffix.lower() not in (".json", ".txt", ".md"):
            console.print("[red]Only .json, .txt, or .md output paths are allowed for /save.[/red]")
            return True
        last = state["last_result"]
        if resolved.suffix.lower() == ".md" and str(last.get("mode", "")).startswith("github:"):
            content = format_report_markdown(last)
        else:
            content = json.dumps(last, indent=2, ensure_ascii=False)
        resolved.write_text(content, encoding="utf-8")
        console.print(f"[green]Saved result to[/green] [bold]{resolved}[/bold]")
        return True

    if cmd == "/prompt":
        raw = rest.strip()
        source_path: Path | None = None
        custom_focus = raw
        if raw.startswith("--from "):
            after = raw[len("--from ") :].strip()
            parts = shlex.split(after, posix=False) if after else []
            if not parts:
                console.print("[red]Usage:[/red] /prompt --from output.json [your custom twist]")
                return True
            p_str = parts[0].strip('"').strip("'")
            source_path = Path(p_str)
            custom_focus = after[len(parts[0]) :].strip()

        source_result: dict[str, Any] | None = None
        if source_path is not None:
            try:
                loaded = json.loads(source_path.read_text(encoding="utf-8"))
                if not isinstance(loaded, dict):
                    raise ValueError("JSON file must contain an object.")
                source_result = loaded
            except Exception as exc:
                console.print(f"[red]Could not load {source_path}:[/red] {exc}")
                return True
        elif state["last_result"] is not None and str(state["last_result"].get("mode", "")).startswith("github:"):
            source_result = state["last_result"]
        elif Path("output.json").is_file():
            try:
                loaded = json.loads(Path("output.json").read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and str(loaded.get("mode", "")).startswith("github:"):
                    source_result = loaded
                    console.print("[dim]Loaded saved repos from output.json[/dim]")
            except Exception:
                pass

        if source_result is None:
            console.print(
                "[yellow]No GitHub results found yet.[/yellow] Search an idea first "
                "(e.g. [green]isolation forest[/green]) or run [cyan]/prompt --from output.json[/cyan]."
            )
            return True

        settings = _current_settings(state)
        with console.status(f"[cyan]Building your custom project prompt ({settings.llm_provider})...[/cyan]"):
            try:
                prompt_md = build_project_prompt(source_result, settings, custom_focus=custom_focus)
                label = custom_focus or str(source_result.get("idea") or "project")
                saved_path = save_prompt_file(prompt_md, label)
            except Exception as exc:
                console.print(f"[red]Error:[/red] {type(exc).__name__}: {exc}")
                return True

        console.print(Panel(prompt_md.rstrip(), title="Generated Project Prompt", border_style="#72e635"))
        console.print(f"[green]Saved prompt to[/green] [bold]{saved_path}[/bold]")
        return True

    if cmd == "/find":
        idea = rest.strip()
        if not idea:
            console.print("[red]Please describe a project idea (e.g. /find isolation forest).[/red]")
            return True
        settings = _current_settings(state)

        def on_progress(msg: str) -> None:
            console.print(f"  [dim]{msg}[/dim]")

        with console.status(f"[cyan]Searching GitHub for '{idea}'...[/cyan]"):
            try:
                result = find_github_resources(
                    idea=idea,
                    settings=settings,
                    language=state["language"],
                    min_stars=state["min_stars"],
                    on_progress=on_progress,
                )
            except Exception as exc:
                console.print(f"[red]Error:[/red] {type(exc).__name__}: {exc}")
                return True

        state["last_result"] = result
        _render_result(console, result)
        return True

    if cmd == "/scrape":
        try:
            url, goal = _parse_url_and_goal(rest, state["goal"])
        except ValueError as exc:
            console.print(f"[red]{exc}[/red]")
            return True

        settings = _current_settings(state)

        def on_step(step: int, total: int, action: str, reason: str) -> None:
            suffix = f" [dim]({reason})[/dim]" if reason else ""
            console.print(f"  [cyan]step {step}/{total}[/cyan] -> [bold]{action}[/bold]{suffix}")

        with console.status(f"[cyan]Running URL scraper ({settings.llm_provider}) on {url}...[/cyan]"):
            try:
                result = run_agent(
                    start_url=url,
                    goal=goal,
                    settings=settings,
                    max_steps=state["max_steps"],
                    respect_robots=state["respect_robots"],
                    on_step=on_step,
                )
            except Exception as exc:
                console.print(f"[red]Error:[/red] {type(exc).__name__}: {exc}")
                return True

        state["last_result"] = result
        _render_result(console, result)
        return True

    console.print(f"[yellow]Unknown command:[/yellow] {cmd} — type [cyan]/help[/cyan] for commands.")
    return True


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    console = Console()
    state: dict[str, Any] = {
        "provider_override": None,
        "nvidia_model_override": None,
        "language": None,
        "min_stars": 0,
        "goal": DEFAULT_GOAL,
        "max_steps": 5,
        "respect_robots": True,
        "last_result": None,
    }

    settings = _current_settings(state)
    console.print("\n")
    console.print(render_goblin_banner(color=console.is_terminal, width=console.width), no_wrap=True, overflow="crop")
    console.print(
        Panel(
            "[bold #228b22]GitHub Project, Plugin & Skill Finder[/bold #228b22]\n"
            f"Active provider: [bold]{settings.llm_provider}[/bold]\n"
            "[dim]Author: Madhu Satyakumar[/dim]",
            border_style="#1b5e20",
            expand=False,
        )
    )
    if settings.llm_provider == "none":
        console.print(
            "[dim]Tip: No LLM API key detected in .env. Search still works; add NVIDIA_API_KEY for smart ranking & summaries.[/dim]\n"
        )

    while True:
        try:
            prompt = f"[bold #228b22]goblin[/bold #228b22][dim]({_current_settings(state).llm_provider})[/dim]> "
            line = console.input(prompt)
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]Bye![/dim]")
            break

        if not handle_command(line, console, state):
            console.print("[dim]Bye![/dim]")
            break


if __name__ == "__main__":
    main()
