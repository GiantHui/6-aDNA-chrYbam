#!/usr/bin/env python3
"""Aggregate per-sample pathPhynder outputs into final TSV files."""

from __future__ import annotations

import argparse
from pathlib import Path


REQUESTED_OUTPUTS = [
    ("best_path", ".best_path_report.txt", "best_path.tsv"),
    ("bestpath_hg", ".hg_in_tree_status_along_bestpath.txt", "bestpath_hg.tsv"),
    ("isogg_determination", ".isogg_hg_determination.txt", "isogg_determination.tsv"),
    ("path_snps", ".snp_info_along_path", "path_snps.tsv"),
    ("best_nodes", ".best_node_info.txt", "best_nodes.tsv"),
]


def read_unique_ids(log_path: Path) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    if not log_path.exists():
        return ids
    with log_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if not line:
                continue
            sample = line.split("\t", 1)[0]
            if sample and sample not in seen:
                ids.append(sample)
                seen.add(sample)
    return ids


def read_table(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open("r", encoding="utf-8") as handle:
        lines = [line.rstrip("\n") for line in handle if line.rstrip("\n")]
    if not lines:
        return [], []
    header = lines[0].split("\t")
    rows = [line.split("\t") for line in lines[1:]]
    return header, rows


def normalize_row(row: list[str], width: int) -> list[str]:
    if len(row) < width:
        return row + [""] * (width - len(row))
    if len(row) > width:
        return row[: width - 1] + [";".join(row[width - 1 :])]
    return row


def aggregate_table(
    placements_dir: Path,
    sample_ids: list[str],
    suffix: str,
    output_path: Path,
    missing_records: list[tuple[str, str, str]],
    label: str,
) -> int:
    header: list[str] | None = None
    files: list[tuple[str, Path]] = []

    for sample in sample_ids:
        path = placements_dir / sample / "results_folder" / f"{sample}{suffix}"
        if path.is_file() and path.stat().st_size > 0:
            files.append((sample, path))
            if header is None:
                file_header, _ = read_table(path)
                header = file_header
        else:
            missing_records.append((sample, label, str(path)))

    if header is None:
        output_path.write_text("sample_id\n", encoding="utf-8")
        return 0

    output_path.parent.mkdir(parents=True, exist_ok=True)
    row_count = 0
    with output_path.open("w", encoding="utf-8") as out:
        out.write("\t".join(["sample_id"] + header) + "\n")
        for sample, path in files:
            file_header, rows = read_table(path)
            if file_header != header:
                missing_records.append((sample, f"{label}:header_mismatch", str(path)))
            for row in rows:
                out.write("\t".join([sample] + normalize_row(row, len(header))) + "\n")
                row_count += 1
    return row_count


def write_sample_status(
    output_path: Path,
    success_ids: list[str],
    no_placement_log: Path,
    fail_log: Path,
) -> None:
    statuses: dict[str, tuple[str, str, str]] = {}
    for sample in success_ids:
        statuses[sample] = ("success", "", "")

    if no_placement_log.exists():
        with no_placement_log.open("r", encoding="utf-8") as handle:
            for line in handle:
                fields = line.rstrip("\n").split("\t")
                if not fields or not fields[0]:
                    continue
                timestamp = fields[1] if len(fields) > 1 else ""
                reason = fields[2] if len(fields) > 2 else ""
                statuses.setdefault(fields[0], ("no_placement", timestamp, reason))

    if fail_log.exists():
        with fail_log.open("r", encoding="utf-8") as handle:
            for line in handle:
                fields = line.rstrip("\n").split("\t")
                if fields and fields[0] and fields[0] not in statuses:
                    timestamp = fields[1] if len(fields) > 1 else ""
                    reason = fields[2] if len(fields) > 2 else ""
                    statuses[fields[0]] = ("fail", timestamp, reason)

    with output_path.open("w", encoding="utf-8") as out:
        out.write("sample_id\tstatus\ttimestamp\treason\n")
        for sample in sorted(statuses):
            status, timestamp, reason = statuses[sample]
            out.write(f"{sample}\t{status}\t{timestamp}\t{reason}\n")


def write_missing_report(output_path: Path, records: list[tuple[str, str, str]]) -> None:
    with output_path.open("w", encoding="utf-8") as out:
        out.write("sample_id\tresult_type\tpath\n")
        for sample, result_type, path in records:
            out.write(f"{sample}\t{result_type}\t{path}\n")


def write_isogg_haplogroups(input_path: Path, output_path: Path) -> int:
    row_count = 0
    with input_path.open("r", encoding="utf-8") as src, output_path.open(
        "w", encoding="utf-8"
    ) as out:
        out.write("sample_id\thaplogroup\n")
        next(src, None)
        for line in src:
            fields = line.rstrip("\n").split("\t")
            if len(fields) >= 3 and fields[1] == "Haplogroup:" and fields[2]:
                out.write(f"{fields[0]}\t{fields[2]}\n")
                row_count += 1
    return row_count


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Aggregate per-sample pathPhynder result files."
    )
    parser.add_argument("--placements-dir", required=True, type=Path)
    parser.add_argument("--final-dir", required=True, type=Path)
    parser.add_argument("--success-log", required=True, type=Path)
    parser.add_argument("--no-placement-log", required=True, type=Path)
    parser.add_argument("--fail-log", required=True, type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    sample_ids = read_unique_ids(args.success_log)
    if not sample_ids:
        raise SystemExit(f"No successful samples found in {args.success_log}")

    args.final_dir.mkdir(parents=True, exist_ok=True)
    missing_records: list[tuple[str, str, str]] = []
    counts: list[tuple[str, int]] = []

    for label, suffix, output_name in REQUESTED_OUTPUTS:
        row_count = aggregate_table(
            args.placements_dir,
            sample_ids,
            suffix,
            args.final_dir / output_name,
            missing_records,
            label,
        )
        counts.append((output_name, row_count))

    haplogroup_rows = write_isogg_haplogroups(
        args.final_dir / "isogg_determination.tsv",
        args.final_dir / "isogg_haplogroup.tsv",
    )
    counts.append(("isogg_haplogroup.tsv", haplogroup_rows))

    write_sample_status(
        args.final_dir / "sample_status.tsv",
        sample_ids,
        args.no_placement_log,
        args.fail_log,
    )
    write_missing_report(args.final_dir / "missing_reports.tsv", missing_records)

    summary_path = args.final_dir / "aggregate_summary.tsv"
    with summary_path.open("w", encoding="utf-8") as out:
        out.write("file\trows\n")
        for output_name, row_count in counts:
            out.write(f"{output_name}\t{row_count}\n")
        out.write(f"sample_status.tsv\t{len(sample_ids)}\n")
        out.write(f"missing_reports.tsv\t{len(missing_records)}\n")


if __name__ == "__main__":
    main()
