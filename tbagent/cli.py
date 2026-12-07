"""Command line: python -m tbagent.cli run <folder> [--max-attempts N]"""
import argparse

from tbagent.loop import fix_repo


def main():
    parser = argparse.ArgumentParser(prog="tbagent", description="Fix failing pytest tests with Claude.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="find failing tests in a folder and try to fix them")
    run.add_argument("folder")
    run.add_argument("--max-attempts", type=int, default=3)
    args = parser.parse_args()

    r = fix_repo(args.folder, max_attempts=args.max_attempts)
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


if __name__ == "__main__":
    main()
