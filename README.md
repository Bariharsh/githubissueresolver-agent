# GitHub Issue Resolver

Give the agent a GitHub issue URL. It investigates the repository, proposes a unified diff and explains how to test it. When you accept a patch, its file paths become training examples for future investigations in that repository.

The project explores a question you can measure locally. **Does feedback from earlier fixes help the agent find the right files sooner?**

## Try it offline

Install [uv](https://docs.astral.sh/uv/) and Git. The project uses Python 3.14.

```bash
uv sync --locked
uv run python main.py demo
uv run python -m unittest discover -v
```

After dependency installation, the demo and tests need no network or credentials. The demo uses scripted model decisions. A checkout function returns only the tax. The first proposed edit refers to a nonexistent line, so the validator rejects it. The retry produces this change.

```diff
 def total(prices, tax):
-    return sum(prices) * tax
+    subtotal = sum(prices)
+    return subtotal + subtotal * tax
```

The integration test applies the demo patch with Git in a temporary directory and checks zero and nonzero tax rates.

## Interactive mode

Run `uv run main.py` with no arguments. After configuring Gemini as described below, paste an issue URL and continue the conversation.

```text
You: https://github.com/OWNER/REPO/issues/123
You: Explain why this happens.
You: Suggest another fix with a regression test.
You: exit
```

Follow-ups reuse the original commit, tool observations and up to eight recent exchanges. Each new proposed patch gets a separate run. After reviewing the latest patch, type `accept` or `reject`. Type `evaluate` to see metrics. A new issue URL or `reset` clears the conversation and active review selection while keeping saved runs. The `demo` command runs a separate offline example.

## Investigate a real issue

Set `GEMINI_API_KEY` in your environment or local `.env`. See [.env.example](.env.example). Set `GEMINI_MODEL` to a model available to your account that supports structured JSON output. The default is `gemini-2.5-flash`. An optional read-only `GITHUB_TOKEN` enables authenticated requests, including code search.

**Data sharing** — Gemini receives issue text, comments, paths and requested source excerpts or commit messages. Use repositories you have permission to share. File exclusions cannot catch every secret. Live calls may incur charges.

```bash
uv run python main.py solve https://github.com/OWNER/REPO/issues/123
```

Replace the URL with an actual issue. Each investigation has its own directory under `.resolver/runs/<id>/`.

| Artifact | Contents |
| --- | --- |
| `report.md` | Diagnosis and suggested tests, or an explanation of missing evidence |
| `case.json` | Commit, issue tokens, top files, tool trace and review decision |
| `fix.patch` | Proposed edits when validation succeeds |

Review the diff before applying it. In a clean checkout of the target repository at the recorded commit, run `git apply --check /absolute/path/to/fix.patch`. Verify the behavior and tests in an isolated environment before accepting. The agent never applies live patches, runs downloaded code, posts comments or opens PRs. A matching edit can still be wrong.

From the resolver directory, replace RUN_ID with the printed ID and choose one verdict.

```bash
uv run python main.py review RUN_ID accept
uv run python main.py review RUN_ID reject
uv run python main.py evaluate
```

A later review replaces the previous decision for that issue. Feedback stays on this machine. The ignored runs directory can contain sensitive information. Deleting a run also removes its feedback.

## How it works

1. [GitHub reader](resolver/github.py) parses the URL, fetches the issue and up to ten comments, then records the default branch commit. File reads use blob IDs from its tree.
2. [File ranker](resolver/ranking.py) tokenizes the title, body and paths. The baseline counts shared tokens. For personalization, it finds up to three accepted issues in the same repository with Jaccard similarity of at least 0.15. It excludes the current issue. Each previously changed path receives three times the sum of its neighbors' similarity scores. These weights are heuristics.
3. [Agent loop](resolver/agent.py) gives Gemini the top 40 paths and a typed action schema. Each turn it can filter paths, search code, read a source window, inspect history, finish or abstain. Python dispatches each action, caches observations and returns validation errors for a retry. The budget is 12 decisions.
4. **Patch generation** requires one unique block of complete lines per edited file, entirely within observed ranges. Python computes the diff against the pinned source. A run exits with 0 for a patch, 2 for abstention or 1 for a runtime error.

The learning component is a nearest-neighbor ranker. Gemini's weights stay fixed. The [runbook](runbook/) contains the original learning exercises. The standalone scripts in `tools/` are separate from the agent's available actions.

## Measuring the result

Both rankings are saved **before** review. For each accepted issue, Hit@1 and Hit@5 check whether at least one edited path appeared in the first one or five positions. Evaluation uses the latest review per issue and excludes offline demos. Try several related bugs in one repository, review each before the next investigation, then compare the two hit rates.

Accepted fixes are a selected sample. These metrics measure initial file retrieval on that sample. They cannot establish overall bug resolution accuracy or test correctness.

## Current limits

- GitHub may truncate large trees. Search follows the live branch, so results are filtered against the snapshot and actual reads use pinned blobs.
- Only eligible regular UTF-8 files up to 500 KB with simple paths are considered. No new files or renames. A patch can change up to five files.
- Instructions in repository content are untrusted. The prompt tells Gemini to ignore them, and the tool layer limits access. Review every suggestion independently.
