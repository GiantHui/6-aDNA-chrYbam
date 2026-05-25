#!/usr/bin/env python3
import argparse
import gzip
import re
from pathlib import Path
from typing import TextIO


TIP_PATTERN = re.compile(r"(?<=[(,])([^:(),]+)(?=:)")


def open_text(path: Path) -> TextIO:
    if path.suffix == ".gz":
        return gzip.open(path, "rt", errors="replace")
    return path.open(errors="replace")


def tree_label_map(tree_file: Path) -> dict[str, str]:
    labels = TIP_PATTERN.findall(tree_file.read_text())
    mapping = {}
    for label in labels:
        short = label.rsplit("_", 1)[0]
        if short in mapping:
            raise ValueError(f"Duplicate stripped tree label: {short}")
        mapping[short] = label
    return mapping


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rename VCF samples to exact Newick tip labels.")
    parser.add_argument("--tree", required=True, type=Path)
    parser.add_argument("--vcf", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    mapping = tree_label_map(args.tree)
    renamed = 0
    args.output.parent.mkdir(parents=True, exist_ok=True)

    with open_text(args.vcf) as inp, args.output.open("w") as out:
        for line in inp:
            if line.startswith("#CHROM"):
                fields = line.rstrip("\n").split("\t")
                samples = fields[9:]
                missing = [sample for sample in samples if sample not in mapping]
                if missing:
                    preview = ", ".join(missing[:10])
                    raise ValueError(f"{len(missing)} VCF samples are absent from the tree-label map: {preview}")
                fields[9:] = [mapping[sample] for sample in samples]
                renamed = len(samples)
                out.write("\t".join(fields) + "\n")
            else:
                out.write(line)

    if renamed != len(mapping):
        raise ValueError(f"Renamed {renamed} VCF samples, but tree has {len(mapping)} tips")
    print(f"renamed {renamed} VCF samples: {args.output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
