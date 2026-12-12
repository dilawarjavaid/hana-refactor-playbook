"""
List the Gemini models your API key can use, so you can pick GEMINI_MODEL.

Run from the repo root:
    python -m playbook.list_models
"""

import os

from dotenv import load_dotenv
from google import genai

load_dotenv()


def main() -> None:
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    names = []
    for m in client.models.list():
        actions = getattr(m, "supported_actions", None) or []
        if "generateContent" in actions:
            names.append(m.name.removeprefix("models/"))
    for name in sorted(names):
        print(name)
    print("\nPick a current 'flash' model (fast, generous free tier) and add to .env:")
    print("GEMINI_MODEL=<model name from the list>")


if __name__ == "__main__":
    main()
