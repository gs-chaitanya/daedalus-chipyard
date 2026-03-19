#!/usr/bin/env python3
"""
Inject Verilator tracing_off pragmas into generated SystemVerilog for selective
waveform tracing. Only specified modules (and their ancestor modules) are kept
traceable; all others get /* verilator tracing_off */.

Verilator's tracing_off disables tracing for "all future signals declared in
this module, or instances below this module" — so ancestor modules of the trace
targets must also be excluded from tracing_off injection.

Usage:
    python3 scripts/selective-trace.py \\
        --gen-collateral-dir <path-to-gen-collateral> \\
        --trace-modules BoomFrontend

The script auto-detects the ancestor chain from the hierarchy JSON that firtool
generates alongside the Verilog. If the JSON is not found, you can provide the
ancestors explicitly via --ancestors.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import List, Optional, Set

TRACING_OFF = "  /* verilator tracing_off */"

# firtool-generated SV files have exactly one ");" line closing the module port list.
PORT_LIST_END_RE = re.compile(r"^\);", re.MULTILINE)


def log(msg: str) -> None:
    print(f"[selective-trace] {msg}", file=sys.stderr)


def die(msg: str) -> None:
    print(f"[selective-trace] ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def has_pragma(content: str, pragma: str) -> bool:
    """Check if the pragma comment already exists in the file content."""
    return pragma.strip() in content


def inject_after_port_list(filepath: Path, pragma: str) -> bool:
    """Inject a pragma line immediately after the first ');' (port list end).

    Returns True if the pragma was injected (or already present), False if
    the port list end pattern was not found.
    """
    content = filepath.read_text()

    if has_pragma(content, pragma):
        log(f"  {filepath.name}: pragma already present, skipping")
        return True

    match = PORT_LIST_END_RE.search(content)
    if not match:
        return False

    insert_pos = match.end()
    new_content = content[:insert_pos] + "\n" + pragma + "\n" + content[insert_pos:]
    filepath.write_text(new_content)
    return True


def find_sv_files(gen_dir: Path) -> List[Path]:
    """Return all .sv and .v files in gen-collateral, excluding TestDriver.v."""
    files = []
    for ext in ("*.sv", "*.v"):
        files.extend(gen_dir.glob(ext))
    return [f for f in files if f.name != "TestDriver.v"]


def find_ancestors_in_hierarchy(node: dict, target: str, path: Optional[List[str]] = None) -> Optional[List[str]]:
    """Walk the hierarchy JSON tree to find the ancestor chain to a target module."""
    if path is None:
        path = []
    mod_name = node.get("module_name", node.get("instance_name", ""))
    current_path = path + [mod_name]
    if mod_name == target:
        return current_path
    for child in node.get("instances", []):
        result = find_ancestors_in_hierarchy(child, target, current_path)
        if result:
            return result
    return None


def find_hierarchy_json(gen_dir: Path) -> Optional[Path]:
    """Find the top_module_hierarchy.json in the parent of gen-collateral."""
    build_dir = gen_dir.parent
    candidates = [
        build_dir / "top_module_hierarchy.json",
        build_dir / "model_module_hierarchy.json",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def resolve_ancestors(gen_dir: Path, trace_modules: List[str], explicit_ancestors: Optional[List[str]]) -> Set[str]:
    """Determine the full set of module names to exclude from tracing_off.

    This includes the trace modules themselves plus all their ancestors in the
    hierarchy. Ancestor modules must not have tracing_off because Verilator
    propagates tracing_off to child instances.

    TestHarness is always excluded — it wraps ChipTop but is not in the
    hierarchy JSON (which starts at the DUT root).
    """
    exclude_set: Set[str] = set(trace_modules)
    # TestHarness wraps ChipTop and is always above the DUT hierarchy.
    # The hierarchy JSON starts at ChipTop, so TestHarness must be
    # explicitly excluded to prevent cascading tracing_off.
    exclude_set.add("TestHarness")

    if explicit_ancestors:
        exclude_set.update(explicit_ancestors)
        log(f"Using explicit ancestors: {', '.join(explicit_ancestors)}")
        return exclude_set

    # Auto-detect from hierarchy JSON
    hier_json = find_hierarchy_json(gen_dir)
    if not hier_json:
        die(
            "Could not find hierarchy JSON (top_module_hierarchy.json) in build dir.\n"
            "  Provide ancestors explicitly via --ancestors, e.g.:\n"
            "  --ancestors ChipTop DigitalTop TilePRCIDomain BoomTile"
        )

    log(f"Reading hierarchy from {hier_json.name}")
    hierarchy = json.load(open(hier_json))

    for mod_name in trace_modules:
        chain = find_ancestors_in_hierarchy(hierarchy, mod_name)
        if chain:
            # chain includes the target itself; ancestors are all but the last
            ancestors = chain[:-1]
            log(f"Ancestor chain for {mod_name}: {' -> '.join(chain)}")
            exclude_set.update(ancestors)
        else:
            die(f"Module {mod_name} not found in hierarchy JSON")

    return exclude_set


def run(gen_dir: Path, trace_modules: List[str], exclude_set: Set[str]) -> None:
    """Inject tracing_off into all modules not in the exclude set."""
    sv_files = find_sv_files(gen_dir)
    off_count = 0
    skip_count = 0

    for filepath in sv_files:
        mod_name = filepath.stem
        if mod_name in exclude_set:
            skip_count += 1
            continue
        if inject_after_port_list(filepath, TRACING_OFF):
            off_count += 1

    log(f"Injected tracing_off in {off_count} files, skipped {skip_count} (trace targets + ancestors)")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inject Verilator tracing pragmas for selective FST tracing"
    )
    parser.add_argument(
        "--gen-collateral-dir",
        type=Path,
        required=True,
        help="Path to gen-collateral directory with generated .sv files",
    )
    parser.add_argument(
        "--trace-modules",
        nargs="+",
        default=["BoomFrontend"],
        help="Module names to keep traced (default: BoomFrontend)",
    )
    parser.add_argument(
        "--ancestors",
        nargs="+",
        default=None,
        help="Explicit ancestor module names to exclude from tracing_off "
             "(auto-detected from hierarchy JSON if omitted)",
    )
    args = parser.parse_args()

    gen_dir = args.gen_collateral_dir.resolve()
    if not gen_dir.is_dir():
        die(f"Not a directory: {gen_dir}")

    trace_modules = args.trace_modules
    log(f"Target modules: {', '.join(trace_modules)}")

    exclude_set = resolve_ancestors(gen_dir, trace_modules, args.ancestors)
    log(f"Exclude set ({len(exclude_set)} modules): {', '.join(sorted(exclude_set))}")

    run(gen_dir, trace_modules, exclude_set)

    log(f"Done: {len(trace_modules)} module(s) will be traced, rest of hierarchy excluded")


if __name__ == "__main__":
    main()
