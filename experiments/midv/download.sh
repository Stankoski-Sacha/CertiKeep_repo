#!/usr/bin/env bash
# Download the MIDV-2020 sample used by the ID experiment (experiments/midv/).
#
# MIDV-2020 (https://arxiv.org/abs/2107.00396, CC BY-SA 2.5) has 10 types of mock identity
# documents x 100 documents, as photos, scans and video, with every text field labelled.
# The archives are uncompressed tar files on the authors' FTP server; they are streamed and only
# the annotations and the sampled images are kept (~0.5 GB instead of ~6 GB); the labels come from templates.tar.
#
# Sample (see sample.py, keep both in sync):
#   photos: documents 03 24 46 62 81 of every type  (projective distortion, text background,
#           outdoors, highlight, low light; iPhone XR and Samsung S10)
#   scans:  documents 10 30 50 70 90 of every type  (upright scans)
#   srb_passport photos 00-99 (the 100 IDs of the first run, ID_SCAN_ANALYSIS.md)
#
# Usage: bash experiments/midv/download.sh            -> experiments/midv/data/ (git-ignored)
set -euo pipefail
BASE=ftp://smartengines.com/midv-2020/dataset
DEST="$(cd "$(dirname "$0")" && pwd)/data"
mkdir -p "$DEST/photo" "$DEST/scan_upright" "$DEST/templates"

# Extract only the files matching the patterns in $2 from the tar stream on stdin into $1.
# GNU tar needs --wildcards; the macOS (bsd) tar matches wildcards by default and has no such option.
extract() {
  if tar --version 2>/dev/null | grep -q GNU; then
    tar -x -C "$1" --wildcards -T "$2"
  else
    tar -x -C "$1" -T "$2"
  fi
}

# Stream archive $1 into extract. curl exit 23 only means tar closed the pipe after the archive's
# end marker (bsd tar does not read the trailing padding), so it is not an error.
fetch() {
  set +o pipefail
  curl -s "$BASE/$1" | extract "$2" "$3"
  local st=("${PIPESTATUS[@]}")
  set -o pipefail
  [ "${st[1]}" -eq 0 ] && { [ "${st[0]}" -eq 0 ] || [ "${st[0]}" -eq 23 ]; }
}

TYPES="alb_id aze_passport esp_id est_id fin_id grc_passport lva_passport rus_internalpassport srb_passport svk_id"

patterns() {  # $1 = list of document numbers
  echo "annotations/*"
  for t in $TYPES; do for n in $1; do echo "images/$t/$n.jpg"; done; done
}

PHOTO_IDS="03 24 46 62 81"
SCAN_IDS="10 30 50 70 90"

if [ -z "$(ls -A "$DEST/photo")" ]; then   # skipped when a previous run already got the photos
  echo "photo.tar (4 GB streamed)..."
  { patterns "$PHOTO_IDS"; echo "images/srb_passport/*.jpg"; } > "$DEST/photo.list"
  fetch photo.tar "$DEST/photo" "$DEST/photo.list"
fi

echo "scan_upright.tar (1.1 GB streamed)..."
patterns "$SCAN_IDS" > "$DEST/scan_upright.list"
fetch scan_upright.tar "$DEST/scan_upright" "$DEST/scan_upright.list"

echo "templates.tar (0.9 GB streamed, labels only)..."
echo "annotations/*" > "$DEST/templates.list"
fetch templates.tar "$DEST/templates" "$DEST/templates.list"

rm -f "$DEST"/*.list
echo "done: $DEST"
