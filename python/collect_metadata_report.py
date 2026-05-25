#!/usr/bin/env python3
import csv
import hashlib
import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path


def md5_file(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_md5_path(raw_path: str, raw_dir: Path, project_root: Path, data_source: str) -> Path:
    clean = raw_path.strip()
    project_name = project_root.name
    prefix = f"/{project_name}/"
    source_prefix = f"/{data_source}/"
    if clean.startswith(prefix):
        return raw_dir / clean.removeprefix(prefix)
    if clean.startswith(source_prefix):
        return raw_dir / clean.removeprefix(source_prefix)
    path = Path(clean)
    if path.is_absolute() and path.exists():
        return path
    return project_root / clean.lstrip("/")


def run_md5_check(md5sum: Path, raw_dir: Path, report_dir: Path, project_root: Path, data_source: str) -> dict[str, int]:
    out_tsv = report_dir / "md5_check.tsv"
    rows = []
    counts = {"OK": 0, "FAIL": 0, "MISSING": 0}
    with md5sum.open() as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            parts = re.split(r"\s+", line, maxsplit=1)
            if len(parts) != 2:
                continue
            expected, listed_path = parts
            bam = resolve_md5_path(listed_path, raw_dir, project_root, data_source)
            sample = bam.stem
            if not bam.exists():
                actual = ""
                status = "MISSING"
            else:
                actual = md5_file(bam)
                status = "OK" if actual.lower() == expected.lower() else "FAIL"
            counts[status] += 1
            rows.append(
                {
                    "SampleID": sample,
                    "expected_md5": expected,
                    "actual_md5": actual,
                    "status": status,
                    "path": str(bam),
                }
            )
            print(f"md5 {sample}: {status}", flush=True)

    fieldnames = ["SampleID", "expected_md5", "actual_md5", "status", "path"]
    with out_tsv.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    return counts


def text_or_blank(value) -> str:
    return "" if value is None else str(value)


def parse_xml(xml_path: Path, data_source: str) -> dict[str, str]:
    parse_status = "OK"
    try:
        root = ET.parse(xml_path).getroot()
        sample = root.attrib.get("accession", xml_path.name.split("_")[0])
        gc_value = "" if root.find("GC-Content") is None else root.find("GC-Content").attrib.get("value", "")
        read = root.find("./Statistics/Read")
        size = root.find("Size")
        spot_count = root.attrib.get("spot_count", "")
        base_count = root.attrib.get("base_count", "")
        read_length = root.attrib.get("read_length", "")
        avg_read_length = "" if read is None else read.attrib.get("average", "")
        read_stdev = "" if read is None else read.attrib.get("stdev", "")
        file_size = "" if size is None else size.attrib.get("value", "")
    except ET.ParseError:
        parse_status = "MALFORMED_XML_REGEX_FALLBACK"
        text = xml_path.read_text(errors="replace")
        sample = xml_path.name.split("_")[0]

        def attr(pattern: str, attr_name: str) -> str:
            match = re.search(pattern, text, flags=re.S)
            if not match:
                return ""
            tag = match.group(0)
            attr_match = re.search(rf'{attr_name}="([^"]*)"', tag)
            return "" if attr_match is None else attr_match.group(1)

        spot_count = attr(r"<Run\b[^>]*>", "spot_count")
        base_count = attr(r"<Run\b[^>]*>", "base_count")
        read_length = attr(r"<Run\b[^>]*>", "read_length")
        file_size = attr(r"<Size\b[^>]*/>", "value")
        gc_value = attr(r"<GC-Content\b[^>]*/>", "value")
        avg_read_length = attr(r"<Read\b[^>]*/>", "average")
        read_stdev = attr(r"<Read\b[^>]*/>", "stdev")
    return {
        "SampleID": sample,
        "DateBP": "",
        "TimePeriod": "",
        "YHaplogroup": "",
        "SiteName": "",
        "ProvinceOrLocality": "",
        "Country": "",
        "Macroregion": "",
        "IsEastEurasia": "",
        "Latitude": "",
        "Longitude": "",
        "Elevation_m": "",
        "ElevationGroup": "",
        "Sex": "",
        "AliasID": sample,
        "GeneticID": sample,
        "GroupID": "",
        "Tree_Label": sample,
        "Publication": "",
        "DataSource": data_source,
        "DateBP_source": "",
        "Date_standard_deviation_in_BP": "",
        "FullDate": "",
        "AssociatedCulture": "",
        "ArchaeologicalPeriod": "",
        "bamID": f"{sample}.Y.bam",
        "RiverBasin": "",
        "ProvinceGroup": "",
        "SubsistenceMode": "",
        "RunSpotCount": spot_count,
        "RunBaseCount": base_count,
        "ReadLength": read_length,
        "AverageReadLength": avg_read_length,
        "ReadLengthStdev": read_stdev,
        "GC_Content": gc_value,
        "FileSizeBytes": file_size,
        "XML_ParseStatus": parse_status,
    }


def write_info_tsv(raw_dir: Path, meta_dir: Path, reference_tsv: Path, data_source: str) -> int:
    with reference_tsv.open() as handle:
        base_header = handle.readline().rstrip("\n").split("\t")
    extra = [
        "RunSpotCount",
        "RunBaseCount",
        "ReadLength",
        "AverageReadLength",
        "ReadLengthStdev",
        "GC_Content",
        "FileSizeBytes",
        "XML_ParseStatus",
    ]
    rows = [parse_xml(path, data_source) for path in sorted(raw_dir.glob("HRR*/*_sta.xml"))]
    with (meta_dir / "info.tsv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=base_header + extra, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def parse_sn(stats_path: Path) -> dict[str, str]:
    result = {}
    if not stats_path.exists():
        return result
    with stats_path.open(errors="replace") as handle:
        for line in handle:
            if not line.startswith("SN\t"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 3:
                result[parts[1].rstrip(":")] = parts[2]
    return result


def parse_flagstat(path: Path) -> dict[str, str]:
    data = {}
    if not path.exists():
        return data
    patterns = {
        "total": "in total",
        "primary": "primary",
        "mapped": " mapped ",
        "duplicates": "duplicates",
    }
    with path.open(errors="replace") as handle:
        for line in handle:
            for key, marker in patterns.items():
                if marker in f" {line} " and key not in data:
                    data[key] = line.split()[0]
    return data


def y_idxstats(path: Path) -> tuple[int, int]:
    mapped = 0
    length = 0
    if not path.exists():
        return length, mapped
    with path.open() as handle:
        for line in handle:
            chrom, chrom_len, mapped_count, _ = line.rstrip("\n").split("\t")[:4]
            if chrom in {"Y", "chrY"}:
                length = int(chrom_len)
                mapped = int(mapped_count)
                break
    return length, mapped


def write_quality_report(
    raw_dir: Path,
    chrY_dir: Path,
    meta_dir: Path,
    report_dir: Path,
    log_dir: Path,
    data_source: str,
    md5_counts: dict[str, int] | None = None,
) -> int:
    base_dir = raw_dir.parent.parent

    def display_path(path: Path) -> str:
        try:
            return str(path.relative_to(base_dir))
        except ValueError:
            return str(path)

    rows = []
    bam_dir = chrY_dir / "bam"
    stat_dir = chrY_dir / "stat"
    bam_paths = sorted(bam_dir.glob("*.Y.bam")) if bam_dir.exists() else sorted(chrY_dir.glob("*.Y.sorted.bam"))
    for bam in bam_paths:
        if bam.name.endswith(".Y.bam"):
            sample = bam.name.removesuffix(".Y.bam")
            stats = parse_sn(stat_dir / f"{sample}.Y.stats")
            flagstat = parse_flagstat(stat_dir / f"{sample}.Y.flagstat")
            y_len, y_mapped = y_idxstats(stat_dir / f"{sample}.Y.idxstats")
        else:
            sample = bam.name.removesuffix(".Y.sorted.bam")
            stats = parse_sn(chrY_dir / f"{sample}.Y.sorted.stats")
            flagstat = parse_flagstat(chrY_dir / f"{sample}.Y.sorted.flagstat")
            y_len, y_mapped = y_idxstats(chrY_dir / f"{sample}.Y.sorted.idxstats")
        rows.append(
            {
                "SampleID": sample,
                "Y_bam": bam.name,
                "Y_mapped_reads": text_or_blank(y_mapped),
                "Y_length": text_or_blank(y_len),
                "total_sequences": stats.get("raw total sequences", flagstat.get("total", "")),
                "reads_mapped": stats.get("reads mapped", flagstat.get("mapped", "")),
                "average_length": stats.get("average length", ""),
                "average_quality": stats.get("average quality", ""),
                "error_rate": stats.get("error rate", ""),
                "duplicates": stats.get("reads duplicated", flagstat.get("duplicates", "")),
                "bam_size_bytes": str(bam.stat().st_size),
            }
        )

    if rows:
        with (report_dir / "chrY_quality_summary.tsv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()), delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)

    total_y_reads = sum(int(row["Y_mapped_reads"] or 0) for row in rows)
    zero_y = [row["SampleID"] for row in rows if int(row["Y_mapped_reads"] or 0) == 0]
    success_log = log_dir / "success.log"
    fail_log = log_dir / "fail.log"
    success_samples = set()
    if success_log.exists():
        success_samples = {line.split()[0] for line in success_log.read_text().splitlines() if line.strip()}
    fail_samples = set()
    if fail_log.exists():
        fail_samples = {line.split()[0] for line in fail_log.read_text().splitlines() if line.strip()} - success_samples
    success_count = len(success_samples)
    fail_count = len(fail_samples)
    md5_line = "未在本次汇总中重新运行 md5。"
    if md5_counts is not None:
        md5_line = (
            f"md5 校验：OK {md5_counts.get('OK', 0)} 个，"
            f"FAIL {md5_counts.get('FAIL', 0)} 个，MISSING {md5_counts.get('MISSING', 0)} 个。"
        )

    report = [
        f"# {data_source} Y 染色体 BAM 质量评估报告",
        "",
        "## 总览",
        "",
        f"- 原始 BAM 数量：{len(list(raw_dir.glob('HRR*/*.bam')))}",
        f"- 已生成 Y BAM 数量：{len(rows)}",
        f"- 断点续跑成功日志记录：{success_count}",
        f"- 当前失败样本数：{fail_count}",
        f"- Y 染色体 mapped reads 总数：{total_y_reads}",
        f"- {md5_line}",
        "",
        "## 处理说明",
        "",
        "- 输入 BAM 头文件使用染色体名 `Y`，因此按 `Y` 区域提取。",
        "- 每个样本执行 `samtools quickcheck` 完整性检查；通过后建立源 BAM 索引，提取 mapped 到 Y 的 reads，排序并建立索引。",
        "- 已使用 bamUtil `trimBam` 对 Y BAM 每条 read 两端各 10 bp 进行末端损伤修剪，然后重新排序、索引并生成统计。",
        f"- 批处理完成状态只由 `{display_path(success_log)}` 第一列判断；失败样本下次运行会重试。",
        "",
        "## 主要结果",
        "",
        f"- 共有 {len(zero_y)} 个样本的 Y mapped reads 为 0。",
    ]
    if zero_y:
        report.append(f"- Y reads 为 0 的样本：{', '.join(zero_y[:30])}" + (" ..." if len(zero_y) > 30 else ""))
    if fail_samples:
        report.append(f"- 未通过 BAM 完整性/提取的样本：{', '.join(sorted(fail_samples))}")
    report.append(f"- 逐样本质量表：{display_path(report_dir / 'chrY_quality_summary.tsv')}")
    if (report_dir / "md5_check.tsv").exists():
        report.append(f"- md5 逐文件结果：{display_path(report_dir / 'md5_check.tsv')}")
    else:
        report.append("- md5 逐文件结果：本轮按配置跳过。")
    report.append(f"- 元数据表：{display_path(meta_dir / 'info.tsv')}")
    (report_dir / "chrY_quality_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    return len(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect metadata, md5 checks, and chrY QC reports.")
    parser.add_argument("--raw-dir", required=True, type=Path)
    parser.add_argument("--meta-dir", required=True, type=Path)
    parser.add_argument("--report-dir", required=True, type=Path)
    parser.add_argument("--chrY-dir", required=True, type=Path)
    parser.add_argument("--reference-tsv", required=True, type=Path)
    parser.add_argument("--md5-file", required=True, type=Path)
    parser.add_argument("--log-dir", required=True, type=Path)
    parser.add_argument("--data-source", required=True)
    parser.add_argument("--md5-only", action="store_true")
    parser.add_argument("--metadata-and-qc", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    args.meta_dir.mkdir(parents=True, exist_ok=True)
    args.report_dir.mkdir(parents=True, exist_ok=True)
    args.chrY_dir.mkdir(parents=True, exist_ok=True)
    project_root = args.raw_dir.parent

    if args.md5_only:
        md5_counts = run_md5_check(args.md5_file, args.raw_dir, args.report_dir, project_root, args.data_source)
        print(
            f"md5 summary: OK={md5_counts.get('OK', 0)} FAIL={md5_counts.get('FAIL', 0)} "
            f"MISSING={md5_counts.get('MISSING', 0)}",
            flush=True,
        )

    if args.metadata_and_qc:
        info_count = write_info_tsv(args.raw_dir, args.meta_dir, args.reference_tsv, args.data_source)
        print(f"metadata rows: {info_count}", flush=True)
        y_count = write_quality_report(
            args.raw_dir,
            args.chrY_dir,
            args.meta_dir,
            args.report_dir,
            args.log_dir,
            args.data_source,
        )
        print(f"quality rows: {y_count}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
