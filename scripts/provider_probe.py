"""One synthetic Gemini intent call. Reports no provider body, key or order data."""
import argparse
import os
from pathlib import Path
import sys

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-provider-call", required=True, action="store_true")
    parser.parse_args()
    if not os.getenv("GEMINI_API_KEY") or not os.getenv("AI_MODEL"):
        parser.error("Set GEMINI_API_KEY and AI_MODEL in the process environment")
    os.environ["DATABASE_URL"] = "sqlite://"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.support import select_intent
    try:
        intent = select_intent("gemini", "Where is my order?")
    except httpx.HTTPStatusError as error:
        print("Provider HTTP status", error.response.status_code)
        return 1
    except Exception as error:
        print("Tool selection failed", type(error).__name__)
        return 1
    print("Tool intent", intent)
    return 0 if intent == "where" else 1


if __name__ == "__main__":
    raise SystemExit(main())
