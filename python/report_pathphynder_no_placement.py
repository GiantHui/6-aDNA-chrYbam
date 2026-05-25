#!/usr/bin/env python3
"""Create a concise report for pathPhynder samples without placement."""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path


READ_RE = re.compile(r"read:\s+(\d+)\s+calls")
KEPT_RE = re.compile(
    r"kept:\s+(\d+)\s+calls.*\((\d+)\s+ALTs\s+/\s+(\d+)\s+REFs\)"
)
MISSING_RE = re.compile(r"set to missing:\s+(\d+)\s+calls")
ANCESTRAL_RE = re.compile(r"ancestral state:\s+(\d+)")
DERIVED_RE = re.compile(r"derived state:\s+(\d+)")
EXCLUDED_RE = re.compile(r"excluded:\s+(\d+)")


def read_status_log(path: Path, default_status: str) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    if not path.exists():
        return records
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            fields = line.rstrip("\n").split("\t")
            if not fields or not fields[0]:
                continue
            records.append(
                {
                    "sample_id": fields[0],
                    "status": default_status,
                    "timestamp": fields[1] if len(fields) > 1 else "",
                    "reason": fields[2] if len(fields) > 2 else "",
                }
            )
    return records


def parse_pathphynder_log(path: Path) -> dict[str, str]:
    metrics = {
        "pileup_calls": "",
        "kept_calls": "",
        "alt_calls": "",
        "ref_calls": "",
        "missing_calls": "",
        "ancestral_state": "",
        "derived_state": "",
        "excluded_calls": "",
        "pathphynder_error": "",
    }
    if not path.exists():
        metrics["pathphynder_error"] = "missing_pathphynder_log"
        return metrics

    text = path.read_text(encoding="utf-8", errors="replace")
    for key, regex in [
        ("pileup_calls", READ_RE),
        ("missing_calls", MISSING_RE),
        ("ancestral_state", ANCESTRAL_RE),
        ("derived_state", DERIVED_RE),
        ("excluded_calls", EXCLUDED_RE),
    ]:
        matches = regex.findall(text)
        if matches:
            metrics[key] = str(matches[-1])

    kept_matches = KEPT_RE.findall(text)
    if kept_matches:
        kept, alt, ref = kept_matches[-1]
        metrics["kept_calls"] = kept
        metrics["alt_calls"] = alt
        metrics["ref_calls"] = ref

    error_lines = [
        line.strip()
        for line in text.splitlines()
        if line.startswith("Error") or "No Derived SNPs observed" in line
    ]
    if error_lines:
        metrics["pathphynder_error"] = " | ".join(dict.fromkeys(error_lines))
    return metrics


def count_bam_reads(samtools: str, bam: Path) -> str:
    if not bam.exists():
        return ""
    idxstats = subprocess.run(
        [samtools, "idxstats", str(bam)],
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    if idxstats.returncode == 0 and idxstats.stdout.strip():
        total = 0
        for line in idxstats.stdout.splitlines():
            fields = line.split("\t")
            if len(fields) >= 4:
                total += int(fields[2])
        return str(total)

    view = subprocess.run(
        [samtools, "view", "-c", str(bam)],
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    if view.returncode == 0:
        return view.stdout.strip()
    return ""


def quality_label(record: dict[str, str]) -> str:
    derived = int(record["derived_state"] or 0)
    kept = int(record["kept_calls"] or 0)
    bam_reads = int(record["chrY_bam_reads"] or 0)
    alt = int(record["alt_calls"] or 0)

    if bam_reads == 0 or kept == 0:
        return "no_usable_Y_data"
    if derived == 0 or alt == 0:
        return "no_derived_signal"
    if kept < 100:
        return "very_low_coverage"
    if kept < 1000:
        return "low_coverage"
    return "incomplete_pathphynder_output"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Summarize pathPhynder no-placement and failed samples."
    )
    parser.add_argument("--no-placement-log", required=True, type=Path)
    parser.add_argument("--fail-log", required=True, type=Path)
    parser.add_argument("--pathphynder-log-dir", required=True, type=Path)
    parser.add_argument("--bam-dir", required=True, type=Path)
    parser.add_argument("--samtools", required=True)
    parser.add_argument("--output-tsv", required=True, type=Path)
    parser.add_argument("--summary-txt", required=True, type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    records = read_status_log(args.no_placement_log, "no_placement")
    records.extend(read_status_log(args.fail_log, "failed"))

    args.output_tsv.parent.mkdir(parents=True, exist_ok=True)
    args.summary_txt.parent.mkdir(parents=True, exist_ok=True)

    enriched: list[dict[str, str]] = []
    seen: set[str] = set()
    for record in records:
        sample = record["sample_id"]
        if sample in seen:
            continue
        seen.add(sample)
        log_path = args.pathphynder_log_dir / f"{sample}.pathphynder.log"
        bam_path = args.bam_dir / f"{sample}.Y.bam"
        record.update(parse_pathphynder_log(log_path))
        record["chrY_bam"] = str(bam_path)
        record["chrY_bam_reads"] = count_bam_reads(args.samtools, bam_path)
        record["quality_label"] = quality_label(record)
        enriched.append(record)

    columns = [
        "sample_id",
        "status",
        "quality_label",
        "reason",
        "chrY_bam_reads",
        "pileup_calls",
        "kept_calls",
        "alt_calls",
        "ref_calls",
        "missing_calls",
        "ancestral_state",
        "derived_state",
        "excluded_calls",
        "timestamp",
        "pathphynder_error",
        "chrY_bam",
    ]
    with args.output_tsv.open("w", encoding="utf-8") as out:
        out.write("\t".join(columns) + "\n")
        for record in sorted(enriched, key=lambda item: item["sample_id"]):
            out.write("\t".join(record.get(column, "") for column in columns) + "\n")

    counts: dict[str, int] = {}
    for record in enriched:
        counts[record["quality_label"]] = counts.get(record["quality_label"], 0) + 1

    with args.summary_txt.open("w", encoding="utf-8") as out:
        out.write("PATHPHYNDER NO-PLACEMENT REPORT\n")
        out.write(f"Total no-placement/failed samples: {len(enriched)}\n")
        out.write(f"Detailed table: {args.output_tsv}\n\n")
        out.write("Quality categories:\n")
        for label, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            out.write(f"- {label}: {count}\n")
        out.write("\nStatus logs:\n")
        out.write(f"- no_placement: {args.no_placement_log}\n")
        out.write(f"- failed: {args.fail_log}\n")


if __name__ == "__main__":
    main()
