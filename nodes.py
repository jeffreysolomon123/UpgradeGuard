import os
from state import DependencyState
from agents.usage import find_js_files, parse_file, extract_imports, extract_call_sites, find_related_config_files, has_targeted_recheck_available
from agents.risk_matcher import determine_risk
from agents.changelog import (
    get_repo_info,
    fetch_release_notes,
    major_release_versions,
    parse_structured_breaking_changes,
    is_structured_and_reliable,
    fetch_commit_diff_summary,
    summarize_likely_breaking_changes,
)

from agents.repo_fetcher import resolve_codebase_path, cleanup_temp_repo


def changelog_node(state: DependencyState) -> DependencyState:
    package_name = state["package_name"]
    version = state["target_version"]

    repo_info = get_repo_info(package_name)

    if repo_info is None:
        return {
            **state,
            "repo_owner": None,
            "repo_name": None,
            "release_notes": None,
            "breaking_change_candidates": None,
            "changelog_source": "none",
            "reasoning": "Could not locate a GitHub repository for this package.",
        }
    is_major_bump = state["bump_severity"] == "major"

    # For a major bump, the X.0.0 release notes are where breaking changes
    # are documented — the target version's own notes are often just a patch.
    versions_to_check = []
    if is_major_bump:
        versions_to_check = major_release_versions(state["current_version"], version)
    if version not in versions_to_check:
        versions_to_check.append(version)

    notes_by_version = {}
    for v in versions_to_check:
        v_notes = fetch_release_notes(
            repo_info["owner"], repo_info["repo"], v, package_name=package_name
        )
        if v_notes:
            notes_by_version[v] = v_notes
        else:
            print(f"  [warn] No GitHub release notes found for {package_name} {v}")

    # Parse each release separately — the heading parser only reads the first section it finds
    breaking = []
    for v_notes in notes_by_version.values():
        breaking.extend(parse_structured_breaking_changes(v_notes) or [])
    breaking = list(dict.fromkeys(breaking)) or None

    notes = "\n\n".join(
        f"--- {v} ---\n{n}" for v, n in notes_by_version.items()
    ) if notes_by_version else None
    trustworthy = is_structured_and_reliable(notes, breaking, is_major_bump)

    if trustworthy:
        reasoning = (
            f"Found {len(breaking)} documented breaking change(s) in structured release notes."
            if breaking else
            "Release notes were structured and did not indicate any breaking changes."
        )
    else:
        reasoning = None  # will be filled in by diff_fallback_node instead

    return {
        **state,
        "repo_owner": repo_info["owner"],
        "repo_name": repo_info["repo"],
        "release_notes": notes,
        "breaking_change_candidates": breaking,
        "changelog_source": "structured" if trustworthy else "needs_fallback",
        "reasoning": reasoning,
    }


def route_after_changelog(state: DependencyState) -> str:
    if state["changelog_source"] == "structured":
        return "trustworthy"
    return "needs_fallback"


def diff_fallback_node(state: DependencyState) -> DependencyState:
    """
    Real diff-fallback logic: try to get commit/file-change context from
    GitHub, then ask the LLM to summarize likely breaking changes from it
    (or from general knowledge, honestly flagged as low confidence, if
    no diff data could be retrieved).
    """
    package_name = state["package_name"]
    owner = state.get("repo_owner")
    repo = state.get("repo_name")

    diff_context = None
    if owner and repo:
        diff_context = fetch_commit_diff_summary(
            owner, repo, state["current_version"], state["target_version"], package_name
        )

    result = summarize_likely_breaking_changes(
        package_name, state["current_version"], state["target_version"], diff_context
    )

    return {
        **state,
        "breaking_change_candidates": result["likely_breaking_changes"],
        "changelog_source": "diff_fallback",
        "reasoning": result["reasoning"],
    }


def usage_analysis_node(state: DependencyState) -> DependencyState:
    """
    Scans the target codebase (local path or GitHub URL) for imports
    and call sites of the package being investigated.
    """
    package_name = state["package_name"]
    codebase_path = state["codebase_path"]

    local_path, is_temp = resolve_codebase_path(codebase_path)

    try:
        files = find_js_files(local_path)
        all_usage = []

        for filepath in files:
            tree, source = parse_file(filepath)
            imports = extract_imports(tree, source, package_name)

            if not imports:
                continue

            calls = extract_call_sites(tree, source, imports)
            for call in calls:
                all_usage.append({
                    # relative to the repo root — a temp clone's absolute path is meaningless once cleaned up
                    "file": os.path.relpath(filepath, local_path),
                    **call,
                })
    finally:
        if is_temp:
            cleanup_temp_repo(local_path)

    return {
        **state,
        "usage_locations": all_usage,
        "usage_checked": True,
    }



MAX_RETRIES = 1  # cap the loop — one targeted re-check is enough to demonstrate the pattern without runaway cost


def risk_matching_node(state: DependencyState) -> DependencyState:
    result = determine_risk(
        state["package_name"],
        state["breaking_change_candidates"],
        state["usage_locations"],
        state.get("extra_context"),
    )

    return {
        **state,
        "risk_label": result["risk_label"],
        "reasoning": result["reasoning"],  # overwrites the changelog-stage reasoning with the final verdict
    }


def route_after_risk_matching(state: DependencyState) -> str:
    """
    Conditional edge: only retry if the verdict is ambiguous, we
    haven't already retried, AND a targeted re-check actually exists
    for this package — otherwise a retry would just burn a call for
    no new information.
    """
    is_ambiguous = state["risk_label"] == "needs-review"
    has_retries_left = state.get("retry_count", 0) < MAX_RETRIES
    recheck_exists = has_targeted_recheck_available(state["package_name"])

    if is_ambiguous and has_retries_left and recheck_exists:
        return "retry"
    return "done"


def targeted_recheck_node(state: DependencyState) -> DependencyState:
    """
    Runs once, only when risk-matching was ambiguous. Looks for a
    package-specific config file that static analysis couldn't see,
    and feeds it back into the next risk-matching pass as extra context.
    """
    # codebase_path may be a GitHub URL, so resolve it the same way usage_analysis_node does
    local_path, is_temp = resolve_codebase_path(state["codebase_path"])
    try:
        extra = find_related_config_files(local_path, state["package_name"])
    finally:
        if is_temp:
            cleanup_temp_repo(local_path)

    return {
        **state,
        "extra_context": extra,
        "retry_count": state.get("retry_count", 0) + 1,
    }
