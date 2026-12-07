"""Run fix_repo on every project in benchmark/bugs/ and record how it did.

Usage: python -m benchmark.run_bench
"""
import json
import os

from tbagent.loop import fix_repo

HERE = os.path.dirname(os.path.abspath(__file__))
BUGS_DIR = os.path.join(HERE, "bugs")
RESULTS_PATH = os.path.join(HERE, "results.json")
FIELDS = ["attempts", "seconds", "input_tokens", "output_tokens", "root_cause", "file"]

# The file the real bug lives in. Passing tests isn't enough: a fix in the wrong file
# (e.g. working around b.py's bug inside a.py) doesn't count as fixed.
EXPECTED_FILES = {
    "crash_keyerror": "users.py",
    "edge_case_empty": "average.py",
    "infinite_loop": "search.py",
    "off_by_one": "stats.py",
    "two_level_import": "b.py",
    "wrong_type": "bill.py",
}


def run_one(name):
    """fix_repo on one bug folder, reduced to the fields we log. A crash is recorded, not raised."""
    print(f"Running {name}...", flush=True)
    try:
        r = fix_repo(os.path.join(BUGS_DIR, name))
    except Exception as err:  # e.g. API/network error: keep going with the other bugs
        return {"name": name, "fixed": False, "tests_pass": False, "correct_file": False,
                "attempts": 0, "seconds": 0.0, "input_tokens": 0, "output_tokens": 0,
                "root_cause": None, "file": None, "error": f"{type(err).__name__}: {err}"}
    correct_file = r["file"] == EXPECTED_FILES.get(name)  # a bug missing from the dict never matches
    return {"name": name, "fixed": r["fixed"] and correct_file, "tests_pass": r["fixed"],
            "correct_file": correct_file, **{k: r[k] for k in FIELDS}}


def print_table(rows):
    yes_no = lambda v: "yes" if v else "NO"
    print(f"\n{'bug':<18} {'fixed':<6} {'tests':<6} {'correct_file':<20} "
          f"{'tries':>5} {'secs':>6} {'tokens':>7}  root cause")
    print("-" * 110)
    for r in rows:
        tokens = r["input_tokens"] + r["output_tokens"]
        # e.g. "yes (users.py)" or "NO (a.py≠b.py)"
        expected = EXPECTED_FILES.get(r["name"])
        shown = r["file"] if r["correct_file"] else f"{r['file']}≠{expected}"
        file_col = f"{yes_no(r['correct_file'])} ({shown})"
        note = r.get("error") or r["root_cause"] or ""
        if len(note) > 40:
            note = note[:37] + "..."
        print(f"{r['name']:<18} {yes_no(r['fixed']):<6} {yes_no(r['tests_pass']):<6} {file_col:<20} "
              f"{r['attempts']:>5} {r['seconds']:>6.1f} {tokens:>7}  {note}")


def main():
    names = sorted(d for d in os.listdir(BUGS_DIR) if os.path.isdir(os.path.join(BUGS_DIR, d)))
    rows = [run_one(name) for name in names]

    with open(RESULTS_PATH, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=2)

    print_table(rows)
    n = len(rows)
    fixed = sum(r["fixed"] for r in rows)
    total_tokens = sum(r["input_tokens"] + r["output_tokens"] for r in rows)
    tests_pass = sum(r["tests_pass"] for r in rows)
    print(f"\nFixed {fixed}/{n} (tests pass {tests_pass}/{n}) | avg attempts {sum(r['attempts'] for r in rows) / n:.1f} | "
          f"avg seconds {sum(r['seconds'] for r in rows) / n:.1f} | total tokens {total_tokens}")
    print(f"Saved {RESULTS_PATH}")


if __name__ == "__main__":
    main()
