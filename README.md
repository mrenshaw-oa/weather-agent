# Weather Agent (Minimal Python AI Agent)

A barebones, easy-to-read CLI AI agent built with raw Python and the official **Anthropic (Claude)** and **Google GenAI (Gemini)** SDKs — no frameworks, no magic.

## Project Layout

| File | Role |
| --- | --- |
| `agent.py` | CLI entry point and the core agent tool-calling loop |
| `llm.py` | Side-by-side `ClaudeClient` and `GeminiClient` wrappers |
| `tools.py` | 3 tools (`validate_city`, `get_weather`, `convert_temperature`) + JSON Schemas |
| `config.yaml` | Model name, max tokens, max loop steps, and debug logging |
| `prompt.md` | The system prompt controlling how the agent uses its tools |
| `requirements.txt` | Python dependencies |
| `.env.example` | Template for your API key(s) |

## Setup in WSL (Linux)

1. Copy the folder into your WSL home directory (recommended for fast Linux filesystem I/O):

   ```bash
   cp -r /mnt/c/Users/mike_/.gemini/antigravity/scratch/weather-agent ~/weather-agent
   cd ~/weather-agent
   ```

2. Create a virtual environment and install dependencies:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Add your API key:

   ```bash
   cp .env.example .env
   nano .env
   ```

## Usage

**One-shot question (uses the model in `config.yaml`, Claude by default):**

```bash
python3 agent.py "What is the weather in London right now?"
```

**Switch to Gemini** — either change `model:` in `config.yaml` to `gemini-4-hydrogen` (or `gemini-3.5-flash`) or override it on the command line:

```bash
python3 agent.py --model gemini-4-hydrogen "What is the weather in London right now?"
```

**Interactive chat mode:**

```bash
python3 agent.py
```

## Example Output

```text
  [step 1] calling validate_city({'city': 'London'})
           -> {'valid': True, 'city': 'London', 'region': 'England', 'country': 'United Kingdom', 'latitude': 51.50853, 'longitude': -0.12574}
  [step 2] calling get_weather({'city': 'London'})
           -> {'city': 'London', 'country': 'United Kingdom', 'temperature': 12, 'unit': 'C', 'description': 'Partly cloudy'}
  [step 3] calling convert_temperature({'temperature': 12, 'from_unit': 'C', 'to_unit': 'F'})
           -> {'temperature': 54, 'unit': 'F'}

Agent: It's currently 12°C (54°F) and partly cloudy in London, United Kingdom.
```
