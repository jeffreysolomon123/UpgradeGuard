import re
from collections import Counter

from rich.console import Console
from rich.table import Table
from rich.text import Text

from pipeline import AssessmentRun


# Ranking: most urgent first. "error" sits above "safe" on purpose —
# a dependency we failed to assess is unknown, not safe.
RISK_ORDER = {"high-risk": 0, "needs-review": 1, "error": 2, "safe": 3}

RISK_STYLES = {
    "high-risk": "bold white on red",
    "needs-review": "bold black on yellow",
    "error": "bold white on magenta",
    "safe": "bold black on green",
}

SOURCE_LABELS = {
    "structured": "release notes",
    "diff_fallback": "commit diff",
}

MAX_REASON_CHARS = 260


def rank_results(results: list[dict]) -> list[dict]:
    """Sort high-risk → needs-review → error → safe, then by package name."""
    return sorted(
        results,
        key=lambda r: (RISK_ORDER.get(r.get("risk_label"), len(RISK_ORDER)), r["package_name"]),
    )


def summarize_reasoning(reasoning: str | None) -> str:
    """First sentence of the verdict's reasoning, capped so the table stays scannable."""
    if not reasoning:
        return "—"
    first = re.split(r"(?<=[.!?])\s+", reasoning.strip(), maxsplit=1)[0]
    if len(first) > MAX_REASON_CHARS:
        first = first[:MAX_REASON_CHARS].rstrip() + "…"
    return first


def describe_evidence(result: dict) -> str:
    """Compact, factual summary of what the verdict was based on."""
    if result.get("risk_label") == "error":
        return "—"

    lines = []

    breaking = result.get("breaking_change_candidates") or []
    source = SOURCE_LABELS.get(result.get("changelog_source"), "no changelog data")
    lines.append(f"{len(breaking)} breaking ({source})")

    usage = result.get("usage_locations") or []
    if usage:
        file_count = len({u["file"] for u in usage})
        lines.append(f"{len(usage)} call site(s) in {file_count} file(s)")
    else:
        lines.append("no usage found")

    if result.get("retry_count", 0) > 0:
        lines.append("+ targeted re-check")

    return "\n".join(lines)


def build_table(run: AssessmentRun) -> Table:
    table = Table(
        title=f"Dependency Upgrade Risk — {run.source}",
        title_style="bold",
        header_style="bold cyan",
        show_lines=True,
        expand=True,
    )
    table.add_column("Package", style="bold", no_wrap=True)
    table.add_column("Upgrade", no_wrap=True)
    table.add_column("Risk", justify="center", no_wrap=True)
    table.add_column("Evidence", style="dim")
    table.add_column("Why", ratio=1)

    for r in rank_results(run.results):
        label = r.get("risk_label") or "error"
        upgrade = Text(f"{r['current_version']} → {r['target_version'] or '?'}")
        upgrade.append(f"\n{r['bump_severity']}", style="dim")

        table.add_row(
            r["package_name"],
            upgrade,
            Text(f" {label.upper()} ", style=RISK_STYLES.get(label, "bold")),
            describe_evidence(r),
            summarize_reasoning(r.get("reasoning")),
        )

    return table


def build_summary(run: AssessmentRun) -> Text:
    counts = Counter(r.get("risk_label") for r in run.results)
    skipped = len(run.outdated) - len(run.queued)

    summary = Text()
    for label in RISK_ORDER:
        if counts.get(label):
            summary.append(f" {counts[label]} {label} ", style=RISK_STYLES[label])
            summary.append("  ")

    summary.append(
        f"\n{run.total_dependencies} dependencies · {len(run.outdated)} outdated · "
        f"{len(run.queued)} investigated · {skipped} skipped as minor/patch (semver-safe)",
        style="dim",
    )
    return summary


def render_report(run: AssessmentRun, console: Console | None = None):
    console = console or Console()

    if not run.results:
        console.print(
            f"[green]Nothing to investigate[/green] — {len(run.outdated)} outdated "
            f"dependencies, all minor/patch bumps (semver-safe)."
        )
        return

    console.print()
    console.print(build_table(run))
    console.print(build_summary(run))
