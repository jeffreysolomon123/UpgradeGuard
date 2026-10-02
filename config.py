import os
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_MODEL = "openai/gpt-oss-120b"
# gpt-oss is a reasoning model, and hidden reasoning tokens count against max_tokens —
# at the default effort it can burn all 500 and return empty JSON. "low" keeps it to ~30.
# (llama-3.1-8b-instant, the original non-reasoning choice, is no longer available on Groq.)
GROQ_REASONING_EFFORT = "low"
GROQ_MAX_TOKENS = 500
GROQ_TEMPERATURE = 0  # minimize run-to-run verdict flakiness on ambiguous cases

DEBUG = os.environ.get("DEBUG") == "1"  # set DEBUG=1 to dump failed LLM prompts

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
GITHUB_HEADERS = {"Authorization": f"Bearer {GITHUB_TOKEN}"} if GITHUB_TOKEN else {}