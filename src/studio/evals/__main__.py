"""`python -m studio.evals`: a table of what every case did, and exit code 1 when a check fails."""

import argparse
import os
import sys

from pydantic import TypeAdapter

from studio.evals.runner import Verdict, evaluate, load_cases


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m studio.evals", description=__doc__)
    parser.add_argument("--live", metavar="PROFILE", default="mock", help="ask this scripting profile's real model")
    parser.add_argument("--json", action="store_true", help="the verdicts as JSON")
    arguments = parser.parse_args()
    verdicts = evaluate(load_cases(), arguments.live, os.environ)
    if arguments.json:
        text = TypeAdapter(tuple[Verdict, ...]).dump_json(verdicts, indent=2).decode()
    else:
        text = "\n".join(_row(verdict) for verdict in verdicts)
    sys.stdout.write(f"{text}\n")
    return 0 if all(verdict.passed for verdict in verdicts) else 1


def _row(verdict: Verdict) -> str:
    words = verdict.check.replace("_", " ")
    return f"{'ok  ' if verdict.passed else 'FAIL'} {verdict.case:28} {words}" + (
        "" if verdict.passed else f": {verdict.problem}"
    )


if __name__ == "__main__":
    sys.exit(main())
