"""Local LM Studio connection for the Decision Analysis Agent."""

from langchain_openai import ChatOpenAI


def decision_model() -> ChatOpenAI:
    return ChatOpenAI(
        base_url="http://127.0.0.1:1234/v1",
        api_key="lm-studio",
        model="qwen3.5-4b",
        temperature=0,
        reasoning_effort="none",
        max_tokens=256,
        timeout=180,
        max_retries=0,
    )
