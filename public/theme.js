// Apply the stored choice before the first paint, including on auth routes.
try {
  const theme = localStorage.getItem("theme");
  document.documentElement.classList.toggle(
    "dark",
    theme
      ? theme === "dark"
      : matchMedia("(prefers-color-scheme: dark)").matches,
  );
} catch {
  document.documentElement.classList.toggle(
    "dark",
    matchMedia("(prefers-color-scheme: dark)").matches,
  );
}

// The parser runs this script before the stylesheet and entry module.
// Start only the unfiltered project List here. The module checks the scope
// again and consumes this response once, including any HTTP failure.
{
  const list = /^\/projects\/([1-9]\d{0,9})\/list$/.exec(location.pathname);
  if (list && !location.search) {
    const scope = "list:" + list[1] + ":1";
    const response = fetch("/api/state", {
      signal: AbortSignal.timeout(60000),
      headers: {
        "X-Karya": "1",
        "X-Karya-Boot": "1",
        "X-Karya-View": scope,
      },
    });
    response.catch(() => {}); // Boot may still be downloading on rejection.
    window.karyaList = { scope, response };
  }
}
