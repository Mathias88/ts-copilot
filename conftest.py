from pathlib import Path
from dotenv import load_dotenv

_ROOT = Path(__file__).parent

# Production vars first (OPENAI_API_KEY, etc.) — no override
load_dotenv(_ROOT / ".env")
# Test-specific overrides second (MODEL_NAME, etc.) — takes precedence
load_dotenv(_ROOT / ".env.test", override=True)
