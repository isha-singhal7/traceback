"""Run pytest on a folder and return the failing tests as structured dicts."""
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


def run_tests(folder):
    """Run pytest on `folder`; return [{test_name, message, trace}] for each failing test."""
    with tempfile.TemporaryDirectory() as tmp:
        xml_path = os.path.join(tmp, "results.xml")
        # Use the current interpreter so pytest runs in the same environment.
        # cwd=folder so test files can import sibling modules (e.g. `from cart import ...`).
        subprocess.run(
            [sys.executable, "-m", "pytest", "-q", f"--junitxml={xml_path}"],
            cwd=folder,
            capture_output=True,
            text=True,
        )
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
