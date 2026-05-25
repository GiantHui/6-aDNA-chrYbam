#!/usr/bin/env bash
set -euo pipefail

CONFIG_FILE="${1:?Usage: source script/load_config.sh conf/Config.yaml}"

trim() {
  local value="$1"
  value="${value%%#*}"
  value="$(printf '%s' "$value" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
  value="${value%\"}"
  value="${value#\"}"
  value="${value%\'}"
  value="${value#\'}"
  value="$(printf '%s' "$value" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
  printf '%s' "$value"
}

section=""
while IFS= read -r line || [[ -n "$line" ]]; do
  [[ -z "${line//[[:space:]]/}" || "$line" =~ ^[[:space:]]*# ]] && continue
  if [[ "$line" =~ ^([A-Za-z0-9_]+):[[:space:]]*$ ]]; then
    section="${BASH_REMATCH[1]}"
    continue
  fi
  if [[ "$line" =~ ^[[:space:]]{2}([A-Za-z0-9_]+):[[:space:]]*(.*)$ ]]; then
    key="${BASH_REMATCH[1]}"
    value="$(trim "${BASH_REMATCH[2]}")"
    var="${section}_${key}"
    printf -v "$var" '%s' "$value"
    export "$var"
  fi
done < "$CONFIG_FILE"

resolve_path() {
  local path="${1:?path required}"
  if [[ "$path" = /* ]]; then
    printf '%s\n' "$path"
  else
    printf '%s/%s\n' "$project_base_dir" "$path"
  fi
}
