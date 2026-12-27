#!/usr/bin/python3
"""Run raster drivers with two libcups builds and compare their output.

Runs in the container, see check-release.sh. Each test is a driver, a PPD and
job options. The raster is made once, so only libcups differs between runs.
"""

import argparse, collections, fnmatch, glob, gzip, hashlib, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE      = os.path.dirname(os.path.abspath(__file__))
WORK      = "/w"
FILTERS   = "/usr/lib/cups/filter"
TESTPAGE  = "/usr/share/cups/data/default-testpage.pdf"
PAGES     = "/tmp/pages.pdf"    # Several pages, made from pages.ps
GUTENPRINT_XML = "/usr/share/gutenprint/5.3/xml"

Test = collections.namedtuple("Test", "name filter ppd document options")


# hpcups writes the current time to the output
TIMES = re.compile(rb'(?<=Job Start Time: )[^"]*|(?<=; )\d\d-\d\d-\d{4}(?=")|(?<=JobAcct4=)\d{14}|(?<=TIMESTAMP=)\d{14}')


class NotTested(Exception):
    pass


def lines(path):
    with open(path) as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]


def read_ppd(src):
    if src.startswith("/"):
        with (gzip.open if src.endswith(".gz") else open)(src, "rb") as f:
            return f.read()
    if ".drv/" in src:
        with open(f"/tmp/drv/{src}", "rb") as f:
            return f.read()
    prog = f"/usr/lib/cups/driver/{src.split(':')[0]}"
    return subprocess.run([prog, "cat", src], capture_output=True, timeout=60).stdout


def compile_drv(drv):
    os.makedirs(f"/tmp/drv/{drv}")
    subprocess.run(["ppdc", "-d", f"/tmp/drv/{drv}", f"/usr/share/cups/drv/{drv}"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)


def load_tests():
    tests = []
    for line in lines(f"{HERE}/cases.txt"):
        flt, ppd, options = line.split()
        for o in options.split(","):
            name = f"{flt} {re.sub(r'^.*(/model/|//)', '', ppd)} {o}"
            opts = [] if o == "default" else o.split("+")
            doc = PAGES if "pages" in opts else TESTPAGE
            tests.append(Test(name, flt, ppd, doc, [o for o in opts if o != "pages"]))
    return tests


def run_driver(test, tmp, lib, out):
    """Returns the exit status and the hash of the output."""
    env = {
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C", "TMPDIR": tmp,
        "PPD": f"{tmp}/ppd", "PRINTER": "test", "DEVICE_URI": "file:///dev/null",
        "CONTENT_TYPE": "application/vnd.cups-raster", "FINAL_CONTENT_TYPE": "printer/test",
        "CUPS_SERVERBIN": "/usr/lib/cups", "CUPS_DATADIR": "/usr/share/cups", "CUPS_SERVERROOT": "/etc/cups",
        "LD_LIBRARY_PATH": f"{WORK}/libs/{lib}",
        # epson-escpr-wrapper asks cupsd for the PPD
        "LD_PRELOAD": f"{WORK}/getppd-shim.so",
    }
    with open(f"{tmp}/ras", "rb") as i, open(out, "wb") as o, open(f"{out}.err", "wb") as e:
        try:
            rc = subprocess.run([f"{FILTERS}/{test.filter}", "1", "user", "title", "1", " ".join(test.options)],
                                stdin=i, stdout=o, stderr=e, env=env, timeout=100).returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
    with open(out, "rb") as f:
        data = f.read()
    # Only in the PJL header, the rest is binary data
    return rc, hashlib.sha256(TIMES.sub(b"", data[:4096]) + data[4096:]).hexdigest()


def page_check(test, tmp, out, png=None):
    """Decodes the page and compares it with the raster. Only for ESC/P2."""
    m = re.match(r"gutenprint\.5\.3://(escp2-[^/]+)", test.ppd)
    if not m or not os.path.exists("/page-check"):
        return None
    cmd = ["/page-check", GUTENPRINT_XML, m[1], f"{tmp}/ras", out] + ([png] if png else [])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=100)
    except subprocess.TimeoutExpired:
        return "ERROR timeout"
    return r.stdout.strip() or "ERROR page-check failed"


def run_test(test, old, new):
    """Returns (status, details)."""
    tmp = f"/tmp/t/{hashlib.md5(test.name.encode()).hexdigest()}"
    os.makedirs(tmp)
    try:
        ppd = read_ppd(test.ppd)
        if not ppd.startswith(b"*PPD-Adobe"):
            raise NotTested("no PPD")
        for o in test.options:
            key, value = o.split("=")
            if not re.search(rf"^\*{key} {re.escape(value)}[/:]".encode(), ppd, re.M):
                raise NotTested(f"the PPD doesn't have {o}")
        with open(f"{tmp}/ppd", "wb") as f:
            f.write(ppd)

        opts = [a for o in test.options for a in ("-o", o)]
        with open(f"{tmp}/ras", "wb") as f:
            subprocess.run(["cupsfilter", "-p", f"{tmp}/ppd", *opts, "-m", "application/vnd.cups-raster", test.document],
                           stdout=f, stderr=subprocess.DEVNULL, timeout=100)
        if not os.path.getsize(f"{tmp}/ras"):
            raise NotTested("can't make the raster")

        a, b = f"{tmp}/old", f"{tmp}/new"
        # SpliX fails sometimes with any libcups, so try again
        for _ in range(3):
            rc, base = run_driver(test, tmp, old, a)
            if rc == 0 and os.path.getsize(a):
                break
        if rc != 0 or not os.path.getsize(a):
            raise NotTested(f"fails with the old version too (exit {rc}, {os.path.getsize(a)} bytes)")
        rc, h = run_driver(test, tmp, new, b)
        if rc == 0 and h == base:
            return "same", ""
        # Is it libcups, or does the output change from run to run?
        olds, news = {base}, {(rc, h)}
        for _ in range(2):
            olds.add(run_driver(test, tmp, old, f"{tmp}/again")[1])
            news.add(run_driver(test, tmp, new, f"{tmp}/again"))
        if len(olds) > 1 or (0, base) in news:
            return "random", "output is different from run to run"

        details = f"exit {rc}, {os.path.getsize(a)} -> {os.path.getsize(b)} bytes"
        png = f"/out/pages/{re.sub(r'[^A-Za-z0-9._=+-]+', '_', test.name)}.png"
        after = page_check(test, tmp, b, png)
        if after:
            details += f"; page before: {page_check(test, tmp, a)}; page after: {after}"
        return "changed", details
    except NotTested as e:
        return "error", str(e)
    except (OSError, subprocess.SubprocessError) as e:
        return "error", f"{type(e).__name__}: {e}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--jobs", type=int, default=8)
    for a in ("old", "old_name", "new", "new_name"):
        p.add_argument(a)
    args = p.parse_args()
    start = time.monotonic()

    tests = load_tests()
    known = [[s.strip() for s in l.split("|", 1)] for l in lines(f"{HERE}/known.txt")]
    shutil.rmtree("/out/pages", ignore_errors=True)
    os.makedirs("/out/pages")
    subprocess.run(["gs", "-q", "-dBATCH", "-dNOPAUSE", "-sDEVICE=pdfwrite", "-sPAPERSIZE=letter",
                    "-o", PAGES, f"{HERE}/pages.ps"], check=True)
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(compile_drv, sorted({t.ppd.split("/")[0] for t in tests if ".drv/" in t.ppd})))
        results = list(pool.map(lambda t: run_test(t, args.old, args.new), tests))

    groups = collections.defaultdict(list)
    used = set()
    for test, (status, details) in zip(tests, results):
        if status == "changed":
            for pattern, reason in known:
                if fnmatch.fnmatchcase(test.name, pattern):
                    status, details = "known", f"{reason}; {details}"
                    used.add(pattern)
                    break
        groups[status].append((test.name, details))

    n = {s: len(groups[s]) for s in ("same", "changed", "known", "random", "error")}
    result = "FAIL" if n["changed"] else "INCOMPLETE" if n["error"] else "PASS"
    md = [f"# {result}: CUPS {args.old_name} ({args.old}) -> {args.new_name} ({args.new})", "",
          f"{len(tests)} tests: {n['same']} same output, {n['changed']} changed, {n['known']} known, "
          f"{n['random']} can't be compared, {n['error']} not tested. {time.monotonic() - start:.0f} s.", ""]
    for status, title in (("changed", "Changed"), ("error", "Not tested"), ("known", "Known differences"),
                          ("random", "Can't be compared")):
        if groups[status]:
            md += [f"## {title}", "", "| Test | Details |", "|---|---|"]
            md += [f"| {name} | {details} |" for name, details in groups[status]] + [""]
    stale = [pattern for pattern, _ in known if pattern not in used]
    if stale:
        md += ["## Known differences that didn't happen", ""] + [f"- {s}" for s in stale] + [""]
    with open("/out/report.md", "w") as f:
        f.write("\n".join(md))
    print("\n".join(md))
    sys.exit({"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[result])


if __name__ == "__main__":
    main()
