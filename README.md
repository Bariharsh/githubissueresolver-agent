# GitHub Issue Resolver

Open an issue on GitHub, run `uv run main.py` and paste the issue URL. The agent reads the issue and the repository's current code, then explains what might be wrong. When it can suggest a fix, it saves the proposed changes and a test plan on your computer. You decide what to apply.

**You can start with an issue you created a minute ago.** You don't need past fixes, a training dataset or a list of predefined problems. The agent starts when you paste a URL. It doesn't monitor GitHub in the background.

[Investigate an issue](#investigate-an-issue) · [Try the demo](#try-the-demo) · [Follow the code](#how-the-agent-works) · [See how feedback works](#how-the-agent-learns-from-feedback) · [What is SWE-bench?](#what-is-swe-bench)

## Investigate an issue

You need Git and [uv](https://docs.astral.sh/uv/), a tool that sets up Python projects. This project uses Python 3.14. If you've already downloaded the repository, open a terminal in its folder and skip the first two commands.

```bash
git clone https://github.com/Bariharsh/githubissueresolver-agent.git
cd githubissueresolver-agent
```

Run `uv sync --locked` to install the versions listed in [uv.lock](uv.lock). If you'd like to see how a proposed fix looks before setting up Gemini, [try the offline demo](#try-the-demo).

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

Suppose you're training a language model and the loss suddenly becomes `NaN` (meaning "not a number"). Open an issue in your repository and describe what you saw. Include the command you ran, the settings you used and when the problem appeared. Leave out secrets.

Run `uv run main.py` in the resolver folder. At the `You:` prompt, paste the URL of the issue you just opened. Replace the example URL below with yours.

```text
You: https://github.com/OWNER/REPO/issues/123
You: Explain why this happens.
You: Suggest another fix with a regression test.
You: exit
```

For this training issue, the agent might look for the training loop and read how it calculates the loss. You can ask which lines support its explanation. If you push new code or edit the issue, paste the URL again to start a fresh investigation.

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

## Try the demo

This optional exercise uses a scripted checkout bug. You can run it without a GitHub issue. If you've already installed the project, skip the first command.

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

## How the agent works

Gemini chooses what to look at next. Python fetches the requested information and gives it back to Gemini. Here's how that loop starts when you paste a URL.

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

On your first issue, the agent compares words in the issue with words in file paths. You can keep using it this way. If you type `accept`, the agent remembers which files that suggestion touched. It can give those files a higher score when you report a similar bug in the same repository. Accepting a suggestion doesn't change the code on GitHub.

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

Try a few related issues in the same repository. Review each fix before starting the next issue, then type `evaluate` in chat.

The resolver saves two rankings before you review a patch. The baseline uses words from the issue and file paths. The personalized ranking also uses earlier accepted fixes.

- **Hit@1** asks whether the first file was one of the files changed by the accepted patch.
- **Hit@5** asks whether any of the first five files appeared in that patch.

If the relevant file ranked third, that counts as a miss for Hit@1 and a hit for Hit@5. The evaluation uses the latest review per issue and leaves out demos. Only accepted patches contribute to the hit rates, so the numbers tell you about file selection on those cases. They can't tell you how often the agent fixes bugs correctly.

## What is SWE-bench?

SWE stands for software engineering. A benchmark is a set of problems you can use to measure performance. [SWE-bench Lite](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Lite) collects historical GitHub issues along with the code from before each fix and the changes developers made.

Why use old issues? We know which files the developers changed. That gives us a way to check whether the agent would have looked in the right place.

For example, imagine a developer fixed a checkout bug in `payment.py`. We give the ranker the old issue description and the file names available at the time. If it puts `payment.py` third, that's a hit in the top five and a miss in first place. Only after scoring do we let later cases use that fix as feedback.

I ran this experiment on 25 historical problems from SymPy, a Python math library.

| Where a file from the developer's fix appeared | Using file names alone | With earlier fixes |
| --- | ---: | ---: |
| First (Hit@1) | 2 of 25 | 3 of 25 |
| Top five (Hit@5) | 8 of 25 | 8 of 25 |
| Top 40 (Hit@40) | 11 of 25 | 11 of 25 |

Feedback moved one more relevant file into first place. The top-five and top-40 counts stayed the same. These results measure how well the ranker finds files. They don't tell us how many bugs Gemini could fix.

| What you want to do | What to run | Where the data comes from |
| --- | --- | --- |
| Investigate your own issue | `uv run main.py`, then paste its URL | The agent fetches the issue and files from GitHub on demand. |
| Learn how a patch gets checked | `uv run python main.py demo` | A scripted example in [demo.py](resolver/demo.py). |
| Check your own feedback | Type `evaluate` in chat | Reviews saved on your computer. |
| Repeat the historical experiment | `uv run python benchmark.py` | SWE-bench Lite and historical file lists from GitHub. |

Only the last command downloads benchmark problems. The live agent never reads those problems or their answers. The [benchmark report](BENCHMARK.md) explains how to reproduce the scores and describes a separate live Gemini attempt. You can also inspect [each case's rank](benchmark-results.json).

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
