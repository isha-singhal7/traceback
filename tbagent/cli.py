"""Command line: python -m tbagent.cli run <folder> [--max-attempts N] [--learn]"""
import argparse
import os

from tbagent.hints import ask_tutor, fix_diff, make_hints, tutor_context
from tbagent.loop import fix_repo
from tbagent.runner import run_tests
from tbagent.techniques import TECHNIQUES


def print_summary(r):
    if r["fixed"] and r["attempts"] == 0:
        print("All tests already pass. Nothing to fix.")
        return
    status = "FIXED" if r["fixed"] else "NOT FIXED"
    print(f"{status} after {r['attempts']} attempt(s)")
    print(f"  Root cause: {r['root_cause']}")
    print(f"  File:       {r['file']}")
    print(f"  Time:       {r['seconds']:.1f}s")
    print(f"  Tokens:     {r['input_tokens']} in / {r['output_tokens']} out")
    print(f"  Copy:       {r['copy_path']}")


def print_learn_summary(shown, revealed, passed):
    """End-of-session recap. passed is True, False, or None (never checked)."""
    checked = {True: "yes", False: "not yet", None: "not checked"}[passed]
    print("\nSession summary")
    print(f"  Hints used:      {shown} of 3")
    print(f"  Fix revealed:    {'yes' if revealed else 'no'}")
    print(f"  Your fix passed: {checked}")
    print("  Traceback did not modify your files.")


def check_student_fix(folder):
    """Run the tests on the student's real folder without writing anything. Return True if all pass."""
    failures = run_tests(folder, read_only=True)
    if not failures:
        print("✅ All tests pass, you fixed it!")
        return True
    for f in failures:
        print(f"❌ {f['test_name']}: {f['message']}")
    return False


def learn(r, folder):
    """Interactive hint menu. Only ever runs on a fix that made the tests pass.

    Learn mode never writes to folder: the fix lives in a temp copy, and [c] runs pytest read-only.
    """
    if r["fixed"] and r["attempts"] == 0:
        print("All tests already pass. Nothing to learn from here.")
        return
    if not r["fixed"]:
        print("Couldn't verify a fix, so no hints")
        return
    try:
        hints = make_hints(r["failure"], r["files"], r)
    except RuntimeError as err:
        print(f"Couldn't generate hints: {err}")
        return
    context = tutor_context(r["failure"], r["files"], r)
    history = []  # (question, answer) pairs for ask_tutor
    shown, revealed, passed = 1, False, None

    print(f"Failing test: {r['failure']['test_name']}\n")
    print(f"Hint 1: {hints[0]['hint']}")
    while True:
        options = []
        if shown < 3 and not revealed:
            options.append("[n] next hint")
        options += ["[e] explain this technique", "[a] ask a question", "[c] check my fix"]
        if not revealed:
            options.append("[r] reveal fix")
        options.append("[q] quit")
        print("\n" + "  ".join(options))
        try:
            choice = input("> ").strip().lower()
        except EOFError:  # Ctrl-D or end of piped input
            break
        current = hints[shown - 1]
        if choice == "n" and shown < 3 and not revealed:
            shown += 1
            print(f"Hint {shown}: {hints[shown - 1]['hint']}")
        elif choice == "e":
            print(f"{current['technique']}: {TECHNIQUES[current['technique']]}")
        elif choice == "a":
            try:
                question = input("Your question: ").strip()
            except EOFError:
                break
            if question:
                answer = ask_tutor(question, context, history, hints[:shown])
                history.append((question, answer))
                print(answer)
        elif choice == "c":
            passed = check_student_fix(folder)
            if passed:
                break
        elif choice == "r" and not revealed:
            revealed = True
            print(fix_diff(r, context_lines=0))  # only the changed lines
            path = os.path.join(folder, r["file"])
            print(f"\nYour file {path} has NOT been changed. "
                  "Try making the fix yourself, then press [c] to check it.")
        elif choice == "q":
            break
        else:
            print("Please pick one of the options.")
    print_learn_summary(shown, revealed, passed)


def main():
    parser = argparse.ArgumentParser(prog="tbagent", description="Fix failing pytest tests with Claude.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="find failing tests in a folder and try to fix them")
    run.add_argument("folder")
    run.add_argument("--max-attempts", type=int, default=3)
    run.add_argument("--learn", action="store_true", help="get hints instead of the answer")
    args = parser.parse_args()

    if args.learn:
        print("Traceback works on a copy. Your files won't be changed.")
        print("Looking for the bug...")  # the fix itself stays hidden until you press r
        learn(fix_repo(args.folder, max_attempts=args.max_attempts), args.folder)
    else:
        print_summary(fix_repo(args.folder, max_attempts=args.max_attempts))


if __name__ == "__main__":
    main()
