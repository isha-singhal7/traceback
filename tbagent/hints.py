"""Learn mode: turn a verified fix into 3 graded hints, and answer student questions about it."""
import difflib

import anthropic

from tbagent.llm import MODEL  # importing llm also loads .env
from tbagent.techniques import TECHNIQUES

HINTS_SYSTEM_PROMPT = (
    "You are a patient CS tutor. Using the verified fix, write exactly 3 hints that lead a beginner "
    "to find the bug themselves. Hint 1: where the bug is. Hint 2: what to examine or try by hand. "
    "Hint 3: the idea of the fix, in words. Each hint names one technique from the allowed list and "
    "applies it specifically to this bug. Never include code from the fix. Use simple language."
)
TUTOR_SYSTEM_PROMPT = ("Answer like a tutor: explain simply, end with a guiding question, "
                       "and never show the fixed code. Use plain text, no Markdown. Only explain "
                       "up to the level of the hints shown so far; don't skip ahead to the answer.")


def _hint_schema(description):
    return {
        "type": "object",
        "description": description,
        "properties": {
            "technique": {"type": "string", "enum": list(TECHNIQUES)},
            "hint": {"type": "string"},
        },
        "required": ["technique", "hint"],
        "additionalProperties": False,
    }


# Three named fields (not an array) so strict mode guarantees exactly 3 hints, in order.
SUBMIT_HINTS_TOOL = {
    "name": "submit_hints",
    "description": "Submit exactly 3 hints, from vague to specific.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "hint_1": _hint_schema("Where the bug is."),
            "hint_2": _hint_schema("What to examine or try by hand."),
            "hint_3": _hint_schema("The idea of the fix, in words. No code."),
        },
        "required": ["hint_1", "hint_2", "hint_3"],
        "additionalProperties": False,
    },
}


def fix_diff(result, context_lines=3):
    """Unified diff of the verified fix (original_code -> new_code) as one string."""
    name = result["file"]
    return "\n".join(difflib.unified_diff(
        result["original_code"].splitlines(), result["new_code"].splitlines(),
        fromfile=f"a/{name}", tofile=f"b/{name}", lineterm="", n=context_lines))


def _case_text(failure, files, result):
    """The failure, the original source files, and the verified fix, as plain text."""
    parts = [f"## Failing test\nTest: {failure['test_name']}\nMessage: {failure['message']}\n"
             f"Trace:\n```\n{failure['trace']}\n```", "## Original source files"]
    for name, contents in files.items():
        parts.append(f"### {name}\n```python\n{contents}\n```")
    parts.append(f"## Verified fix (makes the tests pass)\n```diff\n{fix_diff(result)}\n```")
    return "\n\n".join(parts)


def make_hints(failure, files, result):
    """Return [{technique, hint}] x 3 for a verified fix. Raises RuntimeError if none come back."""
    techniques = "\n".join(f"- {name}: {desc}" for name, desc in TECHNIQUES.items())
    response = anthropic.Anthropic().messages.create(
        model=MODEL,
        max_tokens=16000,
        system=HINTS_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": (
            f"{_case_text(failure, files, result)}\n\n## Allowed techniques\n{techniques}\n\n"
            "Call the submit_hints tool with your 3 hints.")}],
        tools=[SUBMIT_HINTS_TOOL],
        tool_choice={"type": "auto"},  # forced tool_choice is a 400 on this model
    )
    call = next((b for b in response.content
                 if b.type == "tool_use" and b.name == "submit_hints"), None)
    if call is None:
        raise RuntimeError(f"Claude did not call submit_hints (stop_reason={response.stop_reason}).")
    return [call.input[f"hint_{i}"] for i in (1, 2, 3)]


def tutor_context(failure, files, result):
    """The case the tutor grounds its answers in (failure, files, verified fix), for ask_tutor."""
    return _case_text(failure, files, result)


def ask_tutor(question, context, history, hints_shown):
    """Answer a student's question at the level of the hints they've seen so far.

    history is a list of (question, answer) pairs from before; hints_shown is the hints revealed.
    """
    hint_text = "\n".join(f"Hint {i} ({h['technique']}): {h['hint']}"
                          for i, h in enumerate(hints_shown, 1))
    turns = history + [(question, None)]
    messages = []
    for i, (q, a) in enumerate(turns):
        text = q
        if i == len(turns) - 1:
            # Hints go on the newest question, since more may have been shown since the last one.
            text = f"## Hints the student has seen so far\n{hint_text}\n\n## Student question\n{q}"
        elif i == 0:
            text = f"## Student question\n{q}"
        if i == 0:
            # The case context rides along with the first question so every turn can see it.
            text = f"{context}\n\n{text}"
        messages.append({"role": "user", "content": text})
        if a is not None:
            messages.append({"role": "assistant", "content": a})
    response = anthropic.Anthropic().messages.create(
        model=MODEL, max_tokens=16000, system=TUTOR_SYSTEM_PROMPT, messages=messages)
    # Skip thinking blocks; keep only the visible answer.
    return "".join(b.text for b in response.content if b.type == "text").strip()
