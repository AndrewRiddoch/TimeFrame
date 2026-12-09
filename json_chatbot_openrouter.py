"""
Chatbot that answers questions about JSON files using a free OpenRouter model + tool calling.

Setup:
    pip install openai
    Set the environment variable OPENROUTER_API_KEY to your OpenRouter API key in the shell
    that the Python script is run in, e.g.:
        Windows: set OPENROUTER_API_KEY=your-key
        VS Code Terminal: $env:OPENROUTER_API_KEY="your-key"
    To check your key, run: python -c "import os; print(bool(os.getenv('OPENROUTER_API_KEY')))"
    Returns True if the key is set, False if not, in both Powershell and VS Code Terminal. 
    
Run:
    python json_chatbot_openrouter.py path/to/folder_with_json_files

Optional: pick a different model without editing the file:
       export OPENROUTER_MODEL="openrouter/free"
"""
import json
import os
import sys
import time
from pathlib import Path

from openai import OpenAI, RateLimitError, APIError

DATA_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else "data").resolve()
# Free models at openrouter, use "openrouter/free"
# (a router that picks a free model that supports tool calling) or browse
# https://openrouter.ai/models?pricing=free

#MODEL = os.environ.get("OPENROUTER_MODEL", "deepseek/deepseek-v4-flash:free")
MODEL = "openrouter/free"
MAX_CHARS = 20_000   # cap tool output so big files don't flood the context
MAX_STEPS = 8        # max tool-call rounds per question (guards against loops)

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.environ["OPENROUTER_API_KEY"],
)

SYSTEM = (
    "You answer questions about the user's JSON files. Use the tools to look "
    "at the data; never guess. Start with list_files, then get_data or search. "
    "If the data doesn't contain the answer, say so."
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List the available JSON files.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_data",
            "description": (
                "Read a JSON file, or part of it. 'path' is a dot-separated route "
                "into the data, e.g. 'customers.0.address'. Leave empty for the whole file."
            ),
            "parameters": {
                "type": "object",
                "properties": {"file": {"type": "string"}, "path": {"type": "string"}},
                "required": ["file"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search",
            "description": "Case-insensitive search for a keyword in all keys and values of all files.",
            "parameters": {
                "type": "object",
                "properties": {"keyword": {"type": "string"}},
                "required": ["keyword"],
            },
        },
    },
]


def load(name: str):
    path = (DATA_DIR / name).resolve()
    if DATA_DIR not in path.parents or path.suffix != ".json":
        raise ValueError("Invalid file name")
    return json.loads(path.read_text(encoding="utf-8"))


def clip(text: str) -> str:
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + "\n...[truncated]"


def list_files():
    return json.dumps(sorted(p.name for p in DATA_DIR.glob("*.json")))


def get_data(file, path=""):
    node = load(file)
    for key in filter(None, path.split(".")):
        node = node[int(key)] if isinstance(node, list) else node[key]
    return clip(json.dumps(node, indent=1))


def search(keyword):
    kw, hits = keyword.lower(), []

    def walk(node, trail, fname):
        if isinstance(node, dict):
            for k, v in node.items():
                if kw in str(k).lower():
                    hits.append(f"{fname}: {'.'.join(trail + [str(k)])}")
                walk(v, trail + [str(k)], fname)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, trail + [str(i)], fname)
        elif kw in str(node).lower():
            hits.append(f"{fname}: {'.'.join(trail)} = {node!r}")

    for p in DATA_DIR.glob("*.json"):
        walk(load(p.name), [], p.name)
    return clip("\n".join(hits[:200]) or "No matches.")


HANDLERS = {"list_files": list_files, "get_data": get_data, "search": search}


def run_tool(name, args):
    try:
        return HANDLERS[name](**args)
    except Exception as e:  # send errors back to the model so it can retry
        return f"Error: {e}"


def chat(messages):
    """Call the API, retrying a few times if the free tier is rate-limited."""
    for attempt in range(4):
        try:
            return client.chat.completions.create(
                model=MODEL, messages=messages, tools=TOOLS, max_tokens=2000
            )
        except RateLimitError:
            wait = 5 * (attempt + 1)
            print(f"(rate limited, retrying in {wait}s...)")
            time.sleep(wait)
    raise RuntimeError("Still rate limited. Wait a minute or try another model.")


def main():
    print(f"Model: {MODEL}\nFolder: {DATA_DIR}\nType 'quit' to exit.\n")
    messages = [{"role": "system", "content": SYSTEM}]

    while True:
        question = input("You: ").strip()
        if question.lower() in {"quit", "exit"}:
            break
        messages.append({"role": "user", "content": question})

        try:
            for _ in range(MAX_STEPS):
                msg = chat(messages).choices[0].message
                messages.append(msg.model_dump(exclude_none=True))

                if not msg.tool_calls:
                    print("Bot:", msg.content or "(no answer)", "\n")
                    break

                for call in msg.tool_calls:
                    try:
                        args = json.loads(call.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.id,
                            "content": run_tool(call.function.name, args),
                        }
                    )
            else:
                print("Bot: I couldn't finish that within the step limit. Try rephrasing.\n")
        except (APIError, RuntimeError) as e:
            print(f"Error: {e}\n")
            messages.pop()  # drop the failed question so you can retry


if __name__ == "__main__":
    main()
