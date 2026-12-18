#!/bin/bash
# Build libcups.so.2 and libcupsimage.so.2 for each CUPS source tree
# mounted at /src/cups-<name>, into /work/libs/<name>.
set -eu
for src in /src/cups-*; do
  name=${src#/src/cups-}
  [ -e /work/libs/$name/libcups.so.2 ] && { echo "libs/$name: cached"; continue; }
  rm -rf /tmp/b-$name && cp -a $src /tmp/b-$name && cd /tmp/b-$name
  ./configure -q --disable-dbus --with-tls=gnutls --disable-static >/dev/null
  make -s -C cups -j$(nproc) libcups.so.2 libcupsimage.so.2 >/tmp/make-$name.log 2>&1 || { tail -20 /tmp/make-$name.log; exit 1; }
  mkdir -p /work/libs/$name
  cp -a cups/libcups.so* cups/libcupsimage.so* /work/libs/$name/
  echo "libs/$name: built from $(cd $src && git describe --tags --always 2>/dev/null || echo ?)"
done
