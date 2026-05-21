#!/usr/bin/env python3
"""
disk_cleanup.py — Interactive disk cleanup utility
Scan for large, old, temporary, or duplicate files and manage them.
"""

import os
import sys
import time
import shutil
import hashlib
import argparse
from datetime import datetime, timedelta
from collections import defaultdict


# ── Terminal colours ──────────────────────────────────────────────────────────
class C:
    RESET  = "\033[0m"
    BOLD   = "\033[1m"
    DIM    = "\033[2m"
    RED    = "\033[91m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    CYAN   = "\033[96m"
    WHITE  = "\033[97m"
    BG_RED = "\033[41m"

def coloured(text, *codes):
    return "".join(codes) + text + C.RESET

def fmt_size(n_bytes):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n_bytes) < 1024:
            return f"{n_bytes:.1f} {unit}"
        n_bytes /= 1024
    return f"{n_bytes:.1f} PB"

def fmt_age(mtime):
    age = datetime.now() - datetime.fromtimestamp(mtime)
    if age.days >= 365:
        return f"{age.days // 365}y {(age.days % 365) // 30}mo"
    if age.days >= 30:
        return f"{age.days // 30}mo {age.days % 30}d"
    return f"{age.days}d"

def bar(label, value, width=60):
    filled = int(width * value)
    b = "█" * filled + "░" * (width - filled)
    return f"  {label:<16} [{coloured(b, C.CYAN)}] {value:.0%}"


# ── Banner ────────────────────────────────────────────────────────────────────
BANNER = f"""
{C.CYAN}{C.BOLD}
  ██████╗ ██╗███████╗██╗  ██╗     ██████╗██╗     ███████╗ █████╗ ███╗   ██╗
  ██╔══██╗██║██╔════╝██║ ██╔╝    ██╔════╝██║     ██╔════╝██╔══██╗████╗  ██║
  ██║  ██║██║███████╗█████╔╝     ██║     ██║     █████╗  ███████║██╔██╗ ██║
  ██║  ██║██║╚════██║██╔═██╗     ██║     ██║     ██╔══╝  ██╔══██║██║╚██╗██║
  ██████╔╝██║███████║██║  ██╗    ╚██████╗███████╗███████╗██║  ██║██║ ╚████║
  ╚═════╝ ╚═╝╚══════╝╚═╝  ╚═╝    ╚═════╝╚══════╝╚══════╝╚═╝  ╚═╝╚═╝  ╚═══╝
{C.RESET}{C.DIM}  Interactive Disk Cleanup Utility{C.RESET}
"""


# ── Helpers ───────────────────────────────────────────────────────────────────
def walk_files(root):
    """Yield (path, stat) for every accessible file under root."""
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        # Skip hidden dirs (optional – remove if you want them)
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            path = os.path.join(dirpath, name)
            try:
                st = os.stat(path)
                yield path, st
            except (PermissionError, FileNotFoundError, OSError):
                continue

def confirm(prompt):
    ans = input(f"\n  {coloured(prompt, C.YELLOW)} [y/N] ").strip().lower()
    return ans in ("y", "yes")

def choose_action(files, action_label="files"):
    """Ask the user what to do with a list of files; return chosen files."""
    if not files:
        print(coloured("  No files found.", C.DIM))
        return

    print(f"\n  {coloured('What would you like to do?', C.BOLD)}")
    options = [
        ("1", "Delete all"),
        ("2", "Move to a folder"),
        ("3", "Show details and pick individually"),
        ("4", "Do nothing – go back"),
    ]
    for key, label in options:
        print(f"    {coloured(key, C.CYAN)}  {label}")

    choice = input("\n  Choice: ").strip()

    if choice == "1":
        _delete_files(files)
    elif choice == "2":
        dest = input("  Destination folder: ").strip()
        _move_files(files, dest)
    elif choice == "3":
        _pick_individually(files)
    else:
        print(coloured("  Skipped.", C.DIM))

def _delete_files(files):
    if not confirm(f"Permanently delete {len(files)} file(s)?"):
        print(coloured("  Aborted.", C.DIM))
        return
    freed = 0
    errors = 0
    for path, st in files:
        try:
            os.remove(path)
            freed += st.st_size
            print(f"  {coloured('✓', C.GREEN)} {path}")
        except Exception as e:
            print(f"  {coloured('✗', C.RED)} {path}  ({e})")
            errors += 1
    print(f"\n  {coloured('Done.', C.GREEN)} Freed {fmt_size(freed)}"
          + (f"  ({errors} error(s))" if errors else ""))

def _move_files(files, dest):
    try:
        os.makedirs(dest, exist_ok=True)
    except Exception as e:
        print(coloured(f"  Cannot create destination: {e}", C.RED))
        return
    moved = 0
    errors = 0
    for path, _ in files:
        target = os.path.join(dest, os.path.basename(path))
        # Avoid name collision
        counter = 1
        base, ext = os.path.splitext(target)
        while os.path.exists(target):
            target = f"{base}_{counter}{ext}"
            counter += 1
        try:
            shutil.move(path, target)
            moved += 1
            print(f"  {coloured('→', C.CYAN)} {path}")
        except Exception as e:
            print(f"  {coloured('✗', C.RED)} {path}  ({e})")
            errors += 1
    print(f"\n  {coloured('Done.', C.GREEN)} Moved {moved} file(s) to {dest}"
          + (f"  ({errors} error(s))" if errors else ""))

def _pick_individually(files):
    to_process = []
    for i, (path, st) in enumerate(files, 1):
        size_str = fmt_size(st.st_size)
        age_str  = fmt_age(st.st_mtime)
        print(f"\n  [{i}/{len(files)}] {coloured(path, C.WHITE)}")
        print(f"         Size: {coloured(size_str, C.YELLOW)}   Age: {age_str}")
        ans = input("  Action  [d=delete, m=move, s=skip, q=quit] ").strip().lower()
        if ans == "d":
            to_process.append(("delete", path, st))
        elif ans == "m":
            dest = input("  Move to: ").strip()
            to_process.append(("move", path, st, dest))
        elif ans == "q":
            break

    # Execute
    freed = 0
    for item in to_process:
        action = item[0]
        path   = item[1]
        st     = item[2]
        if action == "delete":
            try:
                os.remove(path)
                freed += st.st_size
                print(f"  {coloured('✓ deleted', C.GREEN)} {path}")
            except Exception as e:
                print(f"  {coloured('✗', C.RED)} {e}")
        elif action == "move":
            dest = item[3]
            try:
                os.makedirs(dest, exist_ok=True)
                shutil.move(path, dest)
                print(f"  {coloured('→ moved', C.CYAN)} {path}")
            except Exception as e:
                print(f"  {coloured('✗', C.RED)} {e}")
    if freed:
        print(f"\n  Freed {fmt_size(freed)}")


# ── Scanners ──────────────────────────────────────────────────────────────────
TEMP_EXTS = {
    ".tmp", ".temp", ".bak", ".swp", ".swo", ".log", ".cache",
    ".DS_Store", ".pyc", ".pyo", ".class", ".o", ".obj", ".dSYM",
    ".thumbs", ".Thumbs.db", "~",
}
TEMP_NAMES = {
    ".DS_Store", "Thumbs.db", "desktop.ini", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".tox",
}


def scan_large(root, min_mb):
    """Return files larger than min_mb MB, sorted biggest first."""
    min_bytes = min_mb * 1024 * 1024
    found = []
    print(coloured(f"\n  Scanning {root} …", C.DIM), end="", flush=True)
    for path, st in walk_files(root):
        if st.st_size >= min_bytes:
            found.append((path, st))
    found.sort(key=lambda x: x[1].st_size, reverse=True)
    print(f"\r  {coloured('✓', C.GREEN)} Scan complete.        ")
    return found


def scan_old(root, min_days):
    """Return files not modified in at least min_days days, oldest first."""
    cutoff = time.time() - min_days * 86400
    found = []
    print(coloured(f"\n  Scanning {root} …", C.DIM), end="", flush=True)
    for path, st in walk_files(root):
        if st.st_mtime < cutoff:
            found.append((path, st))
    found.sort(key=lambda x: x[1].st_mtime)
    print(f"\r  {coloured('✓', C.GREEN)} Scan complete.        ")
    return found


def scan_temp(root):
    """Return files that look like temporaries / caches."""
    found = []
    print(coloured(f"\n  Scanning {root} …", C.DIM), end="", flush=True)
    for path, st in walk_files(root):
        name = os.path.basename(path)
        _, ext = os.path.splitext(name.lower())
        if ext in TEMP_EXTS or name in TEMP_NAMES:
            found.append((path, st))
    found.sort(key=lambda x: x[1].st_size, reverse=True)
    print(f"\r  {coloured('✓', C.GREEN)} Scan complete.        ")
    return found


def _file_hash(path, block=65536):
    h = hashlib.sha1()
    try:
        with open(path, "rb") as f:
            while chunk := f.read(block):
                h.update(chunk)
        return h.hexdigest()
    except (PermissionError, OSError):
        return None


def scan_duplicates(root):
    """
    Return a list of duplicate groups.
    Each group is a list of (path, stat) with identical content.
    Only files of identical size are hashed.
    """
    # Group by size first (fast pre-filter)
    by_size = defaultdict(list)
    print(coloured(f"\n  Scanning {root} …", C.DIM), end="", flush=True)
    for path, st in walk_files(root):
        if st.st_size > 0:
            by_size[st.st_size].append((path, st))

    groups = []
    candidates = [(k, v) for k, v in by_size.items() if len(v) > 1]
    total = sum(len(v) for _, v in candidates)
    done  = 0

    for _, items in candidates:
        by_hash = defaultdict(list)
        for path, st in items:
            h = _file_hash(path)
            if h:
                by_hash[h].append((path, st))
            done += 1
            if done % 20 == 0:
                print(f"\r  Hashing … {done}/{total}   ", end="", flush=True)
        for dupes in by_hash.values():
            if len(dupes) > 1:
                groups.append(dupes)

    groups.sort(key=lambda g: g[0][1].st_size * len(g), reverse=True)
    print(f"\r  {coloured('✓', C.GREEN)} Scan complete.        ")
    return groups


# ── Result display helpers ────────────────────────────────────────────────────
def _header(title, n, total_size):
    line = "─" * 64
    print(f"\n  {coloured(line, C.DIM)}")
    print(f"  {coloured(title, C.BOLD)}  "
          f"{coloured(str(n), C.CYAN)} file(s)  "
          f"total {coloured(fmt_size(total_size), C.YELLOW)}")
    print(f"  {coloured(line, C.DIM)}")

def display_large(files, limit=20):
    total = sum(st.st_size for _, st in files)
    _header("Large Files", len(files), total)
    for path, st in files[:limit]:
        size = fmt_size(st.st_size)
        print(f"  {coloured(size.rjust(9), C.YELLOW)}  {path}")
    if len(files) > limit:
        print(coloured(f"  … and {len(files) - limit} more", C.DIM))

def display_old(files, limit=20):
    total = sum(st.st_size for _, st in files)
    _header("Old Files", len(files), total)
    for path, st in files[:limit]:
        age = fmt_age(st.st_mtime)
        print(f"  {coloured(age.rjust(10), C.YELLOW)}  {path}")
    if len(files) > limit:
        print(coloured(f"  … and {len(files) - limit} more", C.DIM))

def display_temp(files, limit=20):
    total = sum(st.st_size for _, st in files)
    _header("Temporary / Cache Files", len(files), total)
    for path, st in files[:limit]:
        size = fmt_size(st.st_size)
        print(f"  {coloured(size.rjust(9), C.YELLOW)}  {path}")
    if len(files) > limit:
        print(coloured(f"  … and {len(files) - limit} more", C.DIM))

def display_duplicates(groups, limit=10):
    total_waste = sum(st.st_size * (len(g) - 1) for g in groups for _, st in [g[0]])
    print(f"\n  {coloured('─' * 64, C.DIM)}")
    print(f"  {coloured('Duplicate Groups', C.BOLD)}  "
          f"{coloured(str(len(groups)), C.CYAN)} group(s)  "
          f"potential savings {coloured(fmt_size(total_waste), C.YELLOW)}")
    print(f"  {coloured('─' * 64, C.DIM)}")
    for i, group in enumerate(groups[:limit], 1):
        size = fmt_size(group[0][1].st_size)
        print(f"\n  {coloured(f'Group {i}', C.CYAN)}  "
              f"({len(group)} copies, {size} each)")
        for path, _ in group:
            print(f"    {path}")
    if len(groups) > limit:
        print(coloured(f"\n  … and {len(groups) - limit} more groups", C.DIM))


# ── Duplicate action helper ───────────────────────────────────────────────────
def handle_duplicates(groups):
    if not groups:
        print(coloured("  No duplicates found.", C.DIM))
        return

    print(f"\n  {coloured('What would you like to do?', C.BOLD)}")
    options = [
        ("1", "Auto-delete duplicates (keep oldest in each group)"),
        ("2", "Auto-delete duplicates (keep newest in each group)"),
        ("3", "Move duplicates to a folder"),
        ("4", "Pick individually"),
        ("5", "Do nothing – go back"),
    ]
    for key, label in options:
        print(f"    {coloured(key, C.CYAN)}  {label}")

    choice = input("\n  Choice: ").strip()
    if choice in ("1", "2"):
        keepers = []
        dupes   = []
        for group in groups:
            sorted_group = sorted(group, key=lambda x: x[1].st_mtime,
                                  reverse=(choice == "2"))
            keepers.append(sorted_group[0][0])
            dupes.extend(sorted_group[1:])
        print(f"\n  Will keep 1 copy per group, delete {len(dupes)} duplicate(s).")
        for path, _ in dupes[:10]:
            print(f"  {coloured('×', C.RED)} {path}")
        if len(dupes) > 10:
            print(coloured(f"  … and {len(dupes) - 10} more", C.DIM))
        _delete_files(dupes)

    elif choice == "3":
        dest = input("  Destination folder: ").strip()
        all_dupes = [item for g in groups for item in g[1:]]
        _move_files(all_dupes, dest)

    elif choice == "4":
        for i, group in enumerate(groups, 1):
            print(f"\n  {coloured(f'Group {i}/{len(groups)}', C.CYAN)}  "
                  f"({fmt_size(group[0][1].st_size)} each)")
            for j, (path, st) in enumerate(group):
                age = fmt_age(st.st_mtime)
                marker = coloured("  [keep]", C.GREEN) if j == 0 else ""
                print(f"    {j}  {path}  {coloured(age, C.DIM)}{marker}")
            ans = input(
                "  Keep which? (number, or 'a'=keep all, 'd'=delete all but first, 'q'=quit): "
            ).strip().lower()
            if ans == "q":
                break
            if ans == "d":
                _delete_files(group[1:])
            elif ans.isdigit():
                keep_idx = int(ans)
                to_del = [item for j, item in enumerate(group) if j != keep_idx]
                _delete_files(to_del)
    else:
        print(coloured("  Skipped.", C.DIM))


# ── Main menu ─────────────────────────────────────────────────────────────────
def get_scan_root():
    default = os.path.expanduser("~")
    raw = input(f"\n  Directory to scan [{default}]: ").strip()
    root = os.path.expanduser(raw) if raw else default
    if not os.path.isdir(root):
        print(coloured(f"  '{root}' is not a directory.", C.RED))
        return None
    return root


def menu_large():
    root = get_scan_root()
    if not root:
        return
    raw = input("  Minimum file size in MB [100]: ").strip()
    min_mb = float(raw) if raw else 100.0
    files = scan_large(root, min_mb)
    if not files:
        print(coloured("  No files found above that threshold.", C.DIM))
        return
    display_large(files)
    choose_action(files, "large files")


def menu_old():
    root = get_scan_root()
    if not root:
        return
    raw = input("  Files not modified in how many days? [365]: ").strip()
    days = int(raw) if raw else 365
    files = scan_old(root, days)
    if not files:
        print(coloured("  No files found older than that threshold.", C.DIM))
        return
    display_old(files)
    choose_action(files, "old files")


def menu_temp():
    root = get_scan_root()
    if not root:
        return
    files = scan_temp(root)
    if not files:
        print(coloured("  No temporary files found.", C.DIM))
        return
    display_temp(files)
    choose_action(files, "temp files")


def menu_duplicates():
    root = get_scan_root()
    if not root:
        return
    groups = scan_duplicates(root)
    if not groups:
        print(coloured("  No duplicate files found.", C.DIM))
        return
    display_duplicates(groups)
    handle_duplicates(groups)


def main():
    parser = argparse.ArgumentParser(description="Interactive disk cleanup utility")
    parser.add_argument("directory", nargs="?", help="Default directory to scan")
    args = parser.parse_args()

    if args.directory:
        os.environ["_DEFAULT_SCAN_DIR"] = args.directory

    print(BANNER)

    menu_items = [
        ("1", "🔍  Scan for large files",         menu_large),
        ("2", "🕰️   Scan for old files",            menu_old),
        ("3", "🗑️   Scan for temporary / cache files", menu_temp),
        ("4", "♊  Scan for duplicate files",      menu_duplicates),
        ("5", "🚪  Quit",                          None),
    ]

    while True:
        print(f"\n  {coloured('─' * 50, C.DIM)}")
        print(f"  {coloured('Main Menu', C.BOLD)}")
        print(f"  {coloured('─' * 50, C.DIM)}")
        for key, label, _ in menu_items:
            print(f"    {coloured(key, C.CYAN)}  {label}")
        print()

        choice = input("  Select an option: ").strip()

        matched = False
        for key, _, fn in menu_items:
            if choice == key:
                matched = True
                if fn is None:
                    print(coloured("\n  Goodbye!\n", C.GREEN))
                    sys.exit(0)
                fn()
                break

        if not matched:
            print(coloured("  Invalid choice, try again.", C.RED))


if __name__ == "__main__":
    main()
