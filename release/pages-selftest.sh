#!/bin/bash
# Check that page-check finds missed, extra, reordered and moved pages.
# Runs in the container: pages-selftest.sh LIBCUPS_REVISION
cd /tmp || exit 2
/usr/lib/cups/driver/gutenprint.5.3 cat gutenprint.5.3://escp2-l1300/expert > ppd 2>/dev/null
raster() { # VARIANT
  gs -q -dBATCH -dNOPAUSE -sDEVICE=pdfwrite -sPAPERSIZE=letter -o "$1.pdf" -c "/VARIANT ($1) def" -f /h/release/pages.ps
  cupsfilter -p ppd -o PageSize=Letter -m application/vnd.cups-raster "$1.pdf" > "$1.ras" 2>/dev/null
}
check() {
  raster "$1"
  LD_LIBRARY_PATH=/w/libs/$rev PPD=ppd /usr/lib/cups/filter/rastertogutenprint.5.3 1 u t 1 PageSize=Letter < "$1.ras" > "$1.prn" 2>/dev/null
  case $1 in good|blank*) ;; *) rm "$1.ras";; esac
  res=$(/page-check /usr/share/gutenprint/5.3/xml escp2-l1300 good.ras "$1.prn")
  case $1:$res in good:OK*|[!g]*:BAD*|[!g]*:MOVED*) echo "ok    $1: $res";; *) echo "WRONG $1: $res"; return 1;; esac
}
rev=$1 rc=0
check good || rc=1
pids=(); for v in reverse missing blank blankend drift; do check $v & pids+=($!); done
for p in "${pids[@]}"; do wait "$p" || rc=1; done
# Blank pages are good if the raster has them too. The driver prints pages in
# the reverse order, so blankend starts with the blank page.
for v in blank blankend; do
  res=$(/page-check /usr/share/gutenprint/5.3/xml escp2-l1300 $v.ras $v.prn)
  case $res in OK*) echo "ok    $v in both: $res";; *) echo "WRONG $v in both: $res"; rc=1;; esac
done
exit $rc
