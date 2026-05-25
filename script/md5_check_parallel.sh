#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: md5_check_parallel.sh --md5-file FILE --raw-dir DIR --project-root DIR --data-source NAME --report-dir DIR --parallel PARALLEL --jobs N"
}

md5_file=""
raw_dir=""
project_root=""
data_source=""
report_dir=""
parallel_bin=""
jobs="4"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --md5-file) md5_file="$2"; shift 2 ;;
    --raw-dir) raw_dir="$2"; shift 2 ;;
    --project-root) project_root="$2"; shift 2 ;;
    --data-source) data_source="$2"; shift 2 ;;
    --report-dir) report_dir="$2"; shift 2 ;;
    --parallel) parallel_bin="$2"; shift 2 ;;
    --jobs) jobs="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ -n "$md5_file" && -n "$raw_dir" && -n "$project_root" && -n "$data_source" && -n "$report_dir" && -n "$parallel_bin" ]] || {
  usage >&2
  exit 2
}

mkdir -p "$report_dir"
project_name="$(basename "$project_root")"
task_tsv="$report_dir/md5_tasks.tsv"
out_tsv="$report_dir/md5_check.tsv"
export raw_dir project_root project_name data_source

awk -v raw="$raw_dir" -v root="$project_root" -v pname="$project_name" -v source="$data_source" '
  NF >= 2 {
    expected=$1
    listed=$2
    path=listed
    prefix="/" pname "/"
    source_prefix="/" source "/"
    if (index(listed, prefix) == 1) {
      path=raw "/" substr(listed, length(prefix) + 1)
    } else if (index(listed, source_prefix) == 1) {
      path=raw "/" substr(listed, length(source_prefix) + 1)
    } else if (substr(listed, 1, 1) != "/") {
      path=root "/" listed
    }
    n=split(path, a, "/")
    sample=a[n]
    sub(/\.bam$/, "", sample)
    print sample "\t" expected "\t" path
  }
' "$md5_file" > "$task_tsv"

printf 'SampleID\texpected_md5\tactual_md5\tstatus\tpath\n' > "$out_tsv"
"$parallel_bin" --colsep '\t' -j "$jobs" --keep-order '
  sample={1}
  expected={2}
  path={3}
  if [[ ! -s "$path" ]]; then
    printf "%s\t%s\t\tMISSING\t%s\n" "$sample" "$expected" "$path"
  else
    actual="$(md5sum "$path" | awk "{print \$1}")"
    if [[ "${actual,,}" == "${expected,,}" ]]; then
      status="OK"
    else
      status="FAIL"
    fi
    printf "%s\t%s\t%s\t%s\t%s\n" "$sample" "$expected" "$actual" "$status" "$path"
  fi
' :::: "$task_tsv" >> "$out_tsv"

awk 'BEGIN{FS="\t"} NR>1 {count[$4]++} END{printf "md5 summary: OK=%d FAIL=%d MISSING=%d\n", count["OK"], count["FAIL"], count["MISSING"]}' "$out_tsv"
