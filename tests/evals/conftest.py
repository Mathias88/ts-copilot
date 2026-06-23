"""
Eval suite conftest — sets GPT-4o-mini and enables SQLiteCache.

Load order (pytest imports conftests before test modules):
  1. Root conftest.py: loads .env + .env.test (Mistral via MODEL_NAME)
  2. This file: loads .env.eval with override=True → GPT-4o-mini
  3. Test modules imported → config.settings reads MODEL_NAME=gpt-4o-mini

SQLiteCache: eval responses are cached in .langchain_eval_cache.db. Re-running
the same eval inputs does not consume API credits. Delete the file to invalidate.

IMPORTANT: Run evals in a separate pytest invocation from the unit suite:
    pytest tests/evals/

Running pytest tests/ (all suites together) causes unit tests to also pick up
GPT-4o-mini settings, which is incorrect. Always run suites separately.
"""

from pathlib import Path

from dotenv import load_dotenv
from langchain_core.globals import set_llm_cache
from langchain_community.cache import SQLiteCache

_ROOT = Path(__file__).parent.parent.parent
load_dotenv(_ROOT / ".env.eval", override=True)

# tests/conftest.py (loaded before this file) imports schemas.incident, which imports
# config.settings — that triggers Settings() to read os.environ BEFORE the override
# above runs, caching stale (.env.test) values. Rebuild the singleton now so any
# module imported after this point (agents.llm, etc.) gets the GPT-4o-mini values.
import config.settings

config.settings.settings = config.settings.Settings()

_CACHE_PATH = _ROOT / ".langchain_eval_cache.db"
set_llm_cache(SQLiteCache(database_path=str(_CACHE_PATH)))
