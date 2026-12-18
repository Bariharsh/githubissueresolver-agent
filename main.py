"""Command-line entry point for the GitHub issue resolver."""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from uuid import uuid4

import requests
from dotenv import load_dotenv

from resolver.agent import Gemini, Investigation
from resolver.demo import Demo, scripted
from resolver.github import GitHub
from resolver.ranking import evaluate, examples, rank

ROOT = Path(".resolver/runs")


def review(root, run_id, verdict):
    if not re.fullmatch("[0-9a-f]{12}", run_id):
        raise ValueError("Invalid run ID")
    file = root / run_id / "case.json"
    case = json.loads(file.read_text())
    if not case["paths"]:
        raise ValueError("This run produced no patch")
    case.update(review=verdict, reviewed_at=time.time_ns())
    file.write_text(json.dumps(case, indent=2))


def prepare(root, repo):
    issue = repo.snapshot()
    memory = examples(root, repo.name, repo.number)
    return Investigation(repo, issue, memory)


def investigate(root, repo, decide):
    agent = prepare(root, repo)
    result, patch = agent.run(decide)
    save_run(root, agent, result, patch)
    return 0 if patch else 2


def save_run(root, agent, result, patch, interactive=False):
    repo = agent.repo
    run = root / uuid4().hex[:12]
    run.mkdir(parents=True, mode=0o700)
    case = {
        "repo": repo.name, "number": repo.number, "commit": repo.sha,
        "tokens": sorted(agent.words), "examples": agent.example_count,
        "paths": [edit.path for edit in result.edits] if patch else [],
        "trace": agent.trace,
        "baseline": rank(repo.files, agent.words, [])[:5],
        "personalized": agent.paths[:5],
    }
    (run / "case.json").write_text(json.dumps(case, indent=2))
    report = (f"# {repo.name} #{repo.number} at {repo.sha}\n\n"
              f"## {'Proposed fix' if patch else 'Unresolved'}\n\n{result.diagnosis}\n\n"
              f"## Suggested tests (not executed)\n\n{result.tests}\n")
    (run / "report.md").write_text(report)
    if not interactive:
        for record in agent.trace:
            print(json.dumps(record))
    print("".join(c for c in report if c.isprintable() or c == "\n"))
    print(f"Saved run {run}")
    if patch:
        (run / "fix.patch").write_text(patch)
        print(f"Review {run}/fix.patch")
        if interactive:
            print("Type accept or reject to record feedback.")
        else:
            print(f"Example: python main.py review {run.name} accept")
    return run.name


def connect(url):
    load_dotenv()
    repo = GitHub(url, os.getenv("GITHUB_TOKEN"))
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise ValueError("Set GEMINI_API_KEY in .env or run the offline demo")
    model = Gemini(key, os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))
    return repo, model


def show_progress(step):
    print(f"[Agent] {step.action} {ascii(step.path or step.query) if step.path or step.query else ''}",
          flush=True)


def chat(root):
    print("GitHub Issue Resolver Agent")
    print("Paste an issue URL, then ask questions or request another fix.")
    print("Commands: demo, accept, reject, evaluate, reset, exit")
    agent = latest = None
    while True:
        try:
            message = input("\nYou: ").strip()
            command = message.lower()
            if not message:
                continue
            if command in ("exit", "quit"):
                return 0
            if command == "reset":
                agent = latest = None
                print("Conversation cleared.")
                continue
            if command == "evaluate":
                evaluate(root)
                continue
            if command == "demo":
                print("Offline scripted demo (separate from your conversation)")
                investigate(root, Demo(), scripted)
                continue
            if command in ("accept", "reject"):
                if latest:
                    review(root, latest, command)
                    print(f"Saved {command} for {latest}.")
                else:
                    print("No active patch to review.")
                continue
            if command.startswith(("https://", "http://")):
                agent = latest = None
                repo, model = connect(message)
                print("[Agent] Fetching issue and repository tree...", flush=True)
                agent = prepare(root, repo)
            elif agent is None:
                print("Paste a GitHub issue URL first.")
                continue
            else:
                agent.context["follow_up"] = message

            result, patch = agent.run(model, progress=show_progress)
            history = agent.context.setdefault("conversation", [])
            history.append({"request": agent.context.pop("follow_up", "Investigate issue"),
                            "response": result.model_dump()})
            del history[:-8]
            if result.action == "answer":
                print("".join(c for c in result.diagnosis if c.isprintable() or c == "\n"))
            else:
                run_id = save_run(root, agent, result, patch, interactive=True)
                latest = run_id if patch else None
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            return 0
        except (ValueError, RuntimeError, OSError, requests.RequestException) as error:
            print(f"Error: {error}")


def main():
    parser = argparse.ArgumentParser(description="Investigate a GitHub issue and propose a patch")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("demo", help="Run a scripted example offline")
    commands.add_parser("solve", help="Investigate with Gemini").add_argument("url")
    feedback = commands.add_parser("review", help="Label a previous patch locally")
    feedback.add_argument("run_id")
    feedback.add_argument("verdict", choices=["accept", "reject"])
    commands.add_parser("evaluate", help="Compare top-ranked files on reviewed issues")
    args = parser.parse_args()
    if args.command is None:
        return chat(ROOT)
    if args.command == "evaluate":
        evaluate(ROOT)
        return 0
    if args.command == "review":
        review(ROOT, args.run_id, args.verdict)
        print("Saved local feedback.")
        return 0
    if args.command == "demo":
        print("Offline demo with scripted decisions")
        return investigate(ROOT, Demo(), scripted)
    repo, model = connect(args.url)
    return investigate(ROOT, repo, model)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, OSError, requests.RequestException) as error:
        sys.exit(f"Error: {error}")
    except Exception as error:
        sys.exit(f"Unexpected {type(error).__name__}. Check provider settings and connectivity.")
