"""Collect the source files named in a failing test's stack trace, plus their local imports."""
import os
import re
import sys

from tbagent.runner import run_tests

# Matches "some/path/name.py:123" anywhere in the trace.
FILE_LINE = re.compile(r"([\w./\\-]+\.py):\d+")
IMPORT_DEPTH = 2  # trace file -> its imports -> their imports
# Matches "from x.y import ..." (group 1) or "import x.y, z as w" (group 2), one per line.
# A regex rather than ast so files with syntax errors (often the bug itself) still work.
IMPORT =re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))", re.MULTILINE)


def _add(path, root, files):
    """Read path into files if it is a real file inside root. Return True if it qualified."""
    full = os.path.realpath(path)
    # Skip anything outside root (pytest internals, site-packages, ../ escapes).
    if os.path.commonpath([root, full]) != root or not os.path.isfile(full):
        return False
    rel = os.path.relpath(full, root)
    if rel not in files:
        with open(full, encoding="utf-8") as fh:
            files[rel] = fh.read()
    return True


def _imported_modules(source):
    """Yield dotted module names from a file's import lines, e.g. 'cart' or 'pkg.mod'."""
    for from_mod, import_list in IMPORT.findall(source):
        if from_mod:
            yield from_mod
        else:
            # "import a, b.c as d" -> "a", "b.c"
            for part in import_list.split(","):
                if part.strip():
                    yield part.split()[0]


def get_context(failure, folder):
    """Return {path_relative_to_folder: contents} for trace files in folder and their local imports."""
    root = os.path.realpath(folder)
    files = {}
    # 1. Files named in the trace. Relative paths are relative to folder (pytest
    #    ran with cwd=folder); os.path.join leaves absolute paths unchanged.
    for match in FILE_LINE.finditer(failure["trace"]):
        _add(os.path.join(root, match.group(1)), root, files)

    # 2. Follow imports IMPORT_DEPTH levels out. Each level scans only the files the previous
    #    level added (the "frontier"), so nothing is scanned twice and depth stays bounded.
    frontier = list(files)
    for _ in range(IMPORT_DEPTH):
        before = set(files)
        for rel in frontier:
            here = os.path.dirname(os.path.join(root, rel))
            for module in _imported_modules(files[rel]):
                # "from .x import y" -> "x"; good enough since we search next to the importer first.
                mod_path = module.lstrip(".").replace(".", os.sep) + ".py"
                # Look next to the importing file first (pytest puts the test dir on sys.path),
                # then at folder root; take the first hit so one import adds at most one file.
                for base in (here, root):
                    if _add(os.path.join(base, mod_path), root, files):
                        break
        frontier = [rel for rel in files if rel not in before]  # only the newly added files
    return files


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "."
    failures = run_tests(target)
    if not failures:
        print("All tests passed; no context to collect.")
    else:
        print(f"Files for {failures[0]['test_name']}:")
        for name in get_context(failures[0], target):
            print(f"  {name}")
