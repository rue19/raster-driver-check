#!/bin/bash
# Prints an A4 page with default settings on one printer of each Gutenprint
# model, and compares output byte for byte:
#   stock driver, libcups 2.4.20   (reference)
#   stock driver, libcups $NEW     (default: master)
#   patched driver, libcups $NEW
#
# usage: a4.sh [JOBS] < list of "family driver", see gutenprint/models.txt
# Output: family|driver|raster width|driver width|stock|patched
# Needs /work/gp-deb-patched from build-deb.sh. The stock driver is Ubuntu's.
export D=/usr/lib/cups/driver/gutenprint.5.3 F=/usr/lib/cups/filter/rastertogutenprint.5.3
export PD=/work/gp-deb-patched/lib/cups/driver/gutenprint.5.3
export P=/work/gp-deb-patched/lib/cups/filter/rastertogutenprint.5.3 OLD=2.4.20 NEW=${NEW:-master}
one(){ fam=$1; d=$2; t=$(mktemp -d); cd $t
 end(){ cd /; rm -rf $t; }
 $D cat "gutenprint.5.3://$d/expert" > p.ppd 2>/dev/null; $PD cat "gutenprint.5.3://$d/expert" > p2.ppd 2>/dev/null
 [ -s p.ppd ] || { echo "$fam|$d|no PPD"; end; return; }
 grep -qE '^\*PageSize A4/' p.ppd || { echo "$fam|$d|no A4"; end; return; }
 timeout 60 cupsfilter -p p.ppd -o PageSize=A4 -m application/vnd.cups-raster /usr/share/cups/data/default-testpage.pdf > r.ras 2>/dev/null
 [ -s r.ras ] || { echo "$fam|$d|no raster"; end; return; }
 run(){ LD_LIBRARY_PATH=/work/libs/$2 PPD=$4 timeout 100 $1 1 user title 1 PageSize=A4 < r.ras > $3 2>e.$3 || echo " exit=$?"; }
 r1=$(run $F $OLD old p.ppd); r2=$(run $F $NEW new p.ppd); r3=$(run $P $NEW pat p2.ppd)
 cm(){ cmp -s old $1 && echo same || echo "differs ($(stat -c%s old) B -> $(stat -c%s $1) B)"; }
 w=$(sed -n 's/.*cupsWidth = //p' e.old | head -1); a=$(sed -n 's/.*adjusted_width = //p' e.old | head -1)
 echo "$fam|$d|$w|$a|$(cm new)$r1$r2|$(cm pat)$r3"; end; }
export -f one; xargs -P ${1:-$(nproc)} -L1 bash -c 'one $0 $1'
