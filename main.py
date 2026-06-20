import argparse
import json
import sys
import uvicorn
from fastapi.encoders import jsonable_encoder

from config import settings
from service import app, analyze_offense, OffenseRequest, startup_event


def run_file(path: str):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        offense = OffenseRequest(**data)
    except FileNotFoundError:
        print(f"File not found: {path}", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"Invalid JSON: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Schema validation error: {e}", file=sys.stderr)
        sys.exit(1)

    startup_event()

    try:
        result = analyze_offense(offense)
        print(json.dumps(jsonable_encoder(result), indent=2, ensure_ascii=False))
    except Exception as e:
        print(f"Analysis failed: {e}", file=sys.stderr)
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="SIEM Offense Analyzer")
    parser.add_argument("--file", type=str, help="Path to offense JSON file (CLI mode)")
    args = parser.parse_args()

    if args.file:
        run_file(args.file)
    else:
        uvicorn.run("main:app", host=settings.HOST, port=settings.PORT, reload=True)


if __name__ == "__main__":
    main()
