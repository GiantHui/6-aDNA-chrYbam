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

CHRY_DIR="$(resolve_path "$paths_chrY_dir")"
PATHPHYNDER_DIR="$(resolve_path "$paths_pathphynder_dir")"
PATHPHYNDER_FINAL_TREE_DIR="$(resolve_path "$paths_pathphynder_final_tree_dir")"
PATHPHYNDER_WORK_DIR="$(resolve_path "$paths_pathphynder_work_dir")"
REPORT_DIR="$(resolve_path "$paths_report_dir")"
BASE_LOG_DIR="$(resolve_path "$paths_log_dir")"
LOG_DIR="$BASE_LOG_DIR/pathphynder"
TREE_FILE="$(resolve_path "$pathphynder_tree_file")"
PREPARED_TREE_FILE="$(resolve_path "$pathphynder_prepared_tree_file")"
SOURCE_TREE_VCF="$(resolve_path "$pathphynder_source_tree_vcf")"
TREE_VCF="$(resolve_path "$pathphynder_tree_vcf")"
BRANCHES_FILE="$(resolve_path "$pathphynder_branches_file")"
TREE_PREFIX="$(resolve_path "$pathphynder_tree_prefix")"
PLACEMENT_TREE_PREFIX="../../tree_data/$(basename "$TREE_PREFIX")"
HAPLOGROUPS="$(resolve_path "$pathphynder_haplogroups")"
REFERENCE="$(resolve_path "$pathphynder_reference")"
PREPARE_SCRIPT="$PIPELINE_DIR/script/pathphynder_prepare.sh"
PLACE_SCRIPT="$PIPELINE_DIR/script/pathphynder_place_one.sh"
RESUME_SCRIPT="$PIPELINE_DIR/script/run_pathphynder_with_resume.sh"
FINAL_TREE_SCRIPT="$PIPELINE_DIR/script/pathphynder_build_final_tree.sh"
RENAME_TREE_SCRIPT="$PIPELINE_DIR/python/rename_newick_tips.py"
RENAME_VCF_SCRIPT="$PIPELINE_DIR/python/rename_vcf_samples_from_tree.py"
AGGREGATE_SCRIPT="$PIPELINE_DIR/python/aggregate_pathphynder_results.py"
NO_PLACEMENT_REPORT_SCRIPT="$PIPELINE_DIR/python/report_pathphynder_no_placement.py"

mkdir -p "$PATHPHYNDER_DIR" "$PATHPHYNDER_FINAL_TREE_DIR" "$PATHPHYNDER_WORK_DIR" "$REPORT_DIR" "$BASE_LOG_DIR" "$LOG_DIR" "$(dirname "$BRANCHES_FILE")" "$(dirname "$TREE_PREFIX")"

SUCCESS_LOG="$LOG_DIR/success.log"
FAIL_LOG="$LOG_DIR/fail.log"
NO_PLACEMENT_LOG="$BASE_LOG_DIR/no_placement.log"
LOCK_FILE="$LOG_DIR/.resume.lock"
touch "$SUCCESS_LOG" "$FAIL_LOG" "$NO_PLACEMENT_LOG"

require_tool() {
  local tool="$1"
  [[ -x "$tool" || -n "$(command -v "$tool" 2>/dev/null)" ]] || {
    echo "Missing required tool: $tool" >&2
    exit 1
  }
}

require_tool "$tools_conda_bin"
require_tool "$tools_parallel_bin"
require_tool "$tools_flock_bin"

"$tools_conda_bin" run -n "$tools_pathphynder_env" pathPhynder --version >/dev/null
"$tools_conda_bin" run -n "$tools_pathphynder_env" phynder -h >/dev/null

"$tools_python_bin" "$RENAME_TREE_SCRIPT" \
  --input "$TREE_FILE" \
  --output "$PREPARED_TREE_FILE" \
  --mode "$pathphynder_tree_label_transform"

"$tools_python_bin" "$RENAME_VCF_SCRIPT" \
  --tree "$PREPARED_TREE_FILE" \
  --vcf "$SOURCE_TREE_VCF" \
  --output "$TREE_VCF"

if [[ "$runtime_pathphynder_prepare" == "true" ]]; then
  bash "$PREPARE_SCRIPT" \
    --tree "$PREPARED_TREE_FILE" \
    --vcf "$TREE_VCF" \
    --branches "$BRANCHES_FILE" \
    --prefix "$TREE_PREFIX" \
    --haplogroups "$HAPLOGROUPS" \
    --conda "$tools_conda_bin" \
    --env "$tools_pathphynder_env"
fi

sample_tsv="$PATHPHYNDER_WORK_DIR/y_bam_samples.tsv"
find "$CHRY_DIR/bam" -maxdepth 1 -type f -name '*.Y.bam' -printf '%f\t%p\n' \
  | sort \
  | awk 'BEGIN{FS=OFS="\t"} {sample=$1; sub(/\.Y\.bam$/, "", sample); print sample, $2}' \
  > "$sample_tsv"

"$tools_parallel_bin" --colsep '\t' -j "$runtime_pathphynder_jobs" --keep-order \
  bash "$RESUME_SCRIPT" \
    {1} {2} "$PLACE_SCRIPT" "$PREPARED_TREE_FILE" "$PLACEMENT_TREE_PREFIX" "$PATHPHYNDER_DIR/placements" "$LOG_DIR" \
    "$tools_conda_bin" "$tools_pathphynder_env" "$REFERENCE" "$HAPLOGROUPS" "$pathphynder_filtering_mode" \
    "$runtime_pathphynder_max_tolerance" "$runtime_pathphynder_base_quality" "$runtime_pathphynder_mismatch_threshold" \
    "$tools_flock_bin" "$LOCK_FILE" "$SUCCESS_LOG" "$FAIL_LOG" "$NO_PLACEMENT_LOG" \
  :::: "$sample_tsv" || true

bash "$FINAL_TREE_SCRIPT" \
  --placements-dir "$PATHPHYNDER_DIR/placements" \
  --final-dir "$PATHPHYNDER_FINAL_TREE_DIR" \
  --tree "$PREPARED_TREE_FILE" \
  --prefix "$TREE_PREFIX" \
  --conda "$tools_conda_bin" \
  --env "$tools_pathphynder_env"

"$tools_python_bin" "$AGGREGATE_SCRIPT" \
  --placements-dir "$PATHPHYNDER_DIR/placements" \
  --final-dir "$PATHPHYNDER_FINAL_TREE_DIR" \
  --success-log "$SUCCESS_LOG" \
  --no-placement-log "$NO_PLACEMENT_LOG" \
  --fail-log "$FAIL_LOG"

"$tools_python_bin" "$NO_PLACEMENT_REPORT_SCRIPT" \
  --no-placement-log "$NO_PLACEMENT_LOG" \
  --fail-log "$FAIL_LOG" \
  --pathphynder-log-dir "$LOG_DIR" \
  --bam-dir "$CHRY_DIR/bam" \
  --samtools "$tools_samtools_bin" \
  --output-tsv "$REPORT_DIR/PATHPHYNDER_NO_PLACEMENT.tsv" \
  --summary-txt "$REPORT_DIR/PATHPHYNDER_NO_PLACEMENT.summary.txt"

echo "[$(date -Iseconds)] pathPhynder batch done success_log=$SUCCESS_LOG fail_log=$FAIL_LOG"
