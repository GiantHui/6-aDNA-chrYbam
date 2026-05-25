#!/usr/bin/env bash
set -euo pipefail

sample="${1:?sample required}"
bam="${2:?bam required}"
extract_script="${3:?extract script required}"
out_dir="${4:?out dir required}"
index_dir="${5:?index dir required}"
log_dir="${6:?log dir required}"
samtools_bin="${7:?samtools required}"
bamutil_bin="${8:?bamutil required}"
threads="${9:?threads required}"
trim_bases="${10:?trim bases required}"
chrom_candidates="${11:?chrom candidates required}"
flock_bin="${12:?flock required}"
lock_file="${13:?lock file required}"
success_log="${14:?success log required}"
fail_log="${15:?fail log required}"

if awk -v s="$sample" 'BEGIN{done=1} $1==s {done=0; exit} END{exit done}' "$success_log"; then
  echo "[$(date -Iseconds)] skip completed $sample"
  exit 0
fi

if bash "$extract_script" \
    --sample "$sample" \
    --bam "$bam" \
    --out-dir "$out_dir" \
    --index-dir "$index_dir" \
    --log-dir "$log_dir" \
    --samtools "$samtools_bin" \
    --bamutil "$bamutil_bin" \
    --threads "$threads" \
    --trim-bases "$trim_bases" \
    --chrom-candidates "$chrom_candidates"; then
  "$flock_bin" "$lock_file" bash -c 'printf "%s\t%s\n" "$1" "$(date -Iseconds)" >> "$2"' _ "$sample" "$success_log"
else
  "$flock_bin" "$lock_file" bash -c 'printf "%s\n" "$1" >> "$2"' _ "$sample" "$fail_log"
  echo "[$(date -Iseconds)] failed $sample" >&2
  exit 1
fi
