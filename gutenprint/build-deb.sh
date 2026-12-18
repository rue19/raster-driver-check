#!/bin/bash
# Build the Debian 5.3.4 snapshot (as the gutenprint-printer-app snap does),
# unpatched (/h/gutenprint/deb) and with the ported whole-line patch.
set -eu
for v in deb deb-patched; do
  [ -x /work/gp-$v/lib/cups/filter/rastertogutenprint.5.3 ] && { echo "gp-$v cached"; continue; }
  rm -rf /tmp/gp-$v && cp -a /h/gutenprint/deb /tmp/gp-$v && cd /tmp/gp-$v
  if [ $v = deb-patched ]; then patch -p1 < /h/gutenprint/rastertogutenprint-whole-lines-debian-5.3.4.patch; fi
  ./configure -q --prefix=/work/gp-$v --with-cups --disable-shared --enable-static \
    --disable-nls --without-gimp2 --disable-libgutenprintui2 --disable-samples --disable-escputil \
    --disable-test --disable-testpattern --without-doc --disable-cups-ppds >/tmp/cfg-$v.log 2>&1 || { tail -20 /tmp/cfg-$v.log; exit 1; }
  make -s -j$(nproc) >/tmp/make-$v.log 2>&1 || { grep -m5 -i "error" /tmp/make-$v.log; exit 1; }
  grep -i "rastertogutenprint.c.*warning" /tmp/make-$v.log || true
  make -s install >/tmp/inst-$v.log 2>&1 || { tail -10 /tmp/inst-$v.log; exit 1; }
  mkdir -p /work/gp-$v/lib/cups/filter /work/gp-$v/lib/cups/driver
  cp /usr/lib/cups/filter/rastertogutenprint.5.3 /work/gp-$v/lib/cups/filter/
  cp /usr/lib/cups/driver/gutenprint.5.3 /work/gp-$v/lib/cups/driver/
  echo "gp-$v built"
done
