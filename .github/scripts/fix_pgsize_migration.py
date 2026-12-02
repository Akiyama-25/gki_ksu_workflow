#!/usr/bin/env python3
"""
Backport Android 16 pgsize_migration fixes (KMI-safe) and default-disable
the 4KB page-size migration static branch.

Addresses:
  - AOSP Bug 505115555 & Bug 507355203 (mm/pgsize_migration.c):
    Introduce static __vma_pad_pages() with unsigned long counters, split VMA
    page accounting, and WARN_ON_ONCE(nr_pad > nr_pages) to prevent printk
    lockup / watchdog reboots on 4KB Android 16 systems.
  - AOSP Bug 498369302 (mm/mmap.c or mm/vma.c):
    Clear VM_PAD_MASK on new_vma after vm_area_dup() in copy_vma().
  - 4KB runtime optimization:
    Switch pgsize_migration_enabled default from TRUE to FALSE while preserving
    /sys/kernel/mm/pgsize_migration/enabled and all KMI / MODVERSIONS symbols.

Idempotent across 6.1.138, 6.1.157, 6.1.172+, 6.6, and 6.12 sources.
Run from the kernel source root (common/) or pass the kernel directory path.
"""

import argparse
import os
import re
import sys


def patch_pgsize_migration(kernel_dir: str, default_off: bool = True) -> None:
    pg_file = os.path.join(kernel_dir, "mm/pgsize_migration.c")

    if not os.path.exists(pg_file):
        print("[*] mm/pgsize_migration.c not found, skipping.")
        return

    with open(pg_file, "r", encoding="utf-8") as f:
        src = f.read()

    changed = False

    # 1. Backport Bug 505115555 & Bug 507355203
    if "__vma_pad_pages" not in src:
        if "vma_pad_pages(" not in src:
            print(
                "[!] Unexpected mm/pgsize_migration.c format: vma_pad_pages not found",
                file=sys.stderr,
            )
            sys.exit(1)

        vma_pat = re.compile(
            r"unsigned long vma_pad_pages\(struct vm_area_struct \*vma\)\s*\{.*?\n\}",
            re.DOTALL,
        )
        vma_repl = (
            "static unsigned long __vma_pad_pages(struct vm_area_struct *vma,\n"
            "\t\t\t\t     struct vm_area_struct *new)\n"
            "{\n"
            "\tunsigned long nr_pad;\n"
            "\tunsigned long nr_pages;\n\n"
            "\tif (!is_pgsize_migration_enabled())\n"
            "\t\treturn 0;\n\n"
            "\tnr_pad = (vma->vm_flags & VM_PAD_MASK) >> VM_PAD_SHIFT;\n"
            "\tif (!nr_pad)\n"
            "\t\treturn 0;\n\n"
            "\tnr_pages = vma_pages(vma);\n"
            "\tif (new)\n"
            "\t\tnr_pages += vma_pages(new);\n\n"
            "\tif (WARN_ON_ONCE(nr_pad > nr_pages))\n"
            "\t\treturn 0;\n\n"
            "\treturn nr_pad;\n"
            "}\n\n"
            "unsigned long vma_pad_pages(struct vm_area_struct *vma)\n"
            "{\n"
            "\treturn __vma_pad_pages(vma, NULL);\n"
            "}"
        )
        src, cnt = vma_pat.subn(vma_repl, src, count=1)
        if cnt != 1:
            print(
                "[!] Failed to patch vma_pad_pages() in mm/pgsize_migration.c",
                file=sys.stderr,
            )
            sys.exit(1)
        print("[+] Backported __vma_pad_pages() in mm/pgsize_migration.c")

        split_pat = re.compile(
            r"(split_pad_vma\([^)]*\)\s*\{[^}]*?)vma_pad_pages\(vma\)",
            re.DOTALL,
        )
        src, scnt = split_pat.subn(r"\1__vma_pad_pages(vma, new)", src, count=1)
        if scnt != 1:
            print(
                "[!] Failed to patch split_pad_vma() in mm/pgsize_migration.c",
                file=sys.stderr,
            )
            sys.exit(1)
        print("[+] Patched split_pad_vma() to call __vma_pad_pages(vma, new)")
        changed = True
    else:
        if "WARN_ON(nr_pad > nr_pages)" in src:
            src = src.replace(
                "WARN_ON(nr_pad > nr_pages)",
                "WARN_ON_ONCE(nr_pad > nr_pages)",
            )
            changed = True
            print("[+] Hardened WARN_ON -> WARN_ON_ONCE in existing __vma_pad_pages()")
        else:
            print("[*] __vma_pad_pages() already present in mm/pgsize_migration.c")

    # 2. Default disable static key on 4KB page devices (KMI-safe)
    if default_off:
        key_pat = re.compile(
            r"DEFINE_STATIC_KEY_TRUE\(pgsize_migration_enabled\);\s*"
            r"#define\s+is_pgsize_migration_enabled\(\)[ \t]*"
            r"\(static_branch_likely\(&pgsize_migration_enabled\)\)"
        )
        new_key = (
            "DEFINE_STATIC_KEY_FALSE(pgsize_migration_enabled);\n\n"
            "#define is_pgsize_migration_enabled() \t"
            "(static_branch_unlikely(&pgsize_migration_enabled))"
        )
        new_src, kcnt = key_pat.subn(new_key, src, count=1)
        if kcnt == 1:
            src = new_src
            changed = True
            print("[+] Set pgsize_migration_enabled default to FALSE")
        elif (
            "DEFINE_STATIC_KEY_TRUE(pgsize_migration_enabled)" not in src
            and "DEFINE_STATIC_KEY_FALSE(pgsize_migration_enabled);" in src
        ):
            print("[*] pgsize_migration_enabled already defaults to FALSE")
        else:
            print(
                "[!] Unexpected pgsize_migration_enabled definition in mm/pgsize_migration.c",
                file=sys.stderr,
            )
            sys.exit(1)

    if changed:
        with open(pg_file, "w", encoding="utf-8") as f:
            f.write(src)

    # 3. Backport Bug 498369302 in mm/mmap.c (or mm/vma.c on 6.12+)
    target_rel = None
    msrc = ""
    for rel in ("mm/mmap.c", "mm/vma.c"):
        candidate = os.path.join(kernel_dir, rel)
        if os.path.exists(candidate):
            with open(candidate, "r", encoding="utf-8") as f:
                content = f.read()
            if "copy_vma(" in content:
                target_rel = rel
                msrc = content
                break

    if target_rel is None:
        print(
            "[!] Failed to locate copy_vma() in mm/mmap.c or mm/vma.c",
            file=sys.stderr,
        )
        sys.exit(1)

    if "VM_PAD_MASK" not in msrc:
        clear_stmt = (
            "vm_flags_clear(new_vma, VM_PAD_MASK);"
            if "vm_flags_clear(" in msrc
            else "new_vma->vm_flags &= ~VM_PAD_MASK;"
        )
        copy_pat = re.compile(
            r"(struct vm_area_struct \*copy_vma\b.*?\n([ \t]*)new_vma = vm_area_dup\(vma\);\s*if \(!new_vma\)\s*goto out;)",
            re.DOTALL,
        )
        new_msrc, cnt = copy_pat.subn(
            lambda m: f"{m.group(1)}\n{m.group(2)}{clear_stmt}",
            msrc,
            count=1,
        )
        if cnt != 1:
            print(f"[!] Failed to patch copy_vma() in {target_rel}", file=sys.stderr)
            sys.exit(1)
        with open(os.path.join(kernel_dir, target_rel), "w", encoding="utf-8") as f:
            f.write(new_msrc)
        print(f"[+] Patched copy_vma() in {target_rel} with: {clear_stmt}")
    else:
        print(f"[*] VM_PAD_MASK already handled in {target_rel}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Backport KMI-safe Android 16 pgsize_migration fixes"
    )
    parser.add_argument(
        "kernel_dir",
        nargs="?",
        default=".",
        help="Path to kernel source root (default: current directory)",
    )
    parser.add_argument(
        "--no-default-off",
        action="store_true",
        help="Keep pgsize_migration_enabled default static key state unchanged",
    )
    args = parser.parse_args()
    patch_pgsize_migration(args.kernel_dir, default_off=not args.no_default_off)


if __name__ == "__main__":
    main()
