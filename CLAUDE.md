# Traceback
CLI that runs pytest, finds failing tests, asks Claude for a fix, applies it to a temp copy of the repo, and retries up to 3 times.

## Design decisions
- Python CLI, code lives in tbagent/ (not "traceback": that name shadows the stdlib)
- Read test results with pytest --junitxml (structured), not by parsing printed text
- Count both <failure> and <error> testcases as failing
- If pytest produces no XML, raise an error (never treat a broken run as passing)
- Send only relevant files: the ones named in the stack trace, plus local modules they import (traces miss "wrong answer" bugs, where the assert fails in the test file)
- Read imports with a regex, not ast: the files may have syntax errors (that may be the bug)
- LLM returns {root_cause, file, new_code} via a strict tool schema; the code verifies the tool was called.
  Forced tool_choice isn't supported by the model, so this is the fallback.
- Replace the whole file instead of applying LLM-written diffs (diffs often fail to apply)
- System prompt guards against cheating: never edit tests, no special-casing test inputs,
  smallest change, no new imports
- Validate every fix: the file must be one we sent, not a test file, and inside the copy
- Never modify the real repo: copy first, even for the first test run (pytest writes cache files)
- Undo a failed fix before retrying, so each attempt starts from the real code
- Max 3 attempts; feed each failed attempt's root cause + new error back into the next prompt
- LLM errors (refusal, max_tokens, no tool call) count as failed attempts, not crashes
- Learn mode: hints only after a verified fix; techniques chosen by the LLM from a fixed list written by me
    -  Students can check their own fix anytime; checks on the original run read-only (no cache files)
    - The tutor only sees the hints shown so far, so it can't skip ahead
    - Traceback never commits, pushes, or modifies the user's files
- Benchmark counts a fix only if tests pass AND the correct file was changed (caught the model hard-coding around a bug it couldn't see)
- Context follows imports 2 levels deep
## Rules for Claude
- Build ONE file at a time; wait for me before moving on
- Keep code simple and readable; explain any non-obvious line

## Known limitations / next steps
- Temp copies are never cleaned up
- Tokens from attempts that error out aren't counted, so totals can be slightly low
- Import detection is regex-based and approximate
- Only fixes one file per attempt