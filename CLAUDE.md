# Traceback
CLI that runs pytest, finds failing tests, asks Claude for a fix, applies it to a temp copy of the repo, and retries up to 3 times.

## Design decisions
- Python CLI, code lives in tbagent/ (not "traceback": that name shadows the stdlib)
- Read test results with pytest --junitxml (structured), not by parsing printed text
- Send only the files named in the stack trace, not the whole repo
- LLM returns JSON {root_cause, file, new_code} via structured output; replace the whole file, not diffs
- Validate the LLM output: reject files that don't exist in the repo
- Never modify the real repo: work in a temp copy
- Max 3 attempts; feed the latest failure back in on each retry
- Log results to JSON
- Count both <failure> and <error> testcases as failing
- If pytest produces no XML, raise an error (never treat a broken run as passing)

## Rules for Claude
- Build ONE file at a time; wait for me before moving on
- Keep code simple and readable; explain any non-obvious line