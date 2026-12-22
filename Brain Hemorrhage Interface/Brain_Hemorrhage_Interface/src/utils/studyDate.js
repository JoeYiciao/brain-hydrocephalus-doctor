const DISPLAY_OPTIONS = {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
};

const parseLocalizedTimestamp = (value) => {
  const localizedMatch = String(value).match(
    /^(\d{4})[/-](\d{1,2})[/-](\d{1,2})\s*(上午|下午)?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?$/,
  );
  if (!localizedMatch) return null;

  const [, year, month, day, meridiem, sourceHour, minute, second = "0"] = localizedMatch;
  let hour = Number(sourceHour);
  if (meridiem === "上午" && hour === 12) hour = 0;
  if (meridiem === "下午" && hour < 12) hour += 12;
  return new Date(
    Number(year),
    Number(month) - 1,
    Number(day),
    hour,
    Number(minute),
    Number(second),
  );
};

export const formatStudyDate = (value, locale) => {
  if (!value) return "";

  const directDate = new Date(value);
  const parsedDate = Number.isNaN(directDate.getTime())
    ? parseLocalizedTimestamp(value)
    : directDate;
  if (!parsedDate || Number.isNaN(parsedDate.getTime())) return String(value);

  return parsedDate.toLocaleString(locale, DISPLAY_OPTIONS);
};
