"""Make a throwaway copy of a repo and apply an LLM fix to it, with validation."""
import os
import shutil
import tempfile


def make_copy(folder):
    """Copy folder into a new temp dir (skipping venv, caches, .git) and return the copy's path."""
    copy_path = tempfile.mkdtemp(prefix="tbagent_")
    shutil.copytree(folder, copy_path, dirs_exist_ok=True,  # mkdtemp already created the dir
                    ignore=shutil.ignore_patterns("venv", "__pycache__", ".git", ".pytest_cache"))
    return copy_path


def apply_fix(copy_path, fix, allowed_files):
    """Write fix["new_code"] into fix["file"] inside copy_path; return the file's original contents.

    Raises ValueError if the file wasn't one we sent, is a test file, or escapes copy_path.
    """
    name = fix["file"]
    if name not in allowed_files:
        raise ValueError(f"{name!r} was not one of the files sent: {sorted(allowed_files)}")
    if os.path.basename(name).startswith("test_"):
        raise ValueError(f"{name!r} is a test file; tests must not be edited")
    root = os.path.realpath(copy_path)
    target = os.path.realpath(os.path.join(root, name))  # realpath resolves ../ and symlinks
    if os.path.commonpath([root, target]) != root:
        raise ValueError(f"{name!r} resolves outside the copy")

    with open(target, encoding="utf-8") as fh:
        original = fh.read()
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(fix["new_code"])
    return original
