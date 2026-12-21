function formatter(
  locale: string | undefined,
  options: Intl.DateTimeFormatOptions,
) {
  let format: Intl.DateTimeFormat;
  return (value: Date | number) =>
    (format ??= new Intl.DateTimeFormat(locale, options)).format(value);
}
const dateFormat = formatter("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
});
export const weekday = formatter("en-GB", { weekday: "short" });
export const deadlineTime = formatter(undefined, {
  hour: "2-digit",
  minute: "2-digit",
});
export const date = (n: number) => dateFormat(n * 1000);
