.PHONY: test evals

# Fast unit tests — zero cost, fully deterministic, no real LLM calls.
# Run on every push.
test:
	pytest tests/unit/ -v

# Quality evals — use GPT-4o-mini, run only before important PRs or releases.
# Responses are cached in .langchain_eval_cache.db to avoid re-spending credits.
evals:
	pytest tests/evals/ -m evals -v
