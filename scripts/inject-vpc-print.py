#!/usr/bin/env python3
"""Inject $fwrite s1_vpc change logger into BoomFrontend.sv.

Usage:
    python3 scripts/inject-vpc-print.py --gen-collateral-dir <path>
"""

import argparse
import re
import sys
from pathlib import Path

SNIPPET = '''
  // ── s1_vpc $fwrite logger ─────────────────────────────────────────────────
  integer _vpc_fd;
  reg [39:0] _vpc_prev;
  reg [256*8-1:0] _vpc_fname;
  initial begin
    if (!$value$plusargs("vpcfile=%s", _vpc_fname))
      _vpc_fname = "vpc_log.txt";
    _vpc_fd = $fopen(_vpc_fname, "w");
    _vpc_prev = 40'h0;
  end
  always @(posedge clock) begin
    if (s1_vpc !== _vpc_prev) begin
      $fwrite(_vpc_fd, "%0d %010x\\n", $time, s1_vpc);
      _vpc_prev <= s1_vpc;
    end
  end
  final begin
    $fclose(_vpc_fd);
  end
  // ── end s1_vpc logger ─────────────────────────────────────────────────────
'''

MARKER = "_vpc_fd"
PORT_LIST_END = re.compile(r"^\);", re.MULTILINE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gen-collateral-dir", type=Path, required=True)
    args = ap.parse_args()

    target = args.gen_collateral_dir / "BoomFrontend.sv"
    if not target.exists():
        print(f"ERROR: {target} not found", file=sys.stderr)
        sys.exit(1)

    content = target.read_text()
    if MARKER in content:
        print("Already injected, skipping", file=sys.stderr)
        return

    match = PORT_LIST_END.search(content)
    if not match:
        print("ERROR: could not find ); port list end", file=sys.stderr)
        sys.exit(1)

    new_content = content[:match.end()] + SNIPPET + content[match.end():]
    target.write_text(new_content)
    print(f"Injected s1_vpc logger into {target.name}", file=sys.stderr)


if __name__ == "__main__":
    main()
