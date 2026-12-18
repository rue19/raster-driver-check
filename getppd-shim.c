/*
 * LD_PRELOAD shim for running filters without cupsd: cupsGetPPD() and
 * cupsGetPPD2() return a temporary copy of $PPD (callers may unlink it).
 *
 * Build: cc -shared -fPIC -o getppd-shim.so getppd-shim.c
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static const char *
copy_ppd(void)
{
  static char	path[64];
  const char	*src = getenv("PPD");
  FILE		*in, *out;
  char		buf[8192];
  size_t	n;
  int		fd;

  if (!src || (in = fopen(src, "rb")) == NULL)
    return (NULL);

  strcpy(path, "/tmp/getppd-XXXXXX");
  if ((fd = mkstemp(path)) < 0 || (out = fdopen(fd, "wb")) == NULL)
  {
    fclose(in);
    return (NULL);
  }

  while ((n = fread(buf, 1, sizeof(buf), in)) > 0)
    fwrite(buf, 1, n, out);

  fclose(in);
  fclose(out);

  return (path);
}

const char *cupsGetPPD(const char *name) { (void)name; return (copy_ppd()); }
const char *cupsGetPPD2(void *http, const char *name) { (void)http; (void)name; return (copy_ppd()); }
