"""
llm.py - Thin adapter supporting both Claude (Anthropic) and Gemini (Google).

Each client wraps one provider's official Python SDK and maintains that
provider's native conversation history. Exposing the same 3 methods
(`add_user_message`, `generate`, `add_tool_results`) lets agent.py stay
completely provider-agnostic while letting you compare both SDKs side by side.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os


@dataclass
class ToolCall:
    """A normalized tool-call request returned by either Claude or Gemini."""

    id: str
    name: str
    args: dict


@dataclass
class LLMResponse:
    """A normalized model turn: either text for the user, tool calls, or both."""

    text: str
    tool_calls: list[ToolCall]


# ---------------------------------------------------------------------------
# Provider 1: Anthropic Claude
# ---------------------------------------------------------------------------
class ClaudeClient:
    def __init__(
        self,
        model: str,
        system_prompt: str,
        tool_schemas: list[dict],
        max_tokens: int,
    ):
        from anthropic import Anthropic  # Lazy import so Gemini-only setups still work

        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set. Add it to your .env file.")

        self.client = Anthropic(api_key=api_key)
        self.model = model
        self.system_prompt = system_prompt
        self.max_tokens = max_tokens
        self.history: list[dict] = []

        # Anthropic expects "input_schema" where JSON Schema normally uses "parameters".
        self.tools = [
            {
                "name": schema["name"],
                "description": schema["description"],
                "input_schema": schema["parameters"],
            }
            for schema in tool_schemas
        ]

    def add_user_message(self, text: str) -> None:
        self.history.append({"role": "user", "content": text})

    def generate(self) -> LLMResponse:
        response = self.client.messages.create(
            model=self.model,
            system=self.system_prompt,
            messages=self.history,
            tools=self.tools,
            max_tokens=self.max_tokens,
        )

        # Save the assistant's raw content blocks verbatim so tool_use IDs stay intact.
        self.history.append({"role": "assistant", "content": response.content})

        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []

        for block in response.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                tool_calls.append(ToolCall(id=block.id, name=block.name, args=block.input))

        return LLMResponse(text="\n".join(text_parts).strip(), tool_calls=tool_calls)

    def add_tool_results(self, results: list[tuple[ToolCall, dict]]) -> None:
        # Anthropic sends tool results back in a "user" message as tool_result blocks.
        self.history.append(
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": json.dumps(result),
                    }
                    for call, result in results
                ],
            }
        )


# ---------------------------------------------------------------------------
# Provider 2: Google Gemini
# ---------------------------------------------------------------------------
class GeminiClient:
    def __init__(
        self,
        model: str,
        system_prompt: str,
        tool_schemas: list[dict],
        max_tokens: int,
    ):
        from google import genai
        from google.genai import types

        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set. Add it to your .env file.")

        self.types = types
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.history: list = []

        declarations = [
            types.FunctionDeclaration(
                name=schema["name"],
                description=schema["description"],
                parameters_json_schema=schema["parameters"],
            )
            for schema in tool_schemas
        ]
        self.config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=[types.Tool(function_declarations=declarations)],
            max_output_tokens=max_tokens,
        )

    def add_user_message(self, text: str) -> None:
        self.history.append(
            self.types.Content(
                role="user",
                parts=[self.types.Part.from_text(text=text)],
            )
        )

    def generate(self) -> LLMResponse:
        response = self.client.models.generate_content(
            model=self.model,
            contents=self.history,
            config=self.config,
        )

        # Save Gemini's candidate content verbatim! Newer Gemini models attach a
        # thought_signature to function calls that must be preserved in history.
        if not response.candidates or not response.candidates[0].content:
            return LLMResponse(text="", tool_calls=[])

        model_content = response.candidates[0].content
        self.history.append(model_content)

        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []

        for part in model_content.parts or []:
            if part.function_call:
                fc = part.function_call
                tool_calls.append(
                    ToolCall(
                        id=fc.id or fc.name,
                        name=fc.name,
                        args=dict(fc.args or {}),
                    )
                )
            elif part.text and not getattr(part, "thought", False):
                text_parts.append(part.text)

        return LLMResponse(text="\n".join(text_parts).strip(), tool_calls=tool_calls)

    def add_tool_results(self, results: list[tuple[ToolCall, dict]]) -> None:
        # Gemini sends tool results back in a "tool" Content with FunctionResponse parts.
        parts = [
            self.types.Part.from_function_response(name=call.name, response=result)
            for call, result in results
        ]
        self.history.append(self.types.Content(role="tool", parts=parts))


# ---------------------------------------------------------------------------
# Factory: Pick Claude or Gemini automatically from the model name
# ---------------------------------------------------------------------------
def create_llm_client(
    model: str,
    system_prompt: str,
    tool_schemas: list[dict],
    max_tokens: int = 1024,
) -> ClaudeClient | GeminiClient:
    """Return the right provider client based on the model name prefix."""
    lower = model.lower()
    if lower.startswith("claude"):
        return ClaudeClient(model, system_prompt, tool_schemas, max_tokens)
    if lower.startswith("gemini"):
        return GeminiClient(model, system_prompt, tool_schemas, max_tokens)
    raise ValueError(
        f"Unsupported model '{model}'. Model name should start with 'claude' or 'gemini'."
    )
