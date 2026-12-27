#!/bin/bash
# Build libcups for each revision in /w/src into /w/libs, and the PPD shim.
set -u
build() {
  [ -e "/w/libs/$1/libcups.so.2" ] && return
  cp -r "/w/src/$1" "/tmp/$1" && cd "/tmp/$1" || return 1
  { ./configure -q --disable-dbus --with-tls=gnutls --disable-static &&
    make -s -C cups -j"$(( ($(nproc) + 3) / 4 ))" libcups.so.2 libcupsimage.so.2; } >"/tmp/$1.log" 2>&1 ||
    { echo "libcups $1: build failed"; tail -20 "/tmp/$1.log"; return 1; }
  # Rename at the end, so that an interrupted build is not taken for a good one
  rm -rf "/w/libs/$1.tmp" "/w/libs/$1" && mkdir "/w/libs/$1.tmp" &&
    cp -a cups/libcups.so* cups/libcupsimage.so* "/w/libs/$1.tmp/" && mv "/w/libs/$1.tmp" "/w/libs/$1"
}
pids=()
for rev in $(printf '%s\n' "$@" | sort -u); do build "$rev" & pids+=($!); done
cc -shared -fPIC -o /w/getppd-shim.so.tmp /h/getppd-shim.c && mv /w/getppd-shim.so.tmp /w/getppd-shim.so || exit 1
for p in "${pids[@]}"; do wait "$p" || exit 1; done
