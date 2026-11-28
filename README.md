# Dependency Upgrade Risk Assessor

A multi-agent system that evaluates whether upgrading an outdated dependency could break your codebase. Instead of simply reporting available updates, it analyzes release changes, identifies affected APIs, and matches them against actual code usage to produce evidence-backed risk assessments.

## Architecture

<img width="1754" height="897" alt="image" src="https://github.com/user-attachments/assets/3971e532-1aef-486a-b817-e73c8f3da983" />


## How It Works

Built using **LangGraph**, the system follows a conditional workflow:

1. **Scanner Agent** – Detects outdated npm dependencies and classifies version bumps.
2. **Changelog Agent** – Extracts breaking changes from release notes and identifies unreliable changelogs.
3. **Diff Fallback** – Analyzes GitHub commits and file changes when changelogs are insufficient.
4. **Usage Analysis** – Uses Tree-sitter AST parsing to identify actual package usage in the codebase.
5. **Risk Matching** – Correlates breaking changes with detected usage to determine upgrade risk.
6. **Targeted Recheck** – Performs one additional investigation when a verdict is ambiguous.
7. **Report** – Generates a ranked report with risk levels, evidence, and reasoning.

## Tech Stack

- **Python** – Core implementation
- **LangGraph** – Multi-agent orchestration
- **Tree-sitter** – AST-based code analysis
- **GitHub REST API** – Release and commit data
- **npm Registry API** – Dependency version information

## Getting Started

```bash
git clone <repository-url>
cd dep-upgrade-risk-assessor

python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

Create a `.env` file:

```env
GROQ_API_KEY=your_groq_api_key
GITHUB_TOKEN=your_github_token
```

## Usage

Scan a GitHub repository:

```bash
python cli.py scan https://github.com/owner/repo
```

Or scan a local project:

```bash
python cli.py scan ./path/to/project
```

## Key Features

- Detects and prioritizes potentially risky dependency upgrades.
- Checks breaking changes across intermediate major releases.
- Falls back to commit-level analysis when changelogs are unreliable.
- Matches breaking changes against actual AST-detected code usage.
- Uses rule-based checks before invoking LLMs to reduce unnecessary API calls.
- Supports bounded feedback loops for ambiguous verdicts.
- Produces ranked, evidence-backed risk reports.

## Current Limitations

- Static analysis does not cover every dynamic or computed import pattern.
- Some monorepo tag conventions may not be detected.
- Missing release data can occasionally be difficult to distinguish from confirmed-safe upgrades.
- Ambiguous LLM-based verdicts may vary between runs.

## License

MIT
