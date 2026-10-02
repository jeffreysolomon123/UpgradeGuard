import json
import os
import time
from dataclasses import dataclass
from typing import Callable

from agents.scanner import scan_dependencies, filter_for_investigation
from agents.repo_fetcher import resolve_codebase_path, cleanup_temp_repo
from graph import build_graph


@dataclass
class AssessmentRun:
    """Everything the report needs from one end-to-end run."""
    source: str                 # the URL or path the user passed in
    total_dependencies: int     # everything listed in package.json
    outdated: list[dict]        # scanner output — has a newer version available
    queued: list[dict]          # what filter_for_investigation sent through the graph
    results: list[dict]         # one final graph state per queued dependency (or an error row)


def load_package_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("dependencies", {})


def make_initial_state(pkg: dict, codebase_path: str) -> dict:
    return {
        "package_name": pkg["name"],
        "current_version": pkg["current_version"],
        "target_version": pkg["latest_version"],
        "bump_severity": pkg["bump_severity"],
        "codebase_path": codebase_path,
        "repo_owner": None,
        "repo_name": None,
        "release_notes": None,
        "breaking_change_candidates": None,
        "changelog_source": None,
        "risk_label": None,
        "reasoning": None,
        "usage_locations": None,
        "usage_checked": None,
        "retry_count": 0,
        "extra_context": None,
    }


def run_assessment(
    path_or_url: str,
    on_package: Callable[[dict], None] | None = None,
) -> AssessmentRun:
    """
    Orchestration layer: clone once, scan package.json, then run the
    per-dependency graph for each queued package, reusing the same clone.

    The graph handles exactly one dependency per invocation, so anything
    that needs to see ALL results (ranking, the report) happens after this
    returns, not inside the graph.

    A dependency whose graph run raises is kept as an 'error' row rather
    than dropped — a failure to assess is not the same as safe.
    """
    local_path, is_temp = resolve_codebase_path(path_or_url)

    try:
        deps = load_package_json(os.path.join(local_path, "package.json"))
        outdated = scan_dependencies(deps)
        queued = filter_for_investigation(outdated)

        app = build_graph()
        results = []

        for i, pkg in enumerate(queued):
            if on_package:
                on_package(pkg)

            initial_state = make_initial_state(pkg, local_path)  # reuse the same clone
            try:
                results.append(app.invoke(initial_state))
            except Exception as e:
                print(f"  [warn] Pipeline failed for {pkg['name']}: {e}")
                results.append({
                    **initial_state,
                    "risk_label": "error",
                    "reasoning": f"Assessment failed: {e}",
                })

            if i < len(queued) - 1:
                time.sleep(1)  # be gentle with the GitHub / Groq rate limits

        return AssessmentRun(
            source=path_or_url,
            total_dependencies=len(deps),
            outdated=outdated,
            queued=queued,
            results=results,
        )
    finally:
        if is_temp:
            cleanup_temp_repo(local_path)
