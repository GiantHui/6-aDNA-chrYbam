#!/usr/bin/env bash
set -euo pipefail

PIPELINE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG="${1:-$PIPELINE_DIR/conf/Config.yaml}"
source "$PIPELINE_DIR/script/load_config.sh" "$CONFIG"

if [[ "$project_base_dir" == "." ]]; then
  project_base_dir="$PIPELINE_DIR"
elif [[ "$project_base_dir" != /* ]]; then
  project_base_dir="$(cd "$PIPELINE_DIR/$project_base_dir" && pwd)"
fi

RAW_DIR="$(resolve_path "$paths_raw_dir")"
MD5_FILE="$(resolve_path "$paths_md5_file")"
CHRY_DIR="$(resolve_path "$paths_chrY_dir")"
META_DIR="$(resolve_path "$paths_meta_dir")"
REPORT_DIR="$(resolve_path "$paths_report_dir")"
WORK_DIR="$(resolve_path "$paths_work_dir")"
SOURCE_INDEX_DIR="$(resolve_path "$paths_source_index_dir")"
LOG_DIR="$(resolve_path "$paths_log_dir")/chrY"
PATHPHYNDER_HAPLOGROUP_TSV="$(resolve_path "$paths_pathphynder_final_tree_dir")/isogg_haplogroup.tsv"
REFERENCE_TSV="$(resolve_path "$project_reference_tsv")"
RAW_INFO_TSV="$(resolve_path "$project_raw_info_tsv")"
SUPPLEMENTARY_DATA1_XLSX="$(resolve_path "$project_supplementary_data1_xlsx")"
BAMUTIL_BIN="$(resolve_path "$tools_bamutil_bin")"
PYTHON_SCRIPT="$PIPELINE_DIR/python/collect_metadata_report.py"
UPDATE_META_SCRIPT="$PIPELINE_DIR/python/update_meta_info_from_raw.py"
EXTRACT_SCRIPT="$PIPELINE_DIR/script/extract_chrY_one.sh"

mkdir -p "$CHRY_DIR" "$META_DIR" "$REPORT_DIR" "$WORK_DIR" "$SOURCE_INDEX_DIR" "$LOG_DIR"
SUCCESS_LOG="$LOG_DIR/success.log"
FAIL_LOG="$LOG_DIR/fail.log"
LOCK_FILE="$LOG_DIR/.resume.lock"
touch "$SUCCESS_LOG" "$FAIL_LOG"

require_tool() {
  local tool="$1"
  [[ -x "$tool" || -n "$(command -v "$tool" 2>/dev/null)" ]] || {
    echo "Missing required tool: $tool" >&2
    exit 1
  }
}

require_tool "$tools_python_bin"
require_tool "$tools_samtools_bin"
require_tool "$BAMUTIL_BIN"
require_tool "$tools_flock_bin"
require_tool "$tools_parallel_bin"

if [[ "$runtime_run_md5" == "true" ]]; then
  bash "$PIPELINE_DIR/script/md5_check_parallel.sh" \
    --md5-file "$MD5_FILE" \
    --raw-dir "$RAW_DIR" \
    --project-root "$project_base_dir" \
    --data-source "$project_data_source" \
    --report-dir "$REPORT_DIR" \
    --parallel "$tools_parallel_bin" \
    --jobs "$runtime_md5_jobs"
fi

sample_tsv="$WORK_DIR/samples.tsv"
find "$RAW_DIR" -mindepth 2 -maxdepth 4 -name '*.bam' -printf '%f\t%p\n' \
  | sort \
  | awk 'BEGIN{FS=OFS="\t"} {
      sample=$1
      sub(/\.bam$/, "", sample)
      if (!(sample in path) || index($2, "/0-redownload/") > 0) {
        path[sample]=$2
      }
    }
    END {
      for (sample in path) print sample, path[sample]
    }' \
  | sort > "$sample_tsv"

"$tools_parallel_bin" --colsep '\t' -j "$runtime_extract_jobs" --keep-order \
  bash "$PIPELINE_DIR/script/run_extract_with_resume.sh" \
    {1} {2} "$EXTRACT_SCRIPT" "$CHRY_DIR" "$SOURCE_INDEX_DIR" "$LOG_DIR" \
    "$tools_samtools_bin" "$BAMUTIL_BIN" "$runtime_threads" "$runtime_trim_bases" "$runtime_y_chrom_candidates" \
    "$tools_flock_bin" "$LOCK_FILE" "$SUCCESS_LOG" "$FAIL_LOG" \
  :::: "$sample_tsv" || true

"$tools_python_bin" "$PYTHON_SCRIPT" \
  --raw-dir "$RAW_DIR" \
  --meta-dir "$META_DIR" \
  --report-dir "$REPORT_DIR" \
  --chrY-dir "$CHRY_DIR" \
  --reference-tsv "$REFERENCE_TSV" \
  --md5-file "$MD5_FILE" \
  --log-dir "$LOG_DIR" \
  --data-source "$project_data_source" \
  --metadata-and-qc

if [[ "$runtime_update_meta_from_raw_info" == "true" ]]; then
  echo "[$(date -Iseconds)] updating metadata from article tables: raw_info=$RAW_INFO_TSV supplementary_data1=$SUPPLEMENTARY_DATA1_XLSX" >&2
  meta_update_args=(
    --info "$META_DIR/info.tsv"
    --raw-info "$RAW_INFO_TSV"
    --supplementary-xlsx "$SUPPLEMENTARY_DATA1_XLSX"
    --qc-report "$REPORT_DIR/meta_raw_info_qc.tsv"
  )
  if [[ -s "$PATHPHYNDER_HAPLOGROUP_TSV" ]]; then
    meta_update_args+=(--isogg-haplogroup "$PATHPHYNDER_HAPLOGROUP_TSV")
  fi
  "$tools_python_bin" "$UPDATE_META_SCRIPT" "${meta_update_args[@]}"
fi

if [[ "$runtime_run_pathphynder" == "true" ]]; then
  bash "$PIPELINE_DIR/pipe/run_pathphynder.sh" "$CONFIG"
fi
