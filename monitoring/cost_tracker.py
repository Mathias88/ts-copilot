import logging

from langchain_core.callbacks import BaseCallbackHandler

logger = logging.getLogger(__name__)


class CostTracker(BaseCallbackHandler):
    def __init__(self):
        self.total_input_tokens = 0
        self.total_output_tokens = 0

    def on_llm_end(self, response, **kwargs):
        usage = response.llm_output or {}
        token_usage = usage.get("token_usage", {})
        self.total_input_tokens += token_usage.get("prompt_tokens", 0)
        self.total_output_tokens += token_usage.get("completion_tokens", 0)

    def on_chat_model_end(self, response, **kwargs):
        generation_info = response.generations[0][0].message.response_metadata or {}
        usage = generation_info.get("token_usage", {})
        self.total_input_tokens += usage.get("prompt_tokens", 0) or usage.get("input_tokens", 0)
        self.total_output_tokens += usage.get("completion_tokens", 0) or usage.get("output_tokens", 0)

    @property
    def estimated_cost(self) -> float:
        return (self.total_input_tokens + self.total_output_tokens) * (0.150 / 1000)

    def log_summary(self, platform: str, elapsed: float):
        logger.info(
            "Incident analyzed | platform=%s | elapsed=%.2fs | "
            "input_tokens=%d | output_tokens=%d | estimated_cost=$%.5f",
            platform,
            elapsed,
            self.total_input_tokens,
            self.total_output_tokens,
            self.estimated_cost,
        )
