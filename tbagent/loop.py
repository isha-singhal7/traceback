"""The fix loop: run tests, ask Claude for a fix, apply it to a copy, retry up to max_attempts."""
import os
import shutil
import time

from tbagent.context import get_context
from tbagent.llm import ask_for_fix
from tbagent.patcher import apply_fix, make_copy
from tbagent.runner import run_tests


def _describe(failure):
    """One failure as text to feed back to the model on the next attempt."""
    return f"{failure['test_name']}: {failure['message']}\n{failure['trace']}"


def fix_repo(folder, max_attempts=3):
    """Try to make folder's tests pass by fixing a temp copy. The original folder is never touched."""
    start = time.monotonic()
    result = {"fixed": False, "attempts": 0, "root_cause": None, "file": None,
              "original_code": None, "new_code": None, "copy_path": None,
              "seconds": 0.0, "input_tokens": 0, "output_tokens": 0,
              "failure": None, "files": None}  # original failure + context, for learn mode

    # Even the first test run happens on the copy: pytest writes caches into the folder it runs in.
    copy_path = make_copy(folder)
    failures = run_tests(copy_path)
    if not failures:
        shutil.rmtree(copy_path)  # nothing to fix, so no copy to keep
        result.update(fixed=True, seconds=time.monotonic() - start)
        return result

    result["copy_path"] = copy_path
    previous = []  # [{root_cause, new_error}] for each failed attempt, fed back to the model
    for attempt in range(1, max_attempts + 1):
        result["attempts"] = attempt
        failure = failures[0]
        files = get_context(failure, copy_path)
        if attempt == 1:  # the copy is still untouched here, so these are the true originals
            result.update(failure=failure, files=files)
        try:
            fix = ask_for_fix(failure, files, previous or None)
        except RuntimeError as err:  # refusal, max_tokens, or submit_fix not called
            previous.append({"root_cause": "(no fix returned)", "new_error": f"No fix: {err}"})
            continue
        result["input_tokens"] += fix["input_tokens"]
        result["output_tokens"] += fix["output_tokens"]
        result.update(root_cause=fix["root_cause"], file=fix["file"], new_code=fix["new_code"])

        try:
            original = apply_fix(copy_path, fix, files)
        except ValueError as err:
            previous.append({"root_cause": fix["root_cause"], "new_error": f"Fix rejected: {err}"})
            continue
        result["original_code"] = original

        failures = run_tests(copy_path)
        if not failures:
            result["fixed"] = True
            break
        previous.append({"root_cause": fix["root_cause"], "new_error": _describe(failures[0])})
        # Undo the failed edit so the next attempt starts from the real code, not a broken guess.
        with open(os.path.join(copy_path, fix["file"]), "w", encoding="utf-8") as fh:
            fh.write(original)
        failures = run_tests(copy_path)

    result["seconds"] = time.monotonic() - start
    return result
