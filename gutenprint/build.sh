#!/bin/bash
# Build Gutenprint 5.3.5 vanilla and with zdohnal's rastertogutenprint patch.
set -eu
for v in vanilla patched; do
  [ -x /work/gp-$v/lib/cups/filter/rastertogutenprint.5.3 ] && { echo "gp-$v cached"; continue; }
  rm -rf /tmp/gp-$v && mkdir -p /tmp/gp-$v && tar -C /tmp/gp-$v --strip-components=1 -xJf /h/gutenprint/gutenprint-5.3.5.tar.xz
  mkdir -p /work/gp-$v/lib/cups && cd /tmp/gp-$v
  if [ $v = patched ]; then patch -p1 < /h/gutenprint/zdohnal-rastertogutenprint.patch; fi
  ./configure -q --prefix=/work/gp-$v --with-cups --disable-shared --enable-static \
    --disable-nls --without-gimp2 --disable-libgutenprintui2 --disable-samples --disable-escputil \
    --disable-test --disable-testpattern --without-doc --disable-cups-ppds >/tmp/cfg-$v.log 2>&1 || { tail -20 /tmp/cfg-$v.log; exit 1; }
  make -s -j$(nproc) >/tmp/make-$v.log 2>&1 || { grep -m5 -i error /tmp/make-$v.log; tail -5 /tmp/make-$v.log; exit 1; }
  make -s install >/tmp/inst-$v.log 2>&1 || { tail -10 /tmp/inst-$v.log; exit 1; }
  mkdir -p /work/gp-$v/lib/cups/filter /work/gp-$v/lib/cups/driver
  cp /usr/lib/cups/filter/rastertogutenprint.5.3 /work/gp-$v/lib/cups/filter/
  cp /usr/lib/cups/driver/gutenprint.5.3 /work/gp-$v/lib/cups/driver/
  echo "gp-$v: $(ls /work/gp-$v/lib/cups/filter/ /work/gp-$v/lib/cups/driver/ | tr '\n' ' ')"
done
