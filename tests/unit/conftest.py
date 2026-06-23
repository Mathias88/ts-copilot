# Shared fixtures (mock_agent_for, fake_vector_store, valid_diagnosis, etc.) live in
# tests/conftest.py and are automatically available here via pytest's conftest hierarchy.
#
# All unit tests mock the LLM at the build_orchestrator level using mock_agent_for.
# This is equivalent to LangChain's FakeChatModel for our purposes: zero cost,
# fully deterministic, instant. FakeChatModel at the model() level would be more
# faithful but requires the fake model to support create_agent's bind_tools() +
# with_structured_output() pipeline — a future upgrade path if deeper integration
# testing is needed.
