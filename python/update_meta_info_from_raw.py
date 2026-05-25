#!/usr/bin/env python3
"""Update output/meta/info.tsv from article metadata and Y results.

The HRR run accessions are mapped to article individual IDs by exact
sequencing-read counts from Supplementary Data 1 sheet A. Archaeological
metadata is filled only when the mapped article ID is present in the raw
article table. Related or re-sequenced individuals are annotated from
Supplementary Data 1 sheet C, but their relatives' archaeological metadata is
not copied across samples.

Before running this script for a new ancient-DNA project, prepare the article
metadata first:
1. raw article information table, with at least Sample ID, archaeological
   context, date, mt haplogroup, and Y haplogroup columns.
2. Supplementary Data 1 XLSX, or an equivalent sequencing table containing
   article individual IDs and mapped reads in the same order as the downloaded
   HRR runs.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
from pathlib import Path


PUBLICATION = (
    "Multiple Genetic Shifts at the Crossroads of the Eastern Steppe and "
    "Loess Plateau Over 4,000 Years"
)

SUPPLEMENTARY_COLUMNS = [
    "ArticleSampleID",
    "ArchaeologicalID",
    "SkeletalElement",
    "Locality",
    "MTHaplogroup",
    "YHaplogroup_pathPhynder",
    "SequencingFilterStatus",
    "RelatedIndividuals",
]

FRONT_COLUMNS = [
    "SampleID",
    "ArticleSampleID",
    "AliasID",
    "GeneticID",
    "ArchaeologicalID",
    "SkeletalElement",
    "SiteName",
    "Locality",
    "ProvinceOrLocality",
    "ProvinceGroup",
    "Country",
    "Macroregion",
    "IsEastEurasia",
    "Latitude",
    "Longitude",
    "DateBP",
    "FullDate",
    "DateBP_source",
    "Date_standard_deviation_in_BP",
    "TimePeriod",
    "ArchaeologicalPeriod",
    "AssociatedCulture",
    "MTHaplogroup",
    "YHaplogroup",
    "YHaplogroup_pathPhynder",
    "RelatedIndividuals",
    "SequencingFilterStatus",
    "Sex",
    "GroupID",
    "Tree_Label",
    "Publication",
    "DataSource",
    "bamID",
]


def clean(value: object) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.upper() == "NA":
        return ""
    return text


def read_tsv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        return list(reader.fieldnames or []), list(reader)


def write_tsv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=fieldnames, delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames})


def add_qc(qc_records: list[dict[str, str]], sample_id: str, article_id: str, issue: str, detail: str) -> None:
    qc_records.append(
        {
            "SampleID": sample_id,
            "ArticleSampleID": article_id,
            "Issue": issue,
            "Detail": detail,
        }
    )


def dms_to_decimal(value: str) -> str:
    text = clean(value).replace("\u00a0", " ")
    if not text:
        return ""
    match = re.search(
        r"([0-9]+)[°º]\s*([0-9]+)'?\s*([0-9.]+)\"?\s*([NSEW])",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return text
    degrees, minutes, seconds, direction = match.groups()
    decimal = int(degrees) + int(minutes) / 60 + float(seconds) / 3600
    if direction.upper() in {"S", "W"}:
        decimal *= -1
    return f"{decimal:.6f}".rstrip("0").rstrip(".")


def dms_parseable(value: str) -> bool:
    text = clean(value).replace("\u00a0", " ")
    if not text:
        return True
    return bool(
        re.search(
            r"([0-9]+)[°º]\s*([0-9]+)'?\s*([0-9.]+)\"?\s*([NSEW])",
            text,
            flags=re.IGNORECASE,
        )
    )


def looks_like_sample_id(value: str) -> bool:
    text = clean(value)
    return bool(re.fullmatch(r"(HRR\d+|[A-Z]{1,3}\d{3,})", text))


def ordered_fields(fields: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for column in FRONT_COLUMNS:
        if column in fields and column not in seen:
            ordered.append(column)
            seen.add(column)
    for column in fields:
        if column not in seen:
            ordered.append(column)
            seen.add(column)
    return ordered


def check_raw_record(
    raw: dict[str, str],
    sample_id: str,
    article_id: str,
    date_col: str,
    date_mean_col: str,
    date_sd_col: str,
    qc_records: list[dict[str, str]],
) -> None:
    for source_col, target_name in [
        ("Sample ID", "article sample ID"),
        ("Archaeological ID", "archaeological ID"),
        ("Site", "site name"),
        ("Location", "location"),
        ("Lable", "group label"),
    ]:
        value = clean(raw.get(source_col))
        if not value:
            add_qc(qc_records, sample_id, article_id, "missing_raw_field", target_name)
        elif source_col in {"Site", "Location", "Lable"} and looks_like_sample_id(value):
            add_qc(
                qc_records,
                sample_id,
                article_id,
                "sample_id_like_raw_field",
                f"{source_col}={value}",
            )

    for source_col in ["Lat", "Lon"]:
        value = clean(raw.get(source_col))
        if value and not dms_parseable(value):
            add_qc(
                qc_records,
                sample_id,
                article_id,
                "unparsed_coordinate",
                f"{source_col}={value}",
            )

    for source_col, target_name in [
        (date_col, "full date"),
        (date_mean_col, "DateBP"),
        (date_sd_col, "DateBP SD"),
    ]:
        if not clean(raw.get(source_col)):
            add_qc(qc_records, sample_id, article_id, "missing_raw_field", target_name)

    if "Ningxia" not in clean(raw.get("Location")):
        add_qc(
            qc_records,
            sample_id,
            article_id,
            "unexpected_location_region",
            clean(raw.get("Location")),
        )


def write_qc_report(path: Path, records: list[dict[str, str]]) -> None:
    fieldnames = ["SampleID", "ArticleSampleID", "Issue", "Detail"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=fieldnames, delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        for record in records:
            writer.writerow(record)


def validate_output_rows(
    rows: list[dict[str, str]], qc_records: list[dict[str, str]]
) -> None:
    allowed_macroregions = {"", "Northwest China"}
    allowed_provinces = {"", "Ningxia Hui Autonomous Region"}
    allowed_countries = {"", "China"}
    allowed_province_groups = {"", "Ningxia"}
    sample_id_pattern = re.compile(r"HRR\d+")

    for row in rows:
        sample_id = clean(row.get("SampleID"))
        article_id = clean(row.get("ArticleSampleID"))

        for column in ["SiteName", "Locality", "ProvinceOrLocality", "Macroregion", "ProvinceGroup"]:
            value = clean(row.get(column))
            if sample_id_pattern.fullmatch(value):
                add_qc(
                    qc_records,
                    sample_id,
                    article_id,
                    "output_field_contains_hrr_id",
                    f"{column}={value}",
                )

        for column in ["MTHaplogroup", "YHaplogroup", "YHaplogroup_pathPhynder"]:
            value = clean(row.get(column))
            if any(token in value for token in ["County", "City", "Autonomous", "Region", "China"]):
                add_qc(
                    qc_records,
                    sample_id,
                    article_id,
                    "haplogroup_field_contains_location",
                    f"{column}={value}",
                )

        if clean(row.get("Macroregion")) not in allowed_macroregions:
            add_qc(
                qc_records,
                sample_id,
                article_id,
                "unexpected_macroregion",
                clean(row.get("Macroregion")),
            )
        if clean(row.get("ProvinceOrLocality")) not in allowed_provinces:
            add_qc(
                qc_records,
                sample_id,
                article_id,
                "unexpected_province_or_locality",
                clean(row.get("ProvinceOrLocality")),
            )
        if clean(row.get("Country")) not in allowed_countries:
            add_qc(qc_records, sample_id, article_id, "unexpected_country", clean(row.get("Country")))
        if clean(row.get("ProvinceGroup")) not in allowed_province_groups:
            add_qc(
                qc_records,
                sample_id,
                article_id,
                "unexpected_province_group",
                clean(row.get("ProvinceGroup")),
            )

        for column, value in row.items():
            if value == "NA":
                add_qc(qc_records, sample_id, article_id, "literal_NA_in_output", column)


def load_hrr_to_article_id(path: Path, expected_reads: list[str]) -> list[str]:
    try:
        import openpyxl
    except ImportError as exc:
        raise SystemExit("openpyxl is required to read the supplementary XLSX") from exc

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    worksheet = workbook["A"]
    sequencing_rows: list[tuple[str, str]] = []
    for row in worksheet.iter_rows(min_row=5, values_only=True):
        individual_id = clean(row[1] if len(row) > 1 else "")
        mapped_reads = clean(row[7] if len(row) > 7 else "")
        if individual_id and mapped_reads:
            sequencing_rows.append((individual_id, mapped_reads))

    best_start = None
    best_matches = -1
    for start in range(0, len(sequencing_rows) - len(expected_reads) + 1):
        matches = sum(
            1
            for index, reads in enumerate(expected_reads)
            if sequencing_rows[start + index][1] == reads
        )
        if matches > best_matches:
            best_start = start
            best_matches = matches

    if best_start is None or best_matches != len(expected_reads):
        raise SystemExit(
            "Could not build exact HRR-to-article-ID mapping from supplementary "
            f"sequencing table: matched {best_matches}/{len(expected_reads)}"
        )
    return [
        sequencing_rows[best_start + index][0] for index in range(len(expected_reads))
    ]


def load_sequencing_status(path: Path) -> dict[str, str]:
    try:
        import openpyxl
    except ImportError as exc:
        raise SystemExit("openpyxl is required to read the supplementary XLSX") from exc

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    worksheet = workbook["A"]
    status: dict[str, str] = {}
    for row in worksheet.iter_rows(min_row=5, values_only=True):
        individual_id = clean(row[1] if len(row) > 1 else "")
        if individual_id:
            status[individual_id] = clean(row[0] if row else "")
    return status


def load_sex_calls(path: Path) -> dict[str, str]:
    try:
        import openpyxl
    except ImportError as exc:
        raise SystemExit("openpyxl is required to read the supplementary XLSX") from exc

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    worksheet = workbook["A"]
    sex: dict[str, str] = {}
    for row in worksheet.iter_rows(min_row=5, values_only=True):
        individual_id = clean(row[1] if len(row) > 1 else "")
        rx = clean(row[17] if len(row) > 17 else "")
        ry = clean(row[18] if len(row) > 18 else "")
        if individual_id and rx and rx == ry and rx in {"M", "F"}:
            sex[individual_id] = rx
    return sex


def load_related_individuals(path: Path) -> dict[str, list[str]]:
    try:
        import openpyxl
    except ImportError as exc:
        raise SystemExit("openpyxl is required to read the supplementary XLSX") from exc

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    worksheet = workbook["C"]
    related: dict[str, list[str]] = {}
    current_section = ""
    header: list[str] = []

    for row in worksheet.iter_rows(values_only=True):
        values = [clean(value) for value in row]
        if not any(values):
            continue
        first = values[0]
        if first in {"READ", "TKGWV2", "lcmlkin"}:
            current_section = first
            header = []
            continue
        if first in {"PairIndividual_1", "Sample1", "Ind1"}:
            header = values
            continue
        if not header or current_section not in {"READ", "TKGWV2", "lcmlkin"}:
            continue

        if current_section == "READ":
            ind1, ind2 = values[0], values[1]
            relationship = values[2] if len(values) > 2 else ""
        elif current_section == "TKGWV2":
            ind1, ind2 = values[0], values[1]
            relationship = values[6] if len(values) > 6 else ""
        else:
            ind1, ind2 = values[0], values[1]
            relationship = values[9] if len(values) > 9 else ""

        if not ind1 or not ind2 or not relationship:
            continue
        for source, target in [(ind1, ind2), (ind2, ind1)]:
            entry = f"{target}:{relationship}:{current_section}"
            related.setdefault(source, [])
            if entry not in related[source]:
                related[source].append(entry)
    return related


def date_period(date_bp: str) -> str:
    value = clean(date_bp)
    if not value:
        return ""
    try:
        bp = float(value)
    except ValueError:
        return ""
    if math.isnan(bp):
        return ""
    if bp >= 4000:
        return "Late Neolithic"
    if bp >= 3000:
        return "Bronze Age"
    if bp >= 2000:
        return "Eastern Zhou"
    if bp >= 1600:
        return "Han"
    if bp >= 1000:
        return "Northern Dynasties/Sui-Tang"
    if bp >= 580:
        return "Song/Western Xia/Yuan"
    return "Ming-Qing"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Enrich output/meta/info.tsv from ancient-DNA article metadata. "
            "You must provide the article raw info table and Supplementary "
            "Data 1 sequencing table for reliable HRR-to-article-ID mapping."
        ),
        epilog=(
            "Missing article metadata is intentionally left blank. The script "
            "does not copy archaeological fields between related or re-sequenced "
            "individuals."
        ),
    )
    parser.add_argument("--info", required=True, type=Path)
    parser.add_argument("--raw-info", required=True, type=Path)
    parser.add_argument("--isogg-haplogroup", type=Path)
    parser.add_argument("--supplementary-xlsx", required=True, type=Path)
    parser.add_argument("--qc-report", type=Path)
    args = parser.parse_args()

    info_fields, info_rows = read_tsv(args.info)
    _, raw_rows = read_tsv(args.raw_info)
    isogg_rows: list[dict[str, str]] = []
    if args.isogg_haplogroup and args.isogg_haplogroup.exists():
        _, isogg_rows = read_tsv(args.isogg_haplogroup)

    raw_by_sample = {clean(row.get("Sample ID")): row for row in raw_rows}
    isogg_by_sample = {
        clean(row.get("sample_id")): clean(row.get("haplogroup")) for row in isogg_rows
    }
    article_ids = load_hrr_to_article_id(
        args.supplementary_xlsx,
        [clean(row.get("RunSpotCount")) for row in info_rows],
    )
    sequencing_status = load_sequencing_status(args.supplementary_xlsx)
    sex_calls = load_sex_calls(args.supplementary_xlsx)
    related_individuals = load_related_individuals(args.supplementary_xlsx)

    date_col = next(name for name in raw_rows[0] if name.startswith("Full Date:"))
    date_mean_col = next(name for name in raw_rows[0] if name.startswith("Date mean"))
    date_sd_col = next(name for name in raw_rows[0] if name.startswith("Date standard"))
    qc_records: list[dict[str, str]] = []

    output_fields = list(info_fields)
    for column in SUPPLEMENTARY_COLUMNS:
        if column not in output_fields:
            output_fields.append(column)
    output_fields = ordered_fields(output_fields)

    for row, article_id in zip(info_rows, article_ids):
        raw = raw_by_sample.get(article_id)
        sample_id = clean(row.get("SampleID"))
        row["Publication"] = PUBLICATION
        row["ArticleSampleID"] = article_id
        row["AliasID"] = article_id
        row["GeneticID"] = article_id
        row["YHaplogroup_pathPhynder"] = isogg_by_sample.get(sample_id, "")
        row["SequencingFilterStatus"] = sequencing_status.get(article_id, "")
        row["RelatedIndividuals"] = ";".join(related_individuals.get(article_id, []))
        row["Sex"] = sex_calls.get(article_id, clean(row.get("Sex")))

        if raw is None:
            add_qc(
                qc_records,
                sample_id,
                article_id,
                "missing_raw_article_metadata",
                "No row in raw_info.tsv; archaeological fields intentionally blank",
            )
            if looks_like_sample_id(row.get("SiteName", "")):
                row["SiteName"] = ""
            if looks_like_sample_id(row.get("ProvinceOrLocality", "")):
                row["ProvinceOrLocality"] = ""
            continue

        check_raw_record(
            raw,
            sample_id,
            article_id,
            date_col,
            date_mean_col,
            date_sd_col,
            qc_records,
        )

        date_bp = clean(raw.get(date_mean_col))
        label = clean(raw.get("Lable"))
        site_name = clean(raw.get("Site"))
        row["DateBP"] = date_bp
        row["TimePeriod"] = date_period(date_bp)
        row["YHaplogroup"] = clean(raw.get("Y haplogroup"))
        row["MTHaplogroup"] = clean(raw.get("MT haplogroup"))
        row["SiteName"] = "" if looks_like_sample_id(site_name) else site_name
        row["Locality"] = clean(raw.get("Location"))
        row["ProvinceOrLocality"] = "Ningxia Hui Autonomous Region"
        row["Country"] = "China"
        row["Macroregion"] = "Northwest China"
        row["IsEastEurasia"] = "TRUE"
        row["Latitude"] = dms_to_decimal(raw.get("Lat", ""))
        row["Longitude"] = dms_to_decimal(raw.get("Lon", ""))
        row["AliasID"] = clean(raw.get("Archaeological ID")) or article_id
        row["GroupID"] = label
        row["DateBP_source"] = clean(raw.get("AMS data resource "))
        row["Date_standard_deviation_in_BP"] = clean(raw.get(date_sd_col))
        row["FullDate"] = clean(raw.get(date_col))
        row["AssociatedCulture"] = label
        row["ArchaeologicalPeriod"] = date_period(date_bp)
        row["ProvinceGroup"] = "Ningxia"
        row["ArchaeologicalID"] = clean(raw.get("Archaeological ID"))
        row["SkeletalElement"] = clean(raw.get("Skeletal element"))

    validate_output_rows(info_rows, qc_records)
    write_tsv(args.info, output_fields, info_rows)
    if args.qc_report:
        write_qc_report(args.qc_report, qc_records)


if __name__ == "__main__":
    main()
