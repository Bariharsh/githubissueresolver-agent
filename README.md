# GitHub Issue Resolver

Paste a GitHub issue URL into the terminal. The agent reads the issue, looks through the repository and suggests a fix. You get a file showing exactly which lines would change, along with an explanation and a plan for testing the fix.

I built this project to learn how an AI agent decides what to do next. I also wanted to see whether feedback on one bug could help it find the right file for the next one.

[Try the demo](#try-the-demo) · [Investigate an issue](#investigate-an-issue) · [Follow the code](#how-the-agent-works) · [See how feedback works](#how-the-agent-learns-from-feedback)

## Try the demo

You need Git and [uv](https://docs.astral.sh/uv/), a tool that sets up Python projects. This project uses Python 3.14. If you've already downloaded the repository, open a terminal in its folder and skip the first two commands.

```bash
git clone https://github.com/Bariharsh/githubissueresolver-agent.git
cd githubissueresolver-agent
```

```bash
uv sync --locked
uv run python main.py demo
uv run python -m unittest discover -v
```

The first command installs the dependency versions recorded in [uv.lock](uv.lock). Once they're installed, the demo and tests run offline without API keys.

The demo starts with a checkout bug. A customer buys something for $100 and pays 10% tax. The checkout shows $10 instead of $110. Can you spot why?

```diff
 def total(prices, tax):
-    return sum(prices) * tax
+    subtotal = sum(prices)
+    return subtotal + subtotal * tax
```

The line marked `-` calculates just the tax. The two lines marked `+` add it to the original price. This format is called a unified diff. The agent saves it as a patch, a file you can review and apply with Git.

**The first error in the demo is intentional.** The [scripted example](resolver/demo.py) first tries to replace a line that uses `subtotal`. That variable doesn't exist yet. Python rejects the edit and the script tries again with the exact line from the file. The demo shows how the validator works without calling Gemini.

The [integration test](tests/test_resolver.py) applies the patch in a temporary folder. It checks that $100 with 10% tax comes to $110 and that $20 with zero tax stays $20.

## Investigate an issue

Before you start, make sure you have permission to share the repository's contents with Gemini. The agent sends issue text, comments, file paths, selected code and commit messages to the model. It also sends your follow-up questions. Live requests may cost money.

### Set up your keys

Copy [.env.example](.env.example) to a file named `.env` in the project folder. If you already have a `.env` file, edit it directly. You can also set these variables in your shell.

| Variable | What to enter |
| --- | --- |
| `GEMINI_API_KEY` | Your Gemini API key. You need it for live investigations. |
| `GEMINI_MODEL` | A model available to your account that supports structured JSON output. The project defaults to `gemini-2.5-flash`. |
| `GITHUB_TOKEN` | Optional for public issues. Use a read-only token for authenticated requests, including GitHub code search. |

Keep your keys out of chat and Git commits. Git ignores the local `.env` file.

### Start a conversation

Run `uv run main.py` with no arguments. Paste the address of a real GitHub issue in place of the example URL. Choose a bug with clear steps to reproduce it so you can check the proposed fix yourself.

```text
You: https://github.com/OWNER/REPO/issues/123
You: Explain why this happens.
You: Suggest another fix with a regression test.
You: exit
```

A regression test checks that the bug stays fixed. A useful one fails on the original code and passes after the change.

Follow-up questions use the same version of the code, earlier tool results and up to eight recent exchanges. If you ask for another fix, the agent starts from the original code again. Each proposal gets its own folder so you can compare them.

| Type this at the prompt | What happens |
| --- | --- |
| `demo` | Run the offline example separately from the current conversation. |
| `accept` or `reject` | Record your decision about the active patch. |
| `evaluate` | Compare file rankings across reviewed issues. |
| `reset` | Clear the conversation and active patch selection. Saved runs stay on disk. |
| A new issue URL | Start a fresh investigation. |
| `exit` or `quit` | Close the session. |

For a single investigation, you can skip the chat prompt.

```bash
uv run python main.py solve https://github.com/OWNER/REPO/issues/123
```

## Review a proposed fix

The terminal prints a run ID and a folder under `.resolver/runs/<id>/`. Open that folder in your editor.

| File | What to look for |
| --- | --- |
| `report.md` | The suspected cause and suggested tests. If the agent couldn't propose a fix, read why here. |
| `fix.patch` | The exact changes. This file appears only when a proposal passes validation. |
| `case.json` | The Git commit, words from the issue, ranked paths, action history and any feedback you gave. |

First, read the patch. Does it address the behavior described in the issue? Check for unrelated changes, especially changes to tests that could hide the bug.

Next, open a clean checkout of the **target repository** at the commit recorded in the report. Run `git apply --check /absolute/path/to/fix.patch` with the actual patch path. This checks whether Git can apply the changes without modifying your files.

If the patch looks safe, apply it in an isolated checkout and run the project's tests. Try the original steps that triggered the bug. The agent itself never applies live patches, executes downloaded code, comments on issues or opens pull requests.

In chat, type `accept` or `reject`. For a saved run, return to the resolver folder and replace `RUN_ID` with the printed ID. **Choose one** of the first two commands. The third shows your results.

```bash
uv run python main.py review RUN_ID accept
uv run python main.py review RUN_ID reject
uv run python main.py evaluate
```

The latest review for each issue counts. Feedback stays on your machine. Git ignores the runs folder, which can contain sensitive project details. Deleting a run also removes its review.

## How the agent works

The easiest way to understand the loop is to follow one request through the code.

1. [main.py](main.py) takes the URL and starts an investigation.
2. [github.py](resolver/github.py) reads the issue and up to ten comments. It records the latest commit on the default branch and gets the list of files. The commit acts like a snapshot, so a new push won't change the source halfway through a conversation.
3. [ranking.py](resolver/ranking.py) puts likely files first. Gemini initially sees the top 40 paths. It can ask to see more.
4. [agent.py](resolver/agent.py) asks Gemini to choose an action. Python checks the response, runs the requested tool and sends the result back. Gemini then chooses the next action.

For example, Gemini might ask to read `shop.py` starting at line 1. Python checks that the path belongs to the snapshot and returns up to 150 lines or 10,000 characters. Now Gemini can refer to the actual function when it proposes an edit.

| Action | What Python does |
| --- | --- |
| `paths` | Find file names containing a search term. |
| `search` | Ask GitHub to find a word or phrase in code. |
| `read` | Return a section of a file. |
| `history` | Read up to five recent commit messages for a file. |
| `finish` | Check the proposed edits and build a patch. |
| `answer` | Reply to a follow-up question. |
| `abstain` | Explain why the agent can't suggest a fix. |

The `Action` and `Edit` classes use Pydantic to define the fields Gemini can return as JSON. Python keeps earlier tool results so repeated requests can refer back to them. Each investigation or follow-up gets up to 12 decisions, including retries.

### Why an edit can fail

For each file, Gemini supplies the original lines and their replacement. Python checks that the original block appears exactly once and that the agent has read every line in it. If the same line occurs twice, Gemini can include nearby lines to identify the right occurrence.

Python sends validation errors back to Gemini while there are decisions left. Once the edits pass, Python parses edited Python files with the local interpreter and builds the diff from the saved source. Code written for another Python version may fail this check. These checks catch invented or ambiguous lines. A patch can still introduce a bug.

## How the agent learns from feedback

Suppose a new issue says "checkout tax rounds incorrectly." The file `checkout.md` shares one word with the issue. The file `shop.py` shares none. A ranking based on file names alone puts the documentation first.

Now suppose you previously accepted a fix in `shop.py` for "checkout tax rounding." The agent can use that example to rank the source file higher. You can follow the same example in `test_feedback_changes_ranking` in the [tests](tests/test_resolver.py).

The ranker splits text into sets of words called tokens. It lowercases them, splits names like `salesTax` and drops common words such as "the." It uses the issue title and body for ranking.

| Calculation | Result |
| --- | --- |
| Words in both issues | checkout, tax |
| Different words across both issues | checkout, tax, rounds, incorrectly, rounding |
| Similarity | 2 shared words divided by 5 distinct words = 0.4 |
| Score for `checkout.md` | 1 matching word = 1 |
| Score for `shop.py` | 0 matching words + 3 × 0.4 = 1.2 |

That fraction is called **Jaccard similarity**. The ranker keeps the three closest accepted issues from the same repository and drops any scoring below 0.15. It skips the current issue. For each file, it adds three times the sum of the similarity scores from examples that changed that file.

This is a form of nearest-neighbor learning. The examples live on disk and Gemini's weights stay fixed. Rejecting a fix keeps it out of the examples. The cutoff and multiplier are design choices you can experiment with in [ranking.py](resolver/ranking.py).

## Measure whether feedback helps

In a [25-case SymPy benchmark](BENCHMARK.md), the ranker put a reference file in the top five for 8 cases. Feedback moved one additional file into first place. The report includes the individual ranks and a live Gemini attempt that shows why a patch still needs testing.

Try a few related issues in the same repository. Review each fix before starting the next issue, then type `evaluate` in chat.

The resolver saves two rankings before you review a patch. The baseline uses words from the issue and file paths. The personalized ranking also uses earlier accepted fixes.

- **Hit@1** asks whether the first file was one of the files changed by the accepted patch.
- **Hit@5** asks whether any of the first five files appeared in that patch.

If the relevant file ranked third, that counts as a miss for Hit@1 and a hit for Hit@5. The evaluation uses the latest review per issue and leaves out demos. Only accepted patches contribute to the hit rates, so the numbers tell you about file selection on those cases. They can't tell you how often the agent fixes bugs correctly.

## Where to start reading the code

If you're learning to build agents, the numbered files in [runbook](runbook/) follow my original experiments, from a basic script to tool execution and interactive chat. The standalone examples in [tools](tools/) are separate from the actions available to the live agent.

For a shorter exercise, open [demo.py](resolver/demo.py) beside [agent.py](resolver/agent.py). Follow the first call to `scripted` through `Investigation.run`, then look at `patch_for`. Try predicting which edit will fail before you run the demo.

The [test suite](tests/test_resolver.py) covers the agent loop, URL and file checks, patch generation, follow-up questions and ranking. The [GitHub Actions workflow](.github/workflows/tests.yml) runs the offline tests on pushes and pull requests. The Gemini test uses a simulated API response, so a passing test doesn't verify your live credentials.

## Troubleshooting and limits

| What you see | What to check |
| --- | --- |
| Missing Gemini key | Check that `.env` is in the project folder and contains `GEMINI_API_KEY`. You can still run the demo. |
| GitHub request failed | Check the issue URL, token permissions and rate limit. A pull request URL won't work. |
| Code search unavailable | The agent can still filter file paths and read files. Search uses the live branch, so the agent filters results against the saved snapshot. |
| A file is missing | GitHub can shorten the file list for large repositories. The reader skips unusual paths, common secret files, links and files over 500 KB. Source must be UTF-8 text. |
| No patch appeared | Read `report.md` and the action history in `case.json`. The agent may have run out of decisions or lacked enough evidence. |
| No evaluation scores yet | Review and accept a real patch first. Offline demos don't count. |

A patch can edit one block per file in up to five existing files. It can't create or rename files. For scripts, `solve` returns exit code 0 for a proposed patch, 2 when the agent abstains and 1 for a runtime error.

Repository text can contain misleading instructions or credentials. The prompt tells Gemini to ignore instructions embedded in the content, and Python limits which tools it can use. File filters can miss secrets. Check what you're allowed to share before investigating a private project.
