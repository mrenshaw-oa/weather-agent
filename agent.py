#!/usr/bin/env python3
"""
agent.py - Minimal CLI weather agent.

Run a single question:
    python agent.py "What is the weather in London right now?"

Switch models on the fly:
    python agent.py --model gemini-4-hydrogen "What is the weather in Tokyo?"

Or start an interactive chat session:
    python agent.py
"""

import argparse
from pathlib import Path
import sys

from dotenv import load_dotenv
import yaml

from llm import create_llm_client
from tools import TOOL_SCHEMAS, execute_tool

BASE_DIR = Path(__file__).resolve().parent


def load_config() -> dict:
    """Load settings from config.yaml."""
    return yaml.safe_load((BASE_DIR / "config.yaml").read_text(encoding="utf-8"))


def load_prompt() -> str:
    """Load the agent's system prompt from prompt.md."""
    return (BASE_DIR / "prompt.md").read_text(encoding="utf-8").strip()


def run_agent_turn(llm, user_input: str, max_steps: int, show_tool_calls: bool) -> str:
    """
    The core AI agent loop:
      1. Send the user's message to the LLM.
      2. If the LLM asks to call one or more tools, execute them locally
         and send the results back to the LLM.
      3. Repeat until the LLM responds with a final text answer (or hits max_steps).
    """
    llm.add_user_message(user_input)

    for step in range(1, max_steps + 1):
        response = llm.generate()

        # No tool calls means the model is done and has produced a final answer.
        if not response.tool_calls:
            return response.text

        # Otherwise, execute every tool the model requested and feed results back.
        results = []
        for call in response.tool_calls:
            if show_tool_calls:
                print(f"  [step {step}] calling {call.name}({call.args})")

            result = execute_tool(call.name, call.args)

            if show_tool_calls:
                print(f"           -> {result}")

            results.append((call, result))

        llm.add_tool_results(results)

    return f"Stopped after {max_steps} steps without reaching a final answer."


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="A minimal weather AI agent.")
    parser.add_argument(
        "question",
        nargs="?",
        help="Optional single question. Omit to start an interactive chat.",
    )
    parser.add_argument(
        "--model",
        help="Override the model in config.yaml (e.g. claude-sonnet-5-5 or gemini-4-hydrogen).",
    )
    return parser.parse_args()


def main() -> None:
    load_dotenv(BASE_DIR / ".env")
    args = parse_args()
    config = load_config()

    model = args.model or config["model"]
    max_steps = config.get("max_steps", 10)
    show_tool_calls = config.get("show_tool_calls", True)

    try:
        llm = create_llm_client(
            model=model,
            system_prompt=load_prompt(),
            tool_schemas=TOOL_SCHEMAS,
            max_tokens=config.get("max_tokens", 1024),
        )
    except (RuntimeError, ValueError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)

    # Mode 1: Single question passed on the command line
    if args.question:
        answer = run_agent_turn(llm, args.question, max_steps, show_tool_calls)
        print(f"\nAgent: {answer}")
        return

    # Mode 2: Interactive CLI loop
    print(f"Weather Agent ready ({model}). Type 'exit' or Ctrl+C to quit.\n")
    while True:
        try:
            user_input = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nBye!")
            break

        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit"):
            break

        answer = run_agent_turn(llm, user_input, max_steps, show_tool_calls)
        print(f"\nAgent: {answer}\n")


if __name__ == "__main__":
    main()
