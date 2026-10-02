import os

import typer
from rich.console import Console

from agents.repo_fetcher import is_github_url
from pipeline import run_assessment
from report import render_report


app = typer.Typer(
    add_completion=False,
    help="Assess which outdated npm dependencies are actually risky to upgrade for a given codebase.",
)
console = Console()


@app.callback()
def main():
    """Dependency upgrade risk assessor."""
    # An explicit callback keeps `scan` as a named subcommand, even while it's the only one


@app.command()
def scan(
    target: str = typer.Argument(..., help="GitHub repo URL (https://github.com/owner/repo) or local path to a project"),
):
    """Scan a project's package.json and rank its outdated dependencies by upgrade risk."""
    if not is_github_url(target) and not os.path.isdir(target):
        console.print(f"[red]Error:[/red] '{target}' is not a GitHub URL or an existing directory.")
        raise typer.Exit(code=1)

    with console.status(f"Scanning {target}…") as status:
        def on_package(pkg: dict):
            status.update(f"Investigating [bold]{pkg['name']}[/bold] "
                          f"({pkg['current_version']} → {pkg['latest_version']})…")

        try:
            run = run_assessment(target, on_package=on_package)
        except FileNotFoundError:
            console.print(f"[red]Error:[/red] no package.json found at the root of {target}.")
            raise typer.Exit(code=1)
        except RuntimeError as e:  # clone failure from repo_fetcher
            console.print(f"[red]Error:[/red] {e}")
            raise typer.Exit(code=1)

    render_report(run, console)


if __name__ == "__main__":
    app()
