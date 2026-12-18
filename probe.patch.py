# Add read-size counters to _cupsRasterReadPixels() in a CUPS 2.4 tree.
import sys
p = sys.argv[1] + "/cups/raster-stream.c"
s = open(p).read()
hook = '''
/* raster-driver-check probe: count reads by size, report at exit */
static unsigned long probe_whole, probe_multi, probe_partial;
static unsigned probe_bpl;
static void probe_report(void)
{
  const char *path = getenv("RASTER_PROBE");
  FILE *fp;
  if (path && (fp = fopen(path, "w")) != NULL)
  {
    fprintf(fp, "whole=%lu multi=%lu partial=%lu bpl=%u\\n", probe_whole, probe_multi, probe_partial, probe_bpl);
    fclose(fp);
  }
}
static void probe_count(unsigned len, unsigned bpl)
{
  static int registered = 0;
  if (!registered) { registered = 1; atexit(probe_report); }
  probe_bpl = bpl;
  if (bpl && len == bpl) probe_whole ++;
  else if (bpl && len % bpl == 0) probe_multi ++;
  else probe_partial ++;
}

'''
anchor = "unsigned\t\t\t\t/* O - Number of bytes read */\n_cupsRasterReadPixels("
assert s.count(anchor) == 1, "anchor"
s = s.replace(anchor, hook + anchor)
call = '  DEBUG_printf(("_cupsRasterReadPixels(r=%p, p=%p, len=%u)", (void *)r, (void *)p, len));\n'
assert s.count(call) == 1, "call"
s = s.replace(call, call + "\n  if (r) probe_count(len, r->header.cupsBytesPerLine);\n")
open(p, "w").write(s)
