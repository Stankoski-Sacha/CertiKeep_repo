#!/usr/bin/env bash
# Download the MIDV-2020 sample used by the ID experiment (experiments/midv/).
#
# MIDV-2020 (https://arxiv.org/abs/2107.00396, CC BY-SA 2.5) has 10 types of mock identity
# documents x 100 documents, as photos, scans and video, with every text field labelled.
# The archives are uncompressed tar files on the authors' FTP server; they are streamed and only
# the annotations and the sampled images are kept (~0.5 GB instead of ~5 GB).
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
mkdir -p "$DEST/photo" "$DEST/scan_upright"

TYPES="alb_id aze_passport esp_id est_id fin_id grc_passport lva_passport rus_internalpassport srb_passport svk_id"

patterns() {  # $1 = list of document numbers
  echo "annotations/*"
  for t in $TYPES; do for n in $1; do echo "images/$t/$n.jpg"; done; done
}

PHOTO_IDS="03 24 46 62 81"
SCAN_IDS="10 30 50 70 90"

echo "photo.tar (4 GB streamed)..."
{ patterns "$PHOTO_IDS"; echo "images/srb_passport/*.jpg"; } > "$DEST/photo.list"
curl -s "$BASE/photo.tar" | tar -x -C "$DEST/photo" --wildcards -T "$DEST/photo.list"

echo "scan_upright.tar (1.1 GB streamed)..."
patterns "$SCAN_IDS" > "$DEST/scan_upright.list"
curl -s "$BASE/scan_upright.tar" | tar -x -C "$DEST/scan_upright" --wildcards -T "$DEST/scan_upright.list"

rm -f "$DEST"/*.list
echo "done: $DEST"
