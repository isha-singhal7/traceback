# Traceback

A command-line tool that runs your pytest suite, sends the failing test and the relevant source files to Claude, and applies the proposed fix to a temporary copy of your project, retrying until the tests pass (up to 3 attempts).

Working out why a test fails is slow: you read the trace, find the right file, form a guess and rerun. Students who get the fix from an AI chat often paste it in without learning how to find the bug, so Traceback also has a learn mode that gives hints instead of the answer.

## Demo

Fix mode (`demo/cart.py` divides a percentage by 10 instead of 100):

```
$ python -m tbagent.cli run demo
FIXED after 1 attempt(s)
  Root cause: apply_discount divided the percentage by 10 instead of 100, so a 20% discount was computed as 200% off, giving -100 instead of 80.
  File:       cart.py
  Time:       2.9s
  Tokens:     909 in / 192 out
  Copy:       /var/folders/4w/h9j72zrj1gjf6mlrr8m3k1pm0000gn/T/tbagent__98igens
```

The fix is written to the temporary copy shown on the last line. `demo/cart.py` is not changed.

Learn mode:

```
$ python -m tbagent.cli run demo --learn
Traceback works on a copy. Your files won't be changed.
Looking for the bug...
Failing test: test_cart::test_checkout

Hint 1: Nothing crashed, so the bug is in code the test called. The test calls checkout(100), and checkout hands the real work to another function. Look at that helper function in cart.py. The answer it gives is not just a little off. It is negative, which is a big clue.

[n] next hint  [e] explain this technique  [a] ask a question  [c] check my fix  [r] reveal fix  [q] quit
> n
Hint 2: Work through apply_discount(100, 20) on paper, one step at a time. First write down price and pct. Then work out price * pct. Then divide that by the number in the formula. Last, subtract the result from price. Compare each number to what a 20% discount on 100 should be. Where does your paper first differ from what you expect?

> e
trace_by_hand: Pick a small input and work through each line on paper, writing down every variable. The first line where the actual value differs from what you expected is your bug.

> c
❌ test_cart::test_checkout: assert -100.0 == 80
 +  where -100.0 = checkout(100)

> q
Session summary
  Hints used:      2 of 3
  Fix revealed:    no
  Your fix passed: not yet
  Traceback did not modify your files.
```

Once the student has edited their own file, `[c]` passes and the session ends (output from a separate run):

```
> c
✅ All tests pass, you fixed it!

Session summary
  Hints used:      2 of 3
  Fix revealed:    no
  Your fix passed: yes
  Traceback did not modify your files.
```
**References**
- McCauley et al. (2008). *Debugging: A review of the literature from an education perspective.* Computer Science Education 18(2).
- Murphy et al. (2008). *Debugging: the good, the bad, and the quirky – a qualitative analysis of novices' strategies.* SIGCSE.
- LaToza, Arab, Loksa & Ko (2020). *Explicit programming strategies.* Empirical Software Engineering 25.
- *Context-Specific Instruction: A Longitudinal Study on Debugging Skill Acquisition and Retention for Novice Programmers* (arXiv:2509.22420).

## How it works

```mermaid
flowchart LR
    A[Copy project to temp dir] --> B[Run pytest<br/>--junitxml]
    B -->|all pass| Z[Done]
    B -->|failure| C[Gather context:<br/>trace files + imports]
    C --> D[Ask Claude for a fix<br/>root_cause, file, new_code]
    D --> E[Validate and apply<br/>to temp copy]
    E --> F[Rerun pytest]
    F -->|pass| Z
    F -->|fail| G{attempts < 3?}
    G -->|yes: undo, feed error back| C
    G -->|no| X[Not fixed]
```

| File | What it does |
|---|---|
| `tbagent/runner.py` | Runs pytest with `--junitxml` and a timeout, and returns failing tests as `{test_name, message, trace}`. |
| `tbagent/context.py` | Collects the project files named in the trace, plus local modules they import (2 levels deep). |
| `tbagent/llm.py` | One Claude call with a strict `submit_fix` tool; returns `{root_cause, file, new_code}` and token counts. |
| `tbagent/patcher.py` | Copies the project to a temp dir and validates and applies a fix there. |
| `tbagent/loop.py` | The retry loop: test → context → LLM → apply → retest, up to 3 attempts. |
| `tbagent/cli.py` | `run <folder> [--max-attempts N] [--learn]`, plus the learn-mode menu. |
| `tbagent/hints.py` | Learn mode: 3 graded hints from a verified fix, and a tutor that answers questions. |
| `tbagent/techniques.py` | The fixed list of debugging techniques that hints must choose from. |
| `benchmark/run_bench.py` | Runs the fix loop on every project in `benchmark/bugs/` and writes `results.json`. |

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
echo "ANTHROPIC_API_KEY=sk-ant-..." > .env   # .env is gitignored

python -m tbagent.cli run demo             # fix mode
python -m tbagent.cli run demo --learn     # learn mode
python -m benchmark.run_bench              # benchmark
```

The model is `claude-sonnet-5-5`, set in `tbagent/llm.py`.

## Design decisions

- **Chose `pytest --junitxml` over parsing printed output** because the XML is structured. Both `<failure>` and `<error>` count as failing, and a run that produces no XML raises an error rather than counting as a pass.
- **Chose to send the trace files plus local modules they import (2 levels deep), not the whole repo,** because "wrong answer" bugs fail inside the test file, so the trace never names the buggy module, and sending everything wastes tokens.
- **Chose a regex over `ast` for reading imports** because the file may contain a syntax error, which may itself be the bug.
- **Chose a strict tool schema with `tool_choice: auto` and a check that the tool was called** because the model rejects forced `tool_choice`.
- **Chose whole-file replacement over LLM-written diffs** because diffs often fail to apply.
- **Chose to validate every fix before applying it**: the file must be one we sent, must not be a test file and must resolve inside the copy. The model's output is not trusted.
- **Chose prompt rules against cheating** (never edit tests, no special-casing the test's inputs, smallest change, no new imports) because "tests pass" is easy to game.
- **Chose to copy the project before even the first test run** because pytest writes cache files into the folder it runs in.
- **Chose to undo a failed fix before retrying, and to feed its root cause and new error into the next prompt,** so each attempt starts from the real code and doesn't repeat itself. LLM errors (refusal, `max_tokens`, no tool call) count as failed attempts, not crashes.
- **Chose to count a benchmark fix only if the tests pass and the expected file was changed** because passing tests alone hid a workaround (see Benchmark).

## Learn mode

- **Verified fix first.** Hints are written only after the fix loop has made the tests pass. If no fix is verified, it prints "Couldn't verify a fix, so no hints" and stops.
- **3 hints, from vague to specific:** where the bug is, what to try by hand, and the idea of the fix in words, never in code. Each hint names one technique from a fixed list I wrote (`techniques.py`), informed by CS education research on novice debugging, and applies it to this bug. `[e]` shows the technique's description without an API call.
- **The tutor (`[a]`)** sees only the hints shown so far, so it can't skip ahead, and it ends each answer with a guiding question.
- **`[c]` check my fix** reruns the tests on the student's own folder in read-only mode (`-p no:cacheprovider` with `PYTHONDONTWRITEBYTECODE=1`). `[r]` shows only the changed lines.
- **Never modifies files.** Traceback doesn't commit, push or write to the student's files. All edits happen in the temporary copy.

## Benchmark

Six one-file bug projects in `benchmark/bugs/`, each with one test file.

The first version reported 5/5, but "fixed" only meant the tests passed. In `two_level_import` (test → `a.py` → `b.py`, bug in `b.py`), context only followed one import level, so the model never saw `b.py`. It rewrote `a.py` to hard-code the right answer instead, and its own root cause said that `b.py` still needed fixing. Adding a correct-file check dropped the score to 4/5. Following imports 2 levels deep brought it back to 5/5, with the fix in `b.py`. The `infinite_loop` bug was added later to test the pytest timeout.

Current results (`benchmark/results.json`):

| Bug | Fixed | Tests pass | Correct file | Attempts | Seconds | Tokens (in / out) |
|---|---|---|---|---|---|---|
| crash_keyerror | yes | yes | yes (`users.py`) | 1 | 3.2 | 1119 / 159 |
| edge_case_empty | yes | yes | yes (`average.py`) | 1 | 3.1 | 1010 / 173 |
| infinite_loop | yes | yes | yes (`search.py`) | 1 | 33.2 | 963 / 197 |
| off_by_one | yes | yes | yes (`stats.py`) | 1 | 3.1 | 951 / 171 |
| two_level_import | yes | yes | yes (`b.py`) | 1 | 2.7 | 961 / 179 |
| wrong_type | yes | yes | yes (`bill.py`) | 1 | 2.7 | 899 / 167 |

**Fixed 6/6 · average 1.0 attempts · average 8.0 s · 6949 tokens total.** `infinite_loop` takes about 33 s because the first test run waits out the 30-second timeout.

## Limitations and next steps

- **Small benchmark.** It has 6 bugs, each one file in a tiny project. That isn't evidence about real codebases.
- **The retry path is barely exercised.** Every benchmark bug was fixed on the first attempt.
- **Whole-file context won't scale to large files.** Next: function-level context with a token budget.
- **The timeout covers the whole pytest run, not each test.** A slow but healthy suite over 30 s is reported as an infinite loop, and other failures in that run are hidden.
- **One file per fix.** Bugs that need edits in two files can't be fixed.
- **No sandboxing.** The tests and the model's code run with your user's permissions. Only use it on code you trust.
- **Temp copies are never cleaned up.**
- **Approximate accounting.** Import detection is regex-based, and tokens from attempts that error out aren't counted, so totals can be slightly low.

## Built with

Python, pytest and the Claude API. Developed with Claude Code as a coding assistant; I designed the architecture, prompts and evaluation.
