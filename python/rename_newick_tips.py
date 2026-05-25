#!/usr/bin/env python3
import argparse
import re
from pathlib import Path


TIP_PATTERN = re.compile(r"(?<=[(,])([^:(),]+)(?=:)")


def transform_label(label: str, mode: str) -> str:
    if mode == "none":
        return label
    if mode == "strip_last_underscore":
        return label.rsplit("_", 1)[0]
    raise ValueError(f"Unsupported label transform: {mode}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rewrite Newick tip labels for VCF compatibility.")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--mode", required=True, choices=["none", "strip_last_underscore"])
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    text = args.input.read_text()
    seen = set()

    def replace(match: re.Match[str]) -> str:
        label = transform_label(match.group(1), args.mode)
        if label in seen:
            raise ValueError(f"Duplicate transformed label: {label}")
        seen.add(label)
        return label

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(TIP_PATTERN.sub(replace, text))
    print(f"rewrote {len(seen)} Newick tip labels: {args.output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
