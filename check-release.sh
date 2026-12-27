#!/bin/bash
# Compare printer driver output between two CUPS versions.
#
# usage: ./check-release.sh [-c CUPS_REPO] [-p PAGE_CHECK] [-j JOBS] OLD NEW
#
# OLD and NEW are git revisions in CUPS_REPO (default: ~/openprinting/cups).
# Exit status: 0 no new differences, 1 driver output changed, 2 something
# could not be tested. The report is work/release/OLD-NEW/report.md.
set -eu
trap 'echo "check-release.sh: failed" >&2; exit 2' ERR
cd "$(dirname "$0")"
cups=~/openprinting/cups page_check= jobs=$(( ($(nproc) + 1) / 2 ))
while getopts c:p:j: o; do case $o in
  c) cups=$OPTARG;; p) page_check=$(realpath "$OPTARG");; j) jobs=$OPTARG;; *) exit 2;;
esac; done
shift $((OPTIND - 1))
[ $# = 2 ] || { sed -n '4s/^# //p' "$0" >&2; exit 2; }

w=$PWD/work/release
mkdir -p "$w/src" "$w/libs"
old=$(git -C "$cups" rev-parse --short=12 "$1^{commit}") || exit 2
new=$(git -C "$cups" rev-parse --short=12 "$2^{commit}") || exit 2
out=$w/$(echo "$1-$2" | tr -c 'A-Za-z0-9._\n-' _)
mkdir -p "$out"
# Several checks can run at the same time, but they share libs
exec 9>"$w/lock"; flock 9
for rev in $old $new; do
  [ -e "$w/libs/$rev/libcups.so.2" ] && continue
  rm -rf "$w/src/$rev"; mkdir -p "$w/src/$rev"
  git -C "$cups" archive "$rev" | tar -x -C "$w/src/$rev"
done

run=(docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp
     --tmpfs /tmp:size=8g,exec -v "$PWD:/h:ro" -v "$w:/w" -v "$out:/out")
[ -z "$page_check" ] || run+=(-v "$page_check:/page-check:ro")
"${run[@]}" raster-driver-check bash /h/release/build.sh "$old" "$new" 9>&- || exit 2
rm -rf "$w/src"
flock -u 9
exec "${run[@]}" raster-driver-check python3 /h/release/gate.py \
  --jobs "$jobs" "$old" "$1" "$new" "$2"
