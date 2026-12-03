#!/usr/bin/env bash
# Download the round-2 subset of AI Hub "재활용품 분류 및 선별 데이터" (dataset 232).
# Run in Git Bash (Windows; or double-click scripts/download_aihub_recycle.bat) or Linux/macOS.
#
#   export AIHUB_APIKEY='your key from AI Hub 마이페이지'
#   export AIHUB_DATASETKEY='number after dataSetSn= in the dataset page URL'
#   bash scripts/download_aihub_recycle.sh labels   # all TL/VL label zips (~1 GB)
#   bash scripts/download_aihub_recycle.sh images   # Validation 1.영상추출 images (~16 GB)
#   bash scripts/download_aihub_recycle.sh extra    # VS_2 직접촬영 styrofoam + vinyl (~21 GB)
#
# The official aihubshell deletes a partial download when the connection drops, so each
# file key is requested separately and finished keys are skipped on the next run.
# Files land in $AIHUB_DIR (default C:/data/aihub_recycle), outside OneDrive.
set -uo pipefail
: "${AIHUB_APIKEY:?set AIHUB_APIKEY first}"
: "${AIHUB_DATASETKEY:?set AIHUB_DATASETKEY first}"
DIR="${AIHUB_DIR:-/c/data/aihub_recycle}"

case "${1:-}" in
  labels) KEYS="$(seq 482479 482506) $(seq 482535 482562)" ;;  # TL_* and VL_*
  images) KEYS="$(seq 482507 482519)" ;;                       # VS_1.영상추출_*
  extra)  KEYS="482529 482528" ;;                              # VS_2.직접촬영 비닐 (8 GB) first, then 스티로폼 (13 GB)
  *) echo "usage: $0 labels|images|extra"; exit 1 ;;
esac

mkdir -p "$DIR/.done"
cd "$DIR"
[ -s aihubshell ] || curl -sSL -o aihubshell https://api.aihub.or.kr/api/aihubshell.do
# Leftovers of an interrupted web download (.irx temp files, empty zips).
find . \( -name '*.irx*' -o \( -name '*.zip' -size 0 \) \) -delete

failed=()
for key in $KEYS; do
  if [ -f ".done/$key" ]; then echo "skip $key (already downloaded)"; continue; fi
  rm -f download.tar
  echo "=== file key $key ==="
  bash aihubshell -mode d -datasetkey "$AIHUB_DATASETKEY" -filekey "$key" -aihubapikey "$AIHUB_APIKEY" 2>&1 | tee .done/last.log
  if grep -q "병합이 완료" .done/last.log; then
    touch ".done/$key"
  else
    failed+=("$key")
    echo "!!! $key failed - run this script again to retry"
  fi
done

echo
if [ ${#failed[@]} -eq 0 ]; then
  echo "All files for '$1' downloaded to $DIR"
else
  echo "Failed keys: ${failed[*]} - run the same command again (finished files are skipped)."
  exit 1
fi
