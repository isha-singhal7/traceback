"""Run pytest on a folder and return the failing tests as structured dicts."""
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

TIMEOUT_MESSAGE = "Tests timed out (possible infinite loop)"
# A frame in a faulthandler stack dump: File "/path/x.py", line 7 in func_name
DUMP_FRAME = re.compile(r'File "(.+?\.py)", line (\d+) in (\w+)')


def _timeout_failure(stderr, folder):
    """Turn pytest's faulthandler stack dump into a failure that get_context can read."""
    root = os.path.realpath(folder)
    # Keep only frames in the project itself; pytest/pluggy internals are just noise for the model.
    frames = [(p, line, func) for p, line, func in DUMP_FRAME.findall(stderr or "")
              if os.path.realpath(p).startswith(root + os.sep)]
    # Rewrite frames as "path:line in func" so get_context's name.py:LINE pattern finds the files.
    trace = "\n".join(f"{path}:{line} in {func}" for path, line, func in frames)
    test = next(((p, f) for p, _, f in frames if os.path.basename(p).startswith("test_")), None)
    name = f"{os.path.basename(test[0])[:-3]}::{test[1]}" if test else "(unknown test)"
    return {"test_name": name, "message": TIMEOUT_MESSAGE, "trace": trace}


def run_tests(folder, read_only=False, timeout=30):
    """Run pytest on `folder`; return [{test_name, message, trace}] for each failing test.

    read_only=True stops pytest writing .pytest_cache and __pycache__ into folder.
    If pytest runs longer than `timeout` seconds it is killed and one timeout failure is returned.
    """
    with tempfile.TemporaryDirectory() as tmp:
        xml_path = os.path.join(tmp, "results.xml")
        # Use the current interpreter so pytest runs in the same environment.
        # cwd=folder so test files can import sibling modules (e.g. `from cart import ...`).
        # faulthandler_timeout makes pytest print every thread's stack shortly before we kill it,
        # so a timeout still tells us where the code was stuck.
        dump_after = max(1, timeout - 2)
        cmd = [sys.executable, "-m", "pytest", "-q", f"--junitxml={xml_path}",
               "-o", f"faulthandler_timeout={dump_after}"]
        env = None  # None = inherit the current environment
        if read_only:
            cmd += ["-p", "no:cacheprovider"]  # no .pytest_cache
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}  # no __pycache__/*.pyc
        try:
            subprocess.run(cmd, cwd=folder, capture_output=True, text=True, env=env, timeout=timeout)
        except subprocess.TimeoutExpired as err:  # run() has already killed pytest
            stderr = err.stderr.decode(errors="replace") if isinstance(err.stderr, bytes) else err.stderr
            return [_timeout_failure(stderr, folder)]
        if not os.path.exists(xml_path):
            raise RuntimeError(f"pytest produced no report for {folder!r}")
        root = ET.parse(xml_path).getroot()

    failures = []
    for case in root.iter("testcase"):
        # <failure> = assertion failed; <error> = crashed during setup/collection.
        problem = case.find("failure")
        if problem is None:
            problem = case.find("error")
        if problem is None:
            continue
        failures.append({
            "test_name": f"{case.get('classname')}::{case.get('name')}",
            "message": problem.get("message", ""),
            "trace": problem.text or "",
        })
    return failures


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "."
    results = run_tests(target)
    if not results:
        print("All tests passed.")
    for f in results:
        print(f"FAILED {f['test_name']}\n  {f['message']}\n{f['trace']}\n")
