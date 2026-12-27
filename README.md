# raster-driver-check

Checks whether CUPS raster printer drivers produce the same output with
different libcups versions, to catch regressions like
[OpenPrinting/cups#1857](https://github.com/OpenPrinting/cups/issues/1857)
before users do.

The driver binaries are the distribution's own (Ubuntu 24.04 packages); only
libcups changes. Each driver filter that calls `cupsRasterReadPixels()` gets
the same CUPS raster input (the CUPS test page rendered for one of its PPDs)
once per libcups build via `LD_LIBRARY_PATH`, and the output is compared
byte for byte with the first (baseline) build.

A probe build of libcups (2.4.20 plus a counter in `_cupsRasterReadPixels()`)
also records how each driver calls `cupsRasterReadPixels()`: one whole line
per call, several lines, or partial lines. Drivers that only read one whole
line per call were never affected by #1857.

## Checking a CUPS version

```sh
docker build -t raster-driver-check .
./check-release.sh -c ~/cups v2.4.20 origin/2.4.x
```

This compares driver output with two CUPS revisions and exits with 0 if there
are no new differences, 1 if the output of some driver changed, and 2 if
something could not be tested. The report is in `work/release/OLD-NEW/`.

Tests are in `release/cases.txt`. Differences we know about are in
`release/known.txt`, they don't fail the check. Now it's Gutenprint, which is
broken with CUPS 2.4.21 and later without the whole-line patch (see below).
While a test is listed there, a new problem in it is not noticed.

Some tests print four different pages (`release/pages.ps`), also two-sided if
the driver can, to catch problems which start after the first page.

`-p` is for the `page-check` tool, which decodes ESC/P2 pages and saves
pictures of them. It is not published yet. Without it, only bytes are compared.
It checks all pages: their number, order, content and position.
`release/pages-selftest.sh` runs it on jobs with a missed or extra page, in the
reverse order, and with each page moved by 5 mm more.

## Comparing all versions

```sh
docker build -t raster-driver-check .
mkdir -p work
# CUPS source trees to compare, one per /src/cups-<name>
docker run --rm -v $PWD:/h -v $PWD/work:/work \
  -v ~/cups-2.4.20:/src/cups-2.4.20:ro -v ~/cups-2.4.21:/src/cups-2.4.21:ro \
  raster-driver-check /h/build-libs.sh
python3 probe.patch.py <copy of cups-2.4.20>  # then build it into work/probe (see build-libs.sh)
docker run --rm -v $PWD:/h -v $PWD/work:/work raster-driver-check \
  sh -c 'cc -shared -fPIC -o /work/getppd-shim.so /h/getppd-shim.c && /h/check.py'
```

Results go to `work/results.md` and `work/results.json`.

`getppd-shim.c` is preloaded so filters that ask cupsd for their PPD
(`epson-escpr-wrapper` calls `cupsGetPPD()`) get `$PPD` instead.

`gutenprint/` builds Gutenprint 5.3.5 from source, unpatched and with the
`rastertogutenprint` whole-line patch from the #1857 thread, and runs both
against each libcups build (`gutenprint/build.sh`, `gutenprint/run.sh`; pass
job options in `OPTS`, e.g. `OPTS=StpiShrinkOutput=Crop`).

## Results (2026-12-18)

libcups builds: v2.4.20 (baseline), v2.4.21, 2.4.x at 2f75b79e6 (with the
#1857 fix), master at 3005f7a98.

| Driver | Reads per call | 2.4.21 | 2.4.x / master |
|---|---|---|---|
| epson-escpr-wrapper (ESC/P-R 1.7.17, 5 models) | multi-line | **broken**: 226 B empty job instead of 308,728 B | identical to 2.4.20 |
| rastertogutenprint 5.3.4 and 5.3.5, default `StpiShrinkOutput=Shrink`, Letter | 1 line | identical | identical |
| rastertogutenprint 5.3.4 and 5.3.5, default `StpiShrinkOutput=Shrink`, A4 | partial lines | **broken** | **still broken** |
| rastertogutenprint 5.3.4 and 5.3.5, `Crop` or `Expand` | partial lines | **broken**: Canon ~8x smaller, Epson ~4x larger | **still broken** |
| rastertogutenprint 5.3.5 + whole-line patch, any setting | 1 line | identical to unpatched on 2.4.20 | identical to unpatched on 2.4.20 |
| hpcups, hpcupsfax, hpcdmfax, c2esp, c2espC, rastertobrlaser, rastertoqpdl, raster2dymolm/lw, rastertoepson, rastertohp, rastertolabel, rastertopclx | 1 line | identical | identical |

The patch doesn't apply to the Debian 5.3.4 snapshot that the
gutenprint-printer-app snap builds (`debian/5.3.4.20220624T01008808d602-4`),
so `gutenprint/rastertogutenprint-whole-lines-debian-5.3.4.patch` is a port
(only `row` is signed there). `gutenprint/build-deb.sh` builds that tree with
and without it; with `Crop`, unpatched 5.3.4 breaks the same way as 5.3.5,
and patched 5.3.4 is byte-identical to unpatched on 2.4.20 on every libcups
build (`VARIANTS="deb deb-patched" gutenprint/run.sh`).

Full tables: `work/results.md`, `work/gutenprint-crop.txt`.
Not covered: `rastertoescpx`, `rastertoptch`, `rastertopwg` (no PPD found);
hpcups DeskJet/OfficeJet output isn't deterministic run to run.

## Gutenprint and A4 (2026-12-26)

The first version of this page said that Gutenprint's default settings are
not affected. That is wrong: I only tested Letter.

`rastertogutenprint` rounds the page width down. For A4 at 600 dpi it uses
4958 pixels, but the raster has 4961, so the end of each line is read
separately. libcups 2.4.21 and later doesn't support that. Which paper sizes
are affected depends on the rounding. With default settings, on Epson L1300
and Canon MG5300, 76 of 194 sizes have different widths and all of them break.
The other 118 are identical.

`gutenprint/a4.sh` prints A4 with default settings on one printer of each
Gutenprint 5.3.4 model (`gutenprint/models.txt`). libcups is 2.4.20 and master
at 4c9379559:

| | Models |
|---|---|
| Have A4 | 386 of 510 |
| Broken on master | 380 (all where the widths differ) |
| Patched driver on master, identical to unpatched on 2.4.20 | 386 |

Results for each model: `gutenprint/a4-results.txt`.
