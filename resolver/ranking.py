"""Instance-based learning. Each accepted patch labels an issue with file paths."""
import json
import re
from collections import Counter


def tokens(text):
    words = re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower()
    return set(re.findall(r"[a-z0-9]{2,}", words)) - {
        "the", "is", "in", "and", "to", "for", "of", "on", "with", "when", "from",
    }


def rank(paths, words, examples):
    # Jaccard similarity keeps long issue reports from dominating shorter ones.
    neighbors = []
    for sample in examples:
        other = set(sample["tokens"])
        similarity = len(words & other) / max(1, len(words | other))
        if similarity >= 0.15:
            neighbors.append((similarity, sample["paths"]))
    votes = Counter()
    for similarity, labels in sorted(neighbors, reverse=True)[:3]:
        for path in labels:
            votes[path] += similarity

    def score(path):
        return len(tokens(path) & words) + 3 * votes[path]

    return sorted(paths, key=lambda path: (-score(path), path))


def examples(root, repo, number):
    # Keep only the latest reviewed decision for each other issue.
    reviewed = {}
    for file in sorted(root.glob("*/case.json")):
        case = json.loads(file.read_text())
        if case["repo"] == repo and case["number"] != number and "review" in case:
            previous = reviewed.get(case["number"])
            if not previous or case["reviewed_at"] > previous["reviewed_at"]:
                reviewed[case["number"]] = case
    return [case for case in reviewed.values() if case["review"] == "accept"]


def evaluate(root):
    """Compare the two rankings saved before the user reviewed each patch."""
    rows = {}
    for file in sorted(root.glob("*/case.json")):
        case = json.loads(file.read_text())
        if "review" not in case or "baseline" not in case or case["commit"] == "offline":
            continue
        key = (case["repo"], case["number"])
        if key not in rows or rows[key]["reviewed_at"] < case["reviewed_at"]:
            rows[key] = case
    accepted = [row for row in rows.values() if row["review"] == "accept"]
    print(f"Reviewed issues: {len(rows)} | Accepted: {len(accepted)}")
    if not accepted:
        print("Accept a real patch to measure file ranking.")
        return
    for name in ("baseline", "personalized"):
        for k in (1, 5):
            hits = sum(bool(set(row[name][:k]) & set(row["paths"])) for row in accepted)
            print(f"{name} Hit@{k}: {hits}/{len(accepted)} ({hits / len(accepted):.1%})")
