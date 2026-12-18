#!/usr/bin/env python3
"""List Gemini API models that support generateContent. Run with GEMINI_API_KEY set or in .env."""
import os
import sys

# Load .env from project root (works when run from /app in Docker or repo root)
for _dir in (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.getcwd()):
    _env = os.path.join(_dir, ".env")
    if os.path.isfile(_env):
        try:
            from dotenv import load_dotenv
            load_dotenv(_env)
        except ImportError:
            pass
        break

def main():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("Set GEMINI_API_KEY and run again.", file=sys.stderr)
        sys.exit(1)
    try:
        from google import genai
    except ImportError:
        print("Install google-genai: pip install google-genai", file=sys.stderr)
        sys.exit(1)
    client = genai.Client(api_key=api_key)
    print("Models supporting generateContent (or image generation):")
    for m in client.models.list():
        methods = getattr(m, "supported_generation_methods", None) or []
        methods_str = str(methods).lower()
        if "generatecontent" in methods_str or "image" in m.name.lower():
            print(f"  {m.name}")
    print("\nAll model names (first 30):")
    for i, m in enumerate(client.models.list()):
        if i >= 30:
            print("  ...")
            break
        print(f"  {m.name}")

if __name__ == "__main__":
    main()
