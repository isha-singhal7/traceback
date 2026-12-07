"""Ask Claude for a fix to a failing test, returned as structured output via a tool call."""
import sys

import anthropic
from dotenv import load_dotenv

load_dotenv()  # puts ANTHROPIC_API_KEY from .env into the environment

MODEL = "claude-sonnet-5-5"

SYSTEM_PROMPT = """You are a debugging assistant. You are given a failing pytest test, its stack trace,
and the relevant source files. Find the root cause and fix it.

Rules:
- Fix the source code, never the test files.
- Fix the real bug in general. Do not special-case the test's specific inputs.
- Make the smallest change that fixes the bug. Keep all other code exactly the same.
- Change only one file. Use the file name exactly as given.
- Return the COMPLETE new contents of that file.
- Do not add new imports or libraries.
- root_cause: 1-2 plain-English sentences explaining what was wrong.
- If previous attempts are listed, they failed. Read why and try a different fix."""

SUBMIT_FIX_TOOL = {
    "name": "submit_fix",
    "description": "Submit the fix: the root cause, the file to replace, and its complete new contents.",
    "strict": True,  # the API guarantees the tool input matches this schema exactly
    "input_schema": {
        "type": "object",
        "properties": {
            "root_cause": {"type": "string"},
            "file": {"type": "string"},
            "new_code": {"type": "string"},
        },
        "required": ["root_cause", "file", "new_code"],
        "additionalProperties": False,
    },
}


def build_user_message(failure, files, previous_attempts=None):
    """Lay out the failing test, the source files, and any failed attempts as plain text."""
    parts = [
        "## Failing test",
        f"Test: {failure['test_name']}",
        f"Message: {failure['message']}",
        f"Trace:\n```\n{failure['trace']}\n```",
        "## Source files",
    ]
    for name, contents in files.items():
        parts.append(f"### {name}\n```python\n{contents}\n```")
    if previous_attempts:
        parts.append("## Previous failed attempts")
        for i, attempt in enumerate(previous_attempts, 1):
            parts.append(f"Attempt {i}:\nRoot cause guessed: {attempt['root_cause']}\n"
                         f"Result: still failing with:\n```\n{attempt['new_error']}\n```")
    parts.append("Call the submit_fix tool with your fix.")
    return "\n\n".join(parts)


def ask_for_fix(failure, files, previous_attempts=None):
    """Ask Claude for a fix. Returns {root_cause, file, new_code, input_tokens, output_tokens}."""
    client = anthropic.Anthropic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,  # room for a whole file's new contents
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": build_user_message(failure, files, previous_attempts)}],
        tools=[SUBMIT_FIX_TOOL],
        # Sonnet 5.5 rejects forced tool_choice ("tool"/"any") with a 400, so use "auto";
        # the prompt asks for submit_fix, and we check below that it was actually called.
        tool_choice={"type": "auto"},
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined to answer this request.")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Response hit max_tokens before the fix was complete.")
    tool_call = next((b for b in response.content
                      if b.type == "tool_use" and b.name == "submit_fix"), None)
    if tool_call is None:
        raise RuntimeError("Claude did not call submit_fix.")
    return {
        **tool_call.input,  # root_cause, file, new_code
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }


if __name__ == "__main__":
    from tbagent.context import get_context
    from tbagent.runner import run_tests

    target = sys.argv[1] if len(sys.argv) > 1 else "."
    failures = run_tests(target)
    if not failures:
        sys.exit("All tests passed; nothing to fix.")
    fix = ask_for_fix(failures[0], get_context(failures[0], target))
    print(f"Root cause: {fix['root_cause']}")
    print(f"File:       {fix['file']}")
    print(f"Tokens:     {fix['input_tokens']} in / {fix['output_tokens']} out")
