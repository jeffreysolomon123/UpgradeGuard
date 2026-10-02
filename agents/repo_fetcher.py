import subprocess
import tempfile
import shutil
import re


def is_github_url(path_or_url: str) -> bool:
    """Distinguish a GitHub URL from a local filesystem path."""
    return path_or_url.startswith("https://github.com/") or path_or_url.startswith("git@github.com:")


def parse_github_url(url: str) -> dict:
    """
    Extract owner/repo from a GitHub URL, handling common variations
    (with/without .git, with/without trailing slash).
    """
    match = re.search(r"github\.com[/:]([^/]+)/([^/.]+)", url)
    if not match:
        raise ValueError(f"Could not parse owner/repo from URL: {url}")

    return {"owner": match.group(1), "repo": match.group(2)}


def clone_repo_to_temp(github_url: str) -> str:
    """
    Shallow-clone a GitHub repo into a temporary directory and return
    the local path to it. Uses --depth 1 since we only need the
    current state of the code, not full git history — much faster
    and avoids downloading the whole repo's history for large projects.
    """
    temp_dir = tempfile.mkdtemp(prefix="dep_risk_scan_")

    result = subprocess.run(
        ["git", "clone", "--depth", "1", github_url, temp_dir],
        capture_output=True,
        text=True,
        timeout=120,
    )

    if result.returncode != 0:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise RuntimeError(f"Failed to clone {github_url}: {result.stderr}")

    return temp_dir


def cleanup_temp_repo(path: str):
    """Remove a cloned temp directory once we're done with it."""
    shutil.rmtree(path, ignore_errors=True)


def resolve_codebase_path(path_or_url: str) -> tuple[str, bool]:
    """
    Given either a local path or a GitHub URL, return a local path
    ready to scan, plus a flag indicating whether it's a temp clone
    that needs cleanup afterward.
    """
    if is_github_url(path_or_url):
        local_path = clone_repo_to_temp(path_or_url)
        return local_path, True

    return path_or_url, False