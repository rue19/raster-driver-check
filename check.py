#!/usr/bin/python3
"""Run CUPS raster drivers against several libcups builds and compare output.

Each driver filter that calls cupsRasterReadPixels() gets the same CUPS
raster input (a test page rendered for one of its PPDs) once per libcups
build in /work/libs/<name>/, via LD_LIBRARY_PATH.  The driver binary is the
same every time, so any difference in its output comes from libcups.

Output: /work/results.md (Markdown table) and /work/results.json.
"""

import glob, gzip, hashlib, json, os, re, shutil, subprocess, sys

WORK      = "/work"
LIBS      = sorted(os.listdir(f"{WORK}/libs"), key=lambda v: (v == "master", v))
BASELINE  = LIBS[0]
FILTERDIR = "/usr/lib/cups/filter"
TESTPAGE  = os.environ.get("TESTPAGE", "/usr/share/cups/data/default-testpage.pdf")
PER_FILTER = 3
RASTER_MAGIC = {b"RaSt", b"tSaR", b"RaS2", b"2SaR", b"RaS3", b"3SaR", b"UNIRAST\0"[:4]}

# Extra PPDs to always include, by make-and-model regex: printers from the
# OpenPrinting/cups#1857 reports.
WANTED = {
    "rastertogutenprint.5.3": [r"Canon PIXMA MG5300", r"Canon PIXMA G3000", r"Canon PIXMA MP280",
                               r"Epson Stylus CX3900", r"Epson Stylus Photo R220"],
    "epson-escpr-wrapper":    [r"Epson SX620", r"Epson XP-2100", r"Epson L3150"],
    "hpcups":                 [r"LaserJet Pro M1", r"DeskJet 3630", r"OfficeJet Pro 8710"],
}


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, **kw)


def raster_filters():
    """Filters in FILTERDIR that import cupsRasterReadPixels."""
    found = []
    for path in sorted(glob.glob(f"{FILTERDIR}/*")):
        if not os.path.isfile(path) or os.path.islink(path) and not os.path.exists(path):
            continue
        syms = sh(["nm", "-D", path]).stdout.decode(errors="replace")
        if re.search(r"\bU cupsRasterReadPixels\b", syms):
            found.append(os.path.basename(path))
    return found


FILTER_RE = re.compile(r'^\*cupsFilter2?:\s*"([^"]*)"', re.M)
MODEL_RE  = re.compile(r'^\*NickName:\s*"([^"]*)"', re.M)


def ppd_filters(text, filters):
    """Raster filters a PPD uses."""
    used = set()
    for line in FILTER_RE.findall(text):
        prog = line.split()[-1]
        if "vnd.cups-raster" in line and os.path.basename(prog) in filters:
            used.add(os.path.basename(prog))
    return used


def all_ppds(filters):
    """Yield (id, text) for every PPD we can get without cupsd."""
    # Static PPDs
    for path in sorted(glob.glob("/usr/share/ppd/**/*.ppd*", recursive=True) +
                       glob.glob("/usr/share/cups/model/**/*.ppd*", recursive=True)):
        opener = gzip.open if path.endswith(".gz") else open
        with opener(path, "rt", errors="replace") as f:
            yield "file:" + path, f.read()

    # PPDs compiled from .drv files
    out = "/tmp/drvppd"
    for drv in sorted(glob.glob("/usr/share/cups/drv/*.drv")):
        d = f"{out}/{os.path.basename(drv)}"
        os.makedirs(d, exist_ok=True)
        sh(["ppdc", "-d", d, drv])
        for path in sorted(glob.glob(f"{d}/*.ppd")):
            with open(path, errors="replace") as f:
                yield f"drv:{os.path.basename(drv)}/{os.path.basename(path)}", f.read()

    # Dynamic PPD drivers ("driver list" / "driver cat uri")
    for prog in sorted(glob.glob("/usr/lib/cups/driver/*")):
        if os.path.basename(prog).startswith("driverless"):
            continue
        lines = sh([prog, "list"], timeout=120).stdout.decode(errors="replace").splitlines()
        entries = []
        for line in lines:
            m = re.match(r'"([^"]+)"\s+\S+\s+"[^"]*"\s+"([^"]*)"', line)
            if m:
                entries.append(m.groups())
        big = len(entries) > 200
        for uri, model in entries:
            if big:
                # Only the wanted models, plus a few others, from huge lists
                wanted = [r for pats in WANTED.values() for r in pats]
                if not any(re.search(r, model, re.I) for r in wanted) and \
                   hashlib.md5(uri.encode()).hexdigest()[:2] != "00":
                    continue
            text = sh([prog, "cat", uri], timeout=60).stdout.decode(errors="replace")
            if text.startswith("*PPD-Adobe"):
                yield uri, text


def select_ppds(filters):
    chosen = {f: [] for f in filters}
    for pid, text in all_ppds(filters):
        model = (MODEL_RE.findall(text) or [pid])[0]
        for flt in ppd_filters(text, filters):
            want = any(re.search(r, model, re.I) for r in WANTED.get(flt, []))
            if want or len([c for c in chosen[flt] if not c[2]]) < PER_FILTER:
                chosen[flt].append((pid, text, want, model))
    return chosen


def safe(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)[-80:]


def run_filter(flt, ppd, ras, lib, probe=None):
    env = {
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
        "PPD": ppd,
        "CONTENT_TYPE": "application/vnd.cups-raster",
        "FINAL_CONTENT_TYPE": "printer/test",
        "CUPS_SERVERBIN": "/usr/lib/cups",
        "CUPS_DATADIR": "/usr/share/cups",
        "CUPS_SERVERROOT": "/etc/cups",
        "TMPDIR": "/tmp",
        "LANG": "C",
        "DEVICE_URI": "file:///dev/null",
        "PRINTER": "test",
    }
    if lib:
        env["LD_LIBRARY_PATH"] = f"{WORK}/libs/{lib}" if lib != "probe" else f"{WORK}/probe"
    if probe:
        env["RASTER_PROBE"] = probe
    # Filters like epson-escpr-wrapper ask cupsd for the PPD; answer with $PPD
    env["LD_PRELOAD"] = f"{WORK}/getppd-shim.so"
    with open(ras, "rb") as fin:
        try:
            p = subprocess.run([f"{FILTERDIR}/{flt}", "1", "user", "title", "1", ""],
                               stdin=fin, capture_output=True, env=env, timeout=300)
        except subprocess.TimeoutExpired:
            return {"rc": "timeout", "size": 0, "sha": None, "err": ""}
    return {"rc": p.returncode, "size": len(p.stdout),
            "sha": hashlib.sha256(p.stdout).hexdigest()[:16],
            "err": p.stderr.decode(errors="replace")[-400:], "_out": p.stdout}


def main():
    filters = raster_filters()
    print(f"raster filters: {' '.join(filters)}", file=sys.stderr)
    chosen = select_ppds(filters)

    os.makedirs(f"{WORK}/ppd", exist_ok=True)
    os.makedirs(f"{WORK}/ras", exist_ok=True)
    for lib in LIBS:
        os.makedirs(f"{WORK}/out/{lib}", exist_ok=True)

    results = []
    for flt in filters:
        if not chosen[flt]:
            results.append({"filter": flt, "model": "(no PPD found)", "status": "skipped"})
            continue
        for pid, text, _, model in chosen[flt]:
            key = safe(f"{flt}--{model}")
            ppd = f"{WORK}/ppd/{key}.ppd"
            ras = f"{WORK}/ras/{key}.ras"
            with open(ppd, "w") as f:
                f.write(text)
            r = sh(["cupsfilter", "-p", ppd, "-m", "application/vnd.cups-raster", TESTPAGE], timeout=300)
            row = {"filter": flt, "model": model, "ppd": pid, "runs": {}}
            if r.returncode != 0 or r.stdout[:4] not in RASTER_MAGIC:
                row["status"] = "no raster"
                row["note"] = r.stderr.decode(errors="replace")[-300:]
                results.append(row)
                print(f"{flt} / {model}: could not render raster", file=sys.stderr)
                continue
            with open(ras, "wb") as f:
                f.write(r.stdout)

            for lib in LIBS:
                res = run_filter(flt, ppd, ras, lib)
                out = res.pop("_out", b"")
                with open(f"{WORK}/out/{lib}/{key}.out", "wb") as f:
                    f.write(out)
                row["runs"][lib] = res
            # How the driver calls cupsRasterReadPixels(), from the probe build
            row["reads"] = "?"
            if os.path.exists(f"{WORK}/probe/libcups.so.2"):
                probe = "/tmp/raster-probe.txt"
                if os.path.exists(probe):
                    os.unlink(probe)
                run_filter(flt, ppd, ras, "probe", probe)
                if os.path.exists(probe):
                    with open(probe) as f:
                        c = dict(kv.split("=") for kv in f.read().split())
                    kinds = [k for k in ("whole", "multi", "partial") if int(c[k])]
                    row["reads"] = "+".join({"whole": "1 line", "multi": "multi-line", "partial": "partial"}[k] for k in kinds) or "none"
            again = run_filter(flt, ppd, ras, BASELINE)
            again.pop("_out", None)
            row["deterministic"] = again["sha"] == row["runs"][BASELINE]["sha"]

            base = row["runs"][BASELINE]
            if base["rc"] != 0 or base["size"] == 0:
                row["status"] = f"baseline failed (rc={base['rc']})"
            elif not row["deterministic"]:
                row["status"] = "non-deterministic output"
            else:
                row["status"] = "ok"
            results.append(row)
            print(f"{flt} / {model}: " + ", ".join(
                f"{l}={'same' if row['runs'][l]['sha'] == base['sha'] else 'DIFF'}({row['runs'][l]['size']})"
                for l in LIBS), file=sys.stderr)

    with open(f"{WORK}/results.json", "w") as f:
        json.dump({"libs": LIBS, "baseline": BASELINE, "testpage": TESTPAGE, "results": results}, f, indent=1)

    # Markdown table
    md = [f"| Driver filter | Model | Reads per call | " + " | ".join(LIBS) + " |",
          "|---|---|---|" + "---|" * len(LIBS)]
    for row in results:
        if row.get("status") != "ok":
            md.append(f"| `{row['filter']}` | {row['model']} | {row.get('reads', '')} | " + " | ".join([row.get('status', '')] + [""] * (len(LIBS) - 1)) + " |")
            continue
        base = row["runs"][BASELINE]
        cells = []
        for lib in LIBS:
            r = row["runs"][lib]
            if lib == BASELINE:
                cells.append(f"{r['size']} B")
            elif r["rc"] != 0:
                cells.append(f"**rc={r['rc']}**, {r['size']} B")
            elif r["sha"] == base["sha"]:
                cells.append("same")
            else:
                cells.append(f"**differs** ({r['size']} B)")
        md.append(f"| `{row['filter']}` | {row['model']} | {row.get('reads', '?')} | " + " | ".join(cells) + " |")
    with open(f"{WORK}/results.md", "w") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
