# Can the ranker find the file a maintainer changed?

I replayed 25 historical SymPy problems from the [SWE-bench Lite test split](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Lite). Each problem comes with a description, a Git commit from before the fix and a reference patch. That gives us a way to check the initial file list before asking a model to write code.

| Where a reference file appeared | Path matching | With earlier fixes |
| --- | ---: | ---: |
| First | 2/25 (8%) | 3/25 (12%) |
| Top 5 | 8/25 (32%) | 8/25 (32%) |
| Top 40 | 11/25 (44%) | 11/25 (44%) |

Forty matters because Gemini sees the first 40 paths at the start of an investigation. For 14 cases, both rankings missed every reference file in that initial list. The agent would have to look further.

Feedback moved the LaTeX printer from second to first on case 14774. On case 13915 the first matching file fell from 180th to 181st. The other 23 ranks stayed the same. One extra first-place hit is too little evidence to claim a general improvement.

## Reproduce the table

From the project folder, run `uv run python benchmark.py`. This downloads public dataset records and GitHub file lists. An optional read-only `GITHUB_TOKEN` in `.env` helps with rate limits. No Gemini key is needed. The script caches downloads in `.resolver/bench/` and rewrites [benchmark-results.json](benchmark-results.json) with the individual ranks, commit IDs, eligible file counts and reference paths.

1. Take rows 200 through 299 of the test split, keep SymPy cases, sort by `created_at` and use the earliest 25 in that slice. This is a single-repository sample.
2. For each case, request the GitHub tree at `base_commit`. Use the same path and size filters as the live agent. Rank paths using the first 8,000 characters of the problem statement.
3. Compare both rankings with the original paths in the reference patch. Count the first matching path, starting at 1. A missing match counts as a miss.
4. Only after scoring, add that case's reference paths to memory for later cases. This simulates accepting past fixes. It assumes earlier fixes are available immediately and uses no personal review data.

These are file retrieval scores. The benchmark doesn't ask Gemini to solve 25 issues or run the SWE-bench test harness.

## Live Gemini check on one case

I used the problem statement for `sympy__sympy-11400` and the [original C printer](https://github.com/sympy/sympy/blob/8dcb12a6cf500e8738d6729ab954a261758f49ca/sympy/printing/ccode.py) fetched from GitHub. The goal was to print a C expression for `sinc(x)` that handles zero. I limited each attempt to six decisions and restricted search to snapshot paths. The reference patch stayed out of the model input.

Two early attempts ended with API errors (503 and 404). Gemini 3.1 Flash Lite then found the right file but inserted a method between an `elif` and its `else`. Git could apply the patch even though Python couldn't parse it. That failure led to a Python syntax check in [patch_for](resolver/agent.py) and a regression test.

On a fresh attempt the model mapped `sinc` directly to a C function named `sinc`. The patch passed Python parsing and `git apply --check`. I checked the proposed C call separately with GCC.

```bash
printf '#include <math.h>\ndouble test(double x){return sinc(x);}\n' | gcc -std=c11 -Werror=implicit-function-declaration -fsyntax-only -xc -
```

GCC reported an implicit declaration of `sinc`. A follow-up with compiler feedback produced an answer without a new patch. **The case remains unresolved.** This was a check of the proposed function call, not a run of SymPy's full tests.
