#!/bin/bash
# Gutenprint 5.3.5 vanilla and patched against each libcups build.
set -u
mkdir -p /work/gp-run && cd /work/gp-run
V="${VARIANTS:-vanilla patched}"
D=/work/gp-${V%% *}/lib/cups/driver/gutenprint.5.3
for model in "Canon PIXMA MG5300" "Canon PIXMA G3000" "Canon PIXMA MP280" "Epson Stylus CX3900" "Epson Stylus Photo R220"; do
  uri=$($D list | grep -F "\"$model - CUPS+Gutenprint" | head -1 | cut -d'"' -f2)
  [ -z "$uri" ] && { echo "$model: not found"; continue; }
  k=$(echo "$model" | tr ' ' _)
  $D cat "$uri" > $k.ppd
  cupsfilter -p $k.ppd -m application/vnd.cups-raster /usr/share/cups/data/default-testpage.pdf > $k.ras 2>/dev/null
  line="$model [$OPTS]:"
  for gp in $V; do
    F=/work/gp-$gp/lib/cups/filter/rastertogutenprint.5.3
    rm -f /tmp/probe; RASTER_PROBE=/tmp/probe LD_LIBRARY_PATH=/work/probe PPD=$k.ppd $F 1 u t 1 "$OPTS" < $k.ras > /dev/null 2>&1
    line="$line\n  $gp reads: $(cat /tmp/probe 2>/dev/null)\n   "
    for lib in 2.4.20 2.4.21 2.4.x master; do
      LD_LIBRARY_PATH=/work/libs/$lib PPD=$k.ppd timeout 300 $F 1 u t 1 "$OPTS" < $k.ras > $k.$gp.$lib.out 2>/dev/null
      line="$line $lib=$(stat -c%s $k.$gp.$lib.out)/$(sha256sum < $k.$gp.$lib.out | cut -c1-8)"
    done
  done
  echo -e "$line"
done
