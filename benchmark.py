"""Replay SymPy file localization from SWE-bench Lite without executing repository code."""
import json
import os
import re
from pathlib import Path

import requests
from dotenv import load_dotenv

from resolver.github import GitHub, allowed
from resolver.ranking import rank, tokens

CACHE = Path(".resolver/bench")
DATA = "https://datasets-server.huggingface.co/rows?dataset=princeton-nlp%2FSWE-bench_Lite&config=default&split=test&offset=200&length=100"


def cases():
    CACHE.mkdir(exist_ok=True, parents=True)
    path = CACHE / "data.json"
    if not path.exists():
        response = requests.get(DATA, timeout=60)
        response.raise_for_status()
        rows = [r["row"] for r in response.json()["rows"] if r["row"]["repo"] == "sympy/sympy"]
        path.write_text(json.dumps(rows))
    rows = sorted(json.loads(path.read_text()), key=lambda row: row["created_at"])
    if len(rows) < 25:
        raise ValueError("Dataset slice has changed")
    return rows[:25]


def snapshot(row):
    repo = GitHub("https://github.com/sympy/sympy/issues/1", os.getenv("GITHUB_TOKEN"))
    repo.sha = row["base_commit"]
    path = CACHE / (repo.sha + ".json")
    if not path.exists():
        tree = repo.get("/git/trees/" + repo.sha, recursive=1)
        if tree.get("truncated"):
            raise ValueError("Incomplete tree")
        files = {item["path"]: item["sha"] for item in tree["tree"]
                 if item["mode"] in ("100644", "100755") and item.get("size", 0) <= 500000
                 and allowed(item["path"])}
        path.write_text(json.dumps(files))
    repo.files = json.loads(path.read_text())
    repo.truncated = False
    return repo


def score(row, paths, memory):
    words = tokens(row["problem_statement"][:8000])
    rankings = [rank(paths, words, history) for history in ([], memory)]
    labels = re.findall(r"^--- a/(.+)$", row["patch"], re.M)
    if not labels:
        raise ValueError("Missing reference paths")
    positions = [next((i for i, p in enumerate(order, 1) if p in labels), None)
                 for order in rankings]
    memory.append({"tokens": sorted(words), "paths": labels})
    return {"id": row["instance_id"], "commit": row["base_commit"], "files": len(paths),
            "reference": labels, "baseline": positions[0], "feedback": positions[1]}


def main():
    load_dotenv()
    memory, results = [], []
    for row in cases():
        result = score(row, snapshot(row).files, memory)
        results.append(result)
        print(result["id"], result["baseline"], result["feedback"], flush=True)
    Path("benchmark-results.json").write_text(json.dumps(results, indent=2) + "\n")
    for key in ("baseline", "feedback"):
        for k in (1, 5, 40):
            hits = sum(r[key] is not None and r[key] <= k for r in results)
            print(f"{key} Hit@{k}: {hits}/{len(results)}")


if __name__ == "__main__":
    main()
