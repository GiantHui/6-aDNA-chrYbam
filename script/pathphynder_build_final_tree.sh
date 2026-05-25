#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: pathphynder_build_final_tree.sh --placements-dir DIR --final-dir DIR --tree FILE --prefix PREFIX --conda CONDA --env ENV"
}

placements_dir=""
final_dir=""
tree_file=""
tree_prefix=""
conda_bin=""
conda_env=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --placements-dir) placements_dir="$2"; shift 2 ;;
    --final-dir) final_dir="$2"; shift 2 ;;
    --tree) tree_file="$2"; shift 2 ;;
    --prefix) tree_prefix="$2"; shift 2 ;;
    --conda) conda_bin="$2"; shift 2 ;;
    --env) conda_env="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ -n "$placements_dir" && -n "$final_dir" && -n "$tree_file" && -n "$tree_prefix" && -n "$conda_bin" && -n "$conda_env" ]] || {
  usage >&2
  exit 2
}

[[ -d "$placements_dir" ]] || { echo "Missing placements directory: $placements_dir" >&2; exit 1; }
[[ -s "$tree_file" ]] || { echo "Missing tree file: $tree_file" >&2; exit 1; }
[[ -s "${tree_prefix}.edge_df.txt" ]] || { echo "Missing pathPhynder edge table: ${tree_prefix}.edge_df.txt" >&2; exit 1; }

results_dir="$final_dir/results_folder"
mkdir -p "$results_dir"
rm -f "$results_dir"/*.best_node_info.txt "$results_dir"/*.best_path_report.txt

count=0
while IFS= read -r best_node; do
  sample="$(basename "$best_node" .best_node_info.txt)"
  best_path="$(dirname "$best_node")/${sample}.best_path_report.txt"
  if [[ -s "$best_path" ]]; then
    cp "$best_node" "$results_dir/"
    cp "$best_path" "$results_dir/"
    count=$((count + 1))
  else
    echo "Skipping $sample: missing $best_path" >&2
  fi
done < <(find "$placements_dir" -path '*/results_folder/*.best_node_info.txt' -type f | sort)

[[ "$count" -gt 0 ]] || { echo "No pathPhynder best-node results found under $placements_dir" >&2; exit 1; }

prefix_rel="$(realpath --relative-to "$final_dir" "$tree_prefix")"
tree_rel="$(realpath --relative-to "$final_dir" "$tree_file")"

(
  cd "$final_dir"
  "$conda_bin" run -n "$conda_env" Rscript \
    /home/liuyunhui/miniconda3/envs/pathPhynder/lib/R/library/pathphynder/R/addAncToTree.R \
    "$tree_rel" \
    "results_folder" \
    "$prefix_rel"
)

[[ -s "$results_dir/final_tree.nwk" ]] || { echo "Final tree was not created: $results_dir/final_tree.nwk" >&2; exit 1; }
echo "[$(date -Iseconds)] built combined pathPhynder tree with $count samples: $results_dir/final_tree.nwk"
