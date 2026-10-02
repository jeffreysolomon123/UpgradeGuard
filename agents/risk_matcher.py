import json
from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL, GROQ_MAX_TOKENS, GROQ_TEMPERATURE, GROQ_REASONING_EFFORT

_groq_client = Groq(api_key=GROQ_API_KEY)


def determine_risk(
    package_name: str,
    breaking_changes: list[str] | None,
    usage_locations: list[dict] | None,
    extra_context: str | None = None,
) -> dict:
    """
    Decide the risk label for a dependency upgrade, given what the
    Changelog/Diff Fallback agent found and what Usage-Analysis found.

    Only calls the LLM for the genuinely ambiguous case — both breaking
    changes AND usage exist. The other cases are decided by rule, for
    free, since there's nothing fuzzy to reason about.
    """
    breaking_changes = breaking_changes or []
    usage_locations = usage_locations or []

    if not usage_locations:
        return {
            "risk_label": "safe",
            "reasoning": "No usage of this package was found in the codebase.",
        }

    if not breaking_changes:
        return {
            "risk_label": "safe",
            "reasoning": "No breaking changes were identified for this version jump.",
        }

    # Both exist — genuinely ambiguous, worth an LLM call
    usage_summary = "\n".join(
        f"- {loc['file']}:{loc['line']} calls `{loc['function_called']}`"
        + (f" with keys {loc['param_keys_used']}" if loc['param_keys_used'] else " with no object-literal arguments")
        for loc in usage_locations[:15]  # cap, same pattern as before
    )

    breaking_summary = "\n".join(f"- {b}" for b in breaking_changes)

    extra_context_block = f"\n\nAdditional context from a targeted re-check:\n{extra_context}" if extra_context else ""

    prompt = f"""You are deciding whether a dependency upgrade is risky for a specific codebase.

Package: {package_name}

Likely breaking changes in the new version:
{breaking_summary}

Where this package is actually used in the codebase:
{usage_summary}

Decide whether the breaking changes above are likely to actually affect these specific usage sites.
{extra_context_block}
Be honest if the call sites don't give enough information to tell for certain (e.g. a breaking change
depends on data/config not visible in the code itself) — say so rather than guessing confidently.

Respond ONLY with valid JSON in this exact shape, nothing else:
{{
  "risk_label": "safe" | "needs-review" | "high-risk",
  "reasoning": "one or two sentences explaining the verdict, referencing specific usage sites if relevant"
}}"""

    response = _groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        max_tokens=GROQ_MAX_TOKENS,
        temperature=GROQ_TEMPERATURE,
        reasoning_effort=GROQ_REASONING_EFFORT,
    )

    content = response.choices[0].message.content

    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return {
            "risk_label": "needs-review",
            "reasoning": "LLM response could not be parsed as JSON — defaulting to needs-review to be safe.",
        }