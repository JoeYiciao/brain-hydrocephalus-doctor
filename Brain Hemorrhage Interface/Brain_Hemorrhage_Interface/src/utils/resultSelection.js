export const getResultFileName = (resultPath) => {
  const normalized = String(resultPath || "").trim();
  if (!normalized) return null;
  const filename = normalized.split(/[\\/]/).pop();
  return filename?.endsWith(".json") ? filename : null;
};

export const findPreferredResultFile = (files, resultPath) => {
  const preferredName = getResultFileName(resultPath);
  if (!preferredName) return null;
  return files.some((file) => file?.name === preferredName)
    ? preferredName
    : null;
};
