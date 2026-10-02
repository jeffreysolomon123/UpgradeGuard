from typing import TypedDict, Optional


class DependencyState(TypedDict):
    package_name: str
    current_version: str
    target_version: str
    bump_severity: str          # major / minor / patch / unparseable / unknown

    repo_owner: Optional[str]
    repo_name: Optional[str]

    usage_locations: Optional[list[dict]]   # [{file, line, function_called, param_keys_used}]
    usage_checked: Optional[bool]           # whether usage analysis actually ran

    release_notes: Optional[str]
    breaking_change_candidates: Optional[list[str]]
    changelog_source: Optional[str]    # "structured" | "diff_fallback" | "none"

    risk_label: Optional[str]          # safe / needs-review / high-risk
    reasoning: Optional[str]

    codebase_path: str

    retry_count: int
    extra_context: Optional[str]   # additional evidence gathered on a retry, e.g. config file contents
