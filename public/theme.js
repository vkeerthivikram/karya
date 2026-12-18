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
