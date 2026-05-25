#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: pathphynder_prepare.sh --tree FILE --vcf FILE --branches FILE --prefix PREFIX --haplogroups FILE --conda CONDA --env ENV"
}

tree_file=""
tree_vcf=""
branches_file=""
tree_prefix=""
haplogroups=""
conda_bin=""
conda_env=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tree) tree_file="$2"; shift 2 ;;
    --vcf) tree_vcf="$2"; shift 2 ;;
    --branches) branches_file="$2"; shift 2 ;;
    --prefix) tree_prefix="$2"; shift 2 ;;
    --haplogroups) haplogroups="$2"; shift 2 ;;
    --conda) conda_bin="$2"; shift 2 ;;
    --env) conda_env="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ -n "$tree_file" && -n "$tree_vcf" && -n "$branches_file" && -n "$tree_prefix" && -n "$haplogroups" && -n "$conda_bin" && -n "$conda_env" ]] || {
  usage >&2
  exit 2
}

[[ -s "$tree_file" ]] || { echo "Missing tree file: $tree_file" >&2; exit 1; }
[[ -s "$tree_vcf" ]] || { echo "Missing tree VCF: $tree_vcf" >&2; exit 1; }
[[ -s "$haplogroups" ]] || { echo "Missing haplogroup SNP file: $haplogroups" >&2; exit 1; }

mkdir -p "$(dirname "$branches_file")" "$(dirname "$tree_prefix")"
work_dir="$(dirname "$(dirname "$tree_prefix")")"
prefix_name="$(basename "$tree_prefix")"

echo "[$(date -Iseconds)] phynder branch SNP extraction"
"$conda_bin" run -n "$conda_env" phynder -B -o "$branches_file" "$tree_file" "$tree_vcf"

echo "[$(date -Iseconds)] pathPhynder prepare"
(
  cd "$work_dir"
  "$conda_bin" run -n "$conda_env" pathPhynder \
    -s prepare \
    -i "$tree_file" \
    -p "$prefix_name" \
    -f "$branches_file" \
    -G "$haplogroups"
)

[[ -s "$work_dir/tree_data/${prefix_name}.sites.bed" ]] || {
  echo "pathPhynder prepare did not create expected file: $work_dir/tree_data/${prefix_name}.sites.bed" >&2
  exit 1
}

echo "[$(date -Iseconds)] pathPhynder prepare done prefix=$tree_prefix"
