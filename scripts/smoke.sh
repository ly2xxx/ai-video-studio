#!/usr/bin/env bash
# Makes one film with the offline models, through the address that people use, and fetches it.
#
#   scripts/smoke.sh [address]        http://localhost:8090 when there is none
#
# It needs curl and jq. When the studio asks for a token, put it in STUDIO_API_TOKEN.
set -euo pipefail

studio=${1:-http://localhost:8090}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# The token comes from a file, so that no list of processes shows it.
umask 077
if [ -n "${STUDIO_API_TOKEN:-}" ]; then
  printf 'header = "Authorization: Bearer %s"\n' "$STUDIO_API_TOKEN" > "$work/curlrc"
else
  : > "$work/curlrc"
fi
api() { curl --config "$work/curlrc" --silent --show-error --fail-with-body --max-time 30 "$@"; }

curl --silent --show-error --fail --output "$work/page" "$studio/"
grep --quiet 'id="root"' "$work/page" || { echo "there is no studio at $studio"; exit 1; }

echo "Snails sleep for up to three years. They wake when it rains." > "$work/snails.txt"
run=$(api "$studio/api/runs" --form 'brief=A calm film about sleeping snails' --form "files=@$work/snails.txt" \
  --form script_profile=mock --form video_profile=mock --form auto_approve_script=true | jq --raw-output .id)
echo "run $run"

for _ in $(seq 90); do
  status=$(api "$studio/api/runs/$run" | jq --raw-output .run.status)
  case $status in
    completed | failed | cancelled | human_takeover | stopped_without_render) break ;;
  esac
  sleep 2
done
echo "status $status"
[ "$status" = completed ] || { api "$studio/api/runs/$run" | jq .; exit 1; }

# The link leads straight to the storage, as it does for a browser.
film=$(api "$studio/api/runs/$run/film" | jq --raw-output .video_url)
curl --silent --show-error --fail --max-time 60 --output "$work/film.mp4" "$film"
[ "$(head -c 8 "$work/film.mp4" | tail -c 4)" = ftyp ] || { echo "what came isn't a film"; exit 1; }
echo "film $(wc -c < "$work/film.mp4") bytes"
