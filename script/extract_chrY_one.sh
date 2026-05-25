#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: extract_chrY_one.sh --sample SAMPLE --bam BAM --out-dir DIR --index-dir DIR --log-dir DIR --samtools SAMTOOLS --bamutil BAMUTIL --threads N --trim-bases N --chrom-candidates Y,chrY"
}

sample=""
bam=""
out_dir=""
index_dir=""
log_dir=""
samtools_bin=""
bamutil_bin=""
threads="1"
trim_bases="10"
chrom_candidates="Y,chrY"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --sample) sample="$2"; shift 2 ;;
    --bam) bam="$2"; shift 2 ;;
    --out-dir) out_dir="$2"; shift 2 ;;
    --index-dir) index_dir="$2"; shift 2 ;;
    --log-dir) log_dir="$2"; shift 2 ;;
    --samtools) samtools_bin="$2"; shift 2 ;;
    --bamutil) bamutil_bin="$2"; shift 2 ;;
    --threads) threads="$2"; shift 2 ;;
    --trim-bases) trim_bases="$2"; shift 2 ;;
    --chrom-candidates) chrom_candidates="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ -n "$sample" && -n "$bam" && -n "$out_dir" && -n "$index_dir" && -n "$log_dir" && -n "$samtools_bin" && -n "$bamutil_bin" ]] || {
  usage >&2
  exit 2
}

mkdir -p "$out_dir" "$index_dir" "$log_dir"
mkdir -p "$out_dir/bam" "$out_dir/stat"
sample_log="$log_dir/${sample}.extract_chrY.log"
exec > >(tee -a "$sample_log") 2>&1

echo "[$(date -Iseconds)] start $sample"
"$samtools_bin" quickcheck -v "$bam"

chrom=""
IFS=',' read -r -a candidates <<< "$chrom_candidates"
for candidate in "${candidates[@]}"; do
  if "$samtools_bin" view -H "$bam" | awk -v c="$candidate" '$1=="@SQ" {for(i=1;i<=NF;i++) if($i=="SN:" c) found=1} END{exit found ? 0 : 1}'; then
    chrom="$candidate"
    break
  fi
done
[[ -n "$chrom" ]] || { echo "No Y chromosome name found in BAM header"; exit 1; }

source_index="$index_dir/${sample}.source.bam.bai"
if [[ ! -s "$source_index" ]]; then
  "$samtools_bin" index -@ "$threads" -o "$source_index" "$bam"
fi

tmp_bam="$out_dir/${sample}.Y.tmp.bam"
trim_bam="$out_dir/${sample}.Y.trim.tmp.bam"
out_bam="$out_dir/bam/${sample}.Y.bam"
"$samtools_bin" view -@ "$threads" -X -b -F 0x4 -o "$tmp_bam" "$bam" "$source_index" "$chrom"
"$bamutil_bin" trimBam "$tmp_bam" "$trim_bam" "$trim_bases"
"$samtools_bin" sort -@ "$threads" -o "$out_bam" "$trim_bam"
rm -f "$tmp_bam" "$trim_bam"
"$samtools_bin" index -@ "$threads" -o "$out_dir/bam/${sample}.Y.bam.bai" "$out_bam"
"$samtools_bin" flagstat -@ "$threads" "$out_bam" > "$out_dir/stat/${sample}.Y.flagstat"
"$samtools_bin" idxstats "$out_bam" > "$out_dir/stat/${sample}.Y.idxstats"
"$samtools_bin" stats "$out_bam" > "$out_dir/stat/${sample}.Y.stats"
echo "[$(date -Iseconds)] done $sample chrom=$chrom trim_bases=$trim_bases output=$out_bam"
