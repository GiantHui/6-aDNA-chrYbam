#!/usr/bin/env bash
set -euo pipefail

sample="${1:?sample required}"
bam="${2:?bam required}"
place_script="${3:?place script required}"
tree_file="${4:?tree file required}"
tree_prefix="${5:?tree prefix required}"
out_dir="${6:?out dir required}"
log_dir="${7:?log dir required}"
conda_bin="${8:?conda required}"
conda_env="${9:?conda env required}"
reference="${10:?reference required}"
haplogroups="${11:?haplogroups required}"
filtering_mode="${12:?filtering mode required}"
max_tolerance="${13:?max tolerance required}"
base_quality="${14:?base quality required}"
mismatch_threshold="${15:?mismatch threshold required}"
flock_bin="${16:?flock required}"
lock_file="${17:?lock file required}"
success_log="${18:?success log required}"
fail_log="${19:?fail log required}"
no_placement_log="${20:?no placement log required}"

mkdir -p "$(dirname "$success_log")" "$(dirname "$fail_log")" "$(dirname "$no_placement_log")"
touch "$success_log" "$fail_log" "$no_placement_log"

if awk -v s="$sample" 'BEGIN{done=1} $1==s {done=0; exit} END{exit done}' "$success_log"; then
  echo "[$(date -Iseconds)] skip pathPhynder completed $sample"
  exit 0
fi

if awk -v s="$sample" 'BEGIN{done=1} $1==s {done=0; exit} END{exit done}' "$no_placement_log"; then
  echo "[$(date -Iseconds)] skip pathPhynder no-placement $sample"
  exit 0
fi

set +e
bash "$place_script" \
    --sample "$sample" \
    --bam "$bam" \
    --tree "$tree_file" \
    --prefix "$tree_prefix" \
    --out-dir "$out_dir" \
    --log-dir "$log_dir" \
    --conda "$conda_bin" \
    --env "$conda_env" \
    --reference "$reference" \
    --haplogroups "$haplogroups" \
    --filtering-mode "$filtering_mode" \
    --max-tolerance "$max_tolerance" \
    --base-quality "$base_quality" \
    --mismatch-threshold "$mismatch_threshold"
status=$?
set -e

if [[ "$status" -eq 0 ]]; then
  "$flock_bin" "$lock_file" bash -c 'printf "%s\t%s\n" "$1" "$(date -Iseconds)" >> "$2"' _ "$sample" "$success_log"
elif [[ "$status" -eq 3 ]]; then
  "$flock_bin" "$lock_file" bash -c 'printf "%s\t%s\t%s\n" "$1" "$(date -Iseconds)" "NO_BEST_NODE" >> "$2"' _ "$sample" "$no_placement_log"
  echo "[$(date -Iseconds)] no pathPhynder placement $sample" >&2
  exit 0
else
  "$flock_bin" "$lock_file" bash -c 'printf "%s\n" "$1" >> "$2"' _ "$sample" "$fail_log"
  echo "[$(date -Iseconds)] failed pathPhynder $sample" >&2
  exit 1
fi
