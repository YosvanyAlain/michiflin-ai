"use strict";
// Pure path helpers. No storage, workers or file processing.
const FileKitPath = (() => {
  function name(value) {
    if (
      typeof value !== "string" ||
      !value ||
      value === "." ||
      value === ".." ||
      /[\/\\\u0000-\u001f\u007f]/.test(value) ||
      new TextEncoder().encode(value).length > 255
    ) {
      throw new Error("invalid_name");
    }
    return value;
  }

  function path(value, rootAllowed = true) {
    if (typeof value !== "string") throw new Error("invalid_path");
    if (value === "" && rootAllowed) return "";
    if (!value.startsWith("/") || value.endsWith("/") || value.includes("//"))
      throw new Error("invalid_path");
    value.slice(1).split("/").forEach(name);
    return value;
  }

  const parent = (value) => value.slice(0, value.lastIndexOf("/"));
  const base = (value) => value.slice(value.lastIndexOf("/") + 1);
  const child = (folder, filename) => path(folder) + "/" + name(filename);
  const within = (value, root) =>
    value === root || value.startsWith(root + "/");
  return { name, path, parent, base, child, within };
})();
