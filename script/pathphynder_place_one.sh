#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: pathphynder_place_one.sh --sample SAMPLE --bam BAM --tree FILE --prefix PREFIX --out-dir DIR --log-dir DIR --conda CONDA --env ENV --reference FILE --haplogroups FILE --filtering-mode MODE --max-tolerance N --base-quality N --mismatch-threshold FLOAT"
}

sample=""
bam=""
tree_file=""
tree_prefix=""
out_dir=""
log_dir=""
conda_bin=""
conda_env=""
reference=""
haplogroups=""
filtering_mode="default"
max_tolerance="100"
base_quality="20"
mismatch_threshold="0.7"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --sample) sample="$2"; shift 2 ;;
    --bam) bam="$2"; shift 2 ;;
    --tree) tree_file="$2"; shift 2 ;;
    --prefix) tree_prefix="$2"; shift 2 ;;
    --out-dir) out_dir="$2"; shift 2 ;;
    --log-dir) log_dir="$2"; shift 2 ;;
    --conda) conda_bin="$2"; shift 2 ;;
    --env) conda_env="$2"; shift 2 ;;
    --reference) reference="$2"; shift 2 ;;
    --haplogroups) haplogroups="$2"; shift 2 ;;
    --filtering-mode) filtering_mode="$2"; shift 2 ;;
    --max-tolerance) max_tolerance="$2"; shift 2 ;;
    --base-quality) base_quality="$2"; shift 2 ;;
    --mismatch-threshold) mismatch_threshold="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ -n "$sample" && -n "$bam" && -n "$tree_file" && -n "$tree_prefix" && -n "$out_dir" && -n "$log_dir" && -n "$conda_bin" && -n "$conda_env" && -n "$reference" && -n "$haplogroups" ]] || {
  usage >&2
  exit 2
}

[[ -s "$bam" ]] || { echo "Missing BAM: $bam" >&2; exit 1; }
[[ -s "$tree_file" ]] || { echo "Missing tree file: $tree_file" >&2; exit 1; }
[[ -s "$reference" ]] || { echo "Missing reference: $reference" >&2; exit 1; }
[[ -s "$haplogroups" ]] || { echo "Missing haplogroup SNP file: $haplogroups" >&2; exit 1; }

sample_out_dir="$out_dir/$sample"
mkdir -p "$sample_out_dir" "$log_dir"
sample_log="$log_dir/${sample}.pathphynder.log"
exec > >(tee -a "$sample_log") 2>&1

echo "[$(date -Iseconds)] start pathPhynder sample=$sample bam=$bam"
cd "$sample_out_dir"
"$conda_bin" run -n "$conda_env" pathPhynder \
  -s all \
  -i "$tree_file" \
  -p "$tree_prefix" \
  -b "$bam" \
  -o "$sample" \
  -r "$reference" \
  -G "$haplogroups" \
  -m "$filtering_mode" \
  -t "$max_tolerance" \
  -q "$base_quality" \
  -c "$mismatch_threshold"

if [[ ! -s "results_folder/${sample}.best_node_info.txt" || ! -s "results_folder/${sample}.best_path_report.txt" ]]; then
  echo "[$(date -Iseconds)] no placement for $sample: missing best-node output, likely insufficient derived SNPs" >&2
  exit 3
fi

echo "[$(date -Iseconds)] done pathPhynder sample=$sample out_dir=$sample_out_dir"
