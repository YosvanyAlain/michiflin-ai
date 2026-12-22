"use strict";

const FileKitUI = (() => {
  let previewURL = "",
    cancellation = 0;
  function stop() {
    ((cancellation += 1),
      previewURL && URL.revokeObjectURL(previewURL),
      (previewURL = ""));
  }
  function message(error) {
    const code =
      error &&
      ("QuotaExceededError" === error.name ? error.name : error.message);
    return code && has("kit_err_" + code)
      ? t("kit_err_" + code)
      : "string" == typeof code &&
          code.length < 300 &&
          /[ .;,áéíóúñ]/i.test(code)
        ? code
        : t("kit_error");
  }
  function actionButton(label, iconName, handler, disabled = !1, key = "") {
    return h(
      "button",
      {
        class: "chip action",
        type: "button",
        disabled: disabled,
        "data-kit-action": key || null,
        onclick: handler,
      },
      icon(iconName),
      t(label),
    );
  }
  function inputDialog(title, label, initial, callback, help = "") {
    const input = field({
        type: "text",
        value: initial,
        maxlength: "255",
        autocomplete: "off",
      }),
      submit = h(
        "button",
        {
          class: "btn primary",
          type: "button",
          onclick: async () => {
            const value = input.value.trim();
            try {
              (FileKitPath.name(value),
                (submit.disabled = !0),
                closeSheet(),
                await callback(value));
            } catch (error) {
              (toast(message(error), "bad"), (submit.disabled = !1));
            }
          },
        },
        t("confirm"),
      );
    (openSheet(title, [
      help
        ? h(
            "p",
            {
              class: "muted small",
            },
            help,
          )
        : null,
      h(
        "label",
        {
          class: "field-label",
        },
        label,
      ),
      input,
      h(
        "div",
        {
          class: "row end",
        },
        h(
          "button",
          {
            class: "btn ghost",
            onclick: closeSheet,
          },
          t("cancel"),
        ),
        submit,
      ),
    ]),
      setTimeout(() => input.focus(), 50));
  }
  return {
    render: function (main, options = {}) {
      const root = h("div", {
          class: "kit-shell",
          "data-testid": "filekit",
        }),
        tree = h("div", {
          class: "kit-tree",
          role: "region",
          "aria-label": t("kit_tree"),
          tabindex: "0",
        }),
        selectionBar = h("div", {
          class: "kit-selection",
        }),
        tools = h("div", {
          class: "kit-tools",
        }),
        crumbs = h("div", {
          class: "kit-crumbs",
        }),
        preview = h(
          "div",
          {
            class: "kit-preview",
          },
          h(
            "p",
            {
              class: "muted small",
            },
            t("kit_preview_empty"),
          ),
        ),
        status = h("div", {
          class: "kit-status",
          role: "status",
          hidden: !0,
        }),
        note = h("p", {
          class: "kit-note",
        }),
        quotaBox = h("div", {
          class: "chips kit-quota",
        }),
        importHint = h("p", {
          class: "muted small",
        }),
        selected = new Set(),
        mode = "remote";
      let folder = "",
        view = {
          entries: [],
          canUndo: !1,
          canRedo: !1,
        },
        clip = null,
        expanded = new Set([""]),
        busy = !1,
        previewSerial = 0,
        listSerial = 0;
      const isHere = () => root.isConnected,
        within = (value, ancestor) =>
          value === ancestor || value.startsWith(ancestor + "/"),
        byPath = (value) => view.entries.find((entry) => entry.path === value),
        selectedEntries = () => [...selected].map(byPath).filter(Boolean),
        selectionRoots = () =>
          [...selected]
            .sort()
            .filter(
              (value, index, all) =>
                !all.slice(0, index).some((other) => within(value, other)),
            ),
        requireSelection = () =>
          !!selected.size || (toast(t("kit_nothing"), "bad"), !1),
        remote = (action, args = {}) =>
          bridge.call("filekit", {
            action: action,
            ...args,
          }),
        mutate = async (action, args = {}) => remote(action, args),
        work = async (
          task,
          refreshAfter = !0,
          cancellable = !1,
          successKey = "kit_done",
        ) => {
          if (busy) return !1;
          ((busy = !0),
            (status.hidden = !1),
            fill(
              status,
              h("i", {
                class: "spinner",
              }),
              h(
                "span",
                {
                  class: "grow",
                },
                t("kit_working"),
              ),
              cancellable
                ? actionButton(
                    "kit_cancel_work",
                    "close",
                    stop,
                    !1,
                    "cancel-work",
                  )
                : null,
            ),
            drawSelection(),
            drawTools());
          try {
            return (
              await task(),
              isHere() && successKey && toast(t(successKey), "ok"),
              isHere() && refreshAfter && (await refresh().catch(() => {})),
              !0
            );
          } catch (error) {
            return (isHere() && toast(message(error), "bad"), !1);
          } finally {
            ((busy = !1),
              isHere() && ((status.hidden = !0), drawSelection(), drawTools()));
          }
        },
        importMobile = async () => {
          let files;
          try {
            files = await pickFiles(!1);
          } catch (error) {
            return void toast(t("pick_failed"), "bad");
          }
          if (!files || !files.length) return;
          const destination = folder;
          {
            const file = files[0];
            await work(
              () =>
                (async (blob, filename, destination) => {
                  const info = view.key ? view : await remote("list");
                  if (info.partMiB && blob.size > 1048576 * info.partMiB)
                    throw new Error("import_part_limit");
                  const digest = await FileKitCrypto.hashBlob(blob),
                    secret = FileKitCrypto.seal(info.key, digest, "import-digest",
                      ["prepare_import", destination, filename, String(blob.size)]),
                    draft = await remote("prepare_import", {
                      folder: destination,
                      name: filename,
                      size: blob.size,
                      secret: secret,
                    });
                  await sendToChat(blob, filename, draft.caption);
                })(file, file.name, destination),
              !1,
              !1,
              "",
            );
          }
        },
        renameDialog = () => {
          const roots = selectionRoots();
          if (!roots.length) return void toast(t("kit_nothing"), "bad");
          if (1 === roots.length) {
            const entry = byPath(roots[0]);
            return void (
              entry &&
              inputDialog(
                t("kit_rename"),
                t("kit_name"),
                FileKitPath.base(entry.path),
                (name) =>
                  work(() =>
                    mutate("rename", {
                      path: entry.path,
                      name: name,
                    }),
                  ),
              )
            );
          }
          if (roots.length > 1e3) return void toast(t("kit_bulk_limit"), "bad");
          const modeInput = h(
              "select",
              {
                class: "input",
                "data-kit-bulk": "mode",
              },
              h(
                "option",
                {
                  value: "prefix",
                },
                t("kit_bulk_prefix"),
              ),
              h(
                "option",
                {
                  value: "suffix",
                },
                t("kit_bulk_suffix"),
              ),
              h(
                "option",
                {
                  value: "replace",
                },
                t("kit_bulk_replace"),
              ),
              h(
                "option",
                {
                  value: "number",
                },
                t("kit_bulk_number"),
              ),
            ),
            value = field({
              type: "text",
              maxlength: "255",
              autocomplete: "off",
              "data-kit-bulk": "value",
            }),
            find = field({
              type: "text",
              maxlength: "255",
              autocomplete: "off",
              "data-kit-bulk": "find",
            }),
            start = field({
              type: "number",
              min: "0",
              max: "999999",
              step: "1",
              value: "1",
              "data-kit-bulk": "start",
            }),
            findBox = h(
              "div",
              {},
              h(
                "label",
                {
                  class: "field-label",
                },
                t("kit_bulk_find"),
              ),
              find,
            ),
            startBox = h(
              "div",
              {},
              h(
                "label",
                {
                  class: "field-label",
                },
                t("kit_bulk_start"),
              ),
              start,
            ),
            valueLabel = h("label", {
              class: "field-label",
            }),
            preview = h("div", {
              class: "kit-bulk-preview",
              tabindex: "0",
              "aria-label": t("kit_bulk_preview"),
            }),
            warning = h("p", {
              class: "note bad",
              role: "status",
              hidden: !0,
            });
          let plan = [];
          const submit = h(
              "button",
              {
                class: "btn primary",
                type: "button",
                "data-kit-bulk": "submit",
                onclick: async () => {
                  if (submit.disabled) return;
                  const changes = plan.map((item) => ({
                    path: item.path,
                    name: item.name,
                  }));
                  ((submit.disabled = !0),
                    closeSheet(),
                    await work(async () => {
                      (await mutate("rename_many", {
                        changes: changes,
                      }),
                        selected.clear());
                    }));
                },
              },
              t("kit_bulk_apply"),
            ),
            update = () => {
              const kind = modeInput.value;
              ((findBox.hidden = "replace" !== kind),
                (startBox.hidden = "number" !== kind),
                (valueLabel.textContent = t(
                  "replace" === kind
                    ? "kit_bulk_with"
                    : "number" === kind
                      ? "kit_bulk_base"
                      : "kit_bulk_text",
                )),
                (warning.hidden = !0),
                (plan = []));
              try {
                const first = Number(start.value);
                if (("prefix" === kind || "suffix" === kind) && !value.value)
                  throw new Error("kit_bulk_enter");
                if ("replace" === kind && !find.value)
                  throw new Error("kit_bulk_find_required");
                if (
                  "number" === kind &&
                  (!Number.isInteger(first) || first < 0 || first > 999999)
                )
                  throw new Error("kit_bulk_start_invalid");
                const padding = Math.max(
                  3,
                  String(first + roots.length - 1).length,
                );
                for (const [index, source] of roots.entries()) {
                  const entry = byPath(source);
                  if (!entry) throw new Error("kit_err_missing");
                  const original = FileKitPath.base(source),
                    dot =
                      "file" === entry.type ? original.lastIndexOf(".") : -1,
                    hasExt = dot > 0 && dot < original.length - 1,
                    stem = hasExt ? original.slice(0, dot) : original,
                    ext = hasExt ? original.slice(dot) : "",
                    name =
                      "prefix" === kind
                        ? value.value + original
                        : "suffix" === kind
                          ? stem + value.value + ext
                          : "replace" === kind
                            ? original.split(find.value).join(value.value)
                            : value.value +
                              String(first + index).padStart(padding, "0") +
                              ext;
                  (FileKitPath.name(name),
                    plan.push({
                      path: source,
                      name: name,
                      target: FileKitPath.child(
                        FileKitPath.parent(source),
                        name,
                      ),
                    }));
                }
                const changed = plan.filter(
                  (item) => item.path !== item.target,
                );
                if (!changed.length) throw new Error("kit_bulk_no_change");
                const moved = view.entries.filter((entry) =>
                    changed.some((item) => within(entry.path, item.path)),
                  ),
                  old = new Set(moved.map((entry) => entry.path)),
                  taken = new Set(
                    view.entries
                      .filter((entry) => !old.has(entry.path))
                      .map((entry) => entry.path),
                  );
                for (const item of changed)
                  for (const entry of moved) {
                    if (!within(entry.path, item.path)) continue;
                    const target =
                      item.target + entry.path.slice(item.path.length);
                    if (taken.has(target)) throw new Error("kit_err_exists");
                    taken.add(target);
                  }
                (fill(
                  preview,
                  ...plan.map((item) =>
                    h(
                      "div",
                      {
                        class: "kit-bulk-row",
                      },
                      h("span", {}, item.path),
                      h(
                        "span",
                        {
                          "aria-hidden": "true",
                        },
                        " → ",
                      ),
                      h("strong", {}, item.target),
                    ),
                  ),
                ),
                  (submit.disabled = !1));
              } catch (error) {
                const key = error && error.message;
                ((warning.textContent = has(key) ? t(key) : message(error)),
                  (warning.hidden = !1),
                  (submit.disabled = !0),
                  fill(preview));
              }
            };
          for (const input of [modeInput, value, find, start])
            (input.addEventListener("input", update),
              input.addEventListener("change", update));
          (openSheet(t("kit_bulk_title"), [
            h(
              "p",
              {
                class: "muted small",
              },
              t("kit_bulk_hint", {
                n: roots.length,
              }),
            ),
            h(
              "label",
              {
                class: "field-label",
              },
              t("kit_bulk_mode"),
            ),
            modeInput,
            findBox,
            valueLabel,
            value,
            startBox,
            h("h3", {}, t("kit_bulk_preview")),
            preview,
            warning,
            submit,
          ]),
            update());
        },
        drawSelection = () => {
          const members = view.entries.filter(
              (entry) => FileKitPath.parent(entry.path) === folder,
            ),
            selectedHere = members.filter((entry) =>
              selected.has(entry.path),
            ).length,
            check = h("input", {
              type: "checkbox",
              checked: !!members.length && selectedHere === members.length,
              disabled: busy || !members.length,
              "data-kit-action": "select-folder",
              "aria-label": t("kit_select_folder"),
              onchange: (event) => {
                for (const entry of members)
                  event.target.checked
                    ? selected.add(entry.path)
                    : selected.delete(entry.path);
                (drawTree(), drawSelection(), drawTools());
              },
            });
          ((check.indeterminate =
            selectedHere > 0 && selectedHere < members.length),
            fill(
              selectionBar,
              h(
                "label",
                {
                  class: "kit-select-all",
                },
                check,
                h("span", {}, t("kit_select_folder")),
              ),
              actionButton(
                "kit_clear_selection",
                "close",
                () => {
                  (selected.clear(), drawTree(), drawSelection(), drawTools());
                },
                busy || !selected.size,
                "clear-selection",
              ),
              h(
                "small",
                {
                  class: "muted",
                },
                t("kit_selection_scope"),
              ),
            ));
        },
        drawTools = () => {
          selected.size;
          const any = selected.size > 0;
          fill(
            tools,
            h(
              "div",
              {
                class: "kit-actions",
              },
              actionButton(
                "kit_import_remote",
                "plus",
                importMobile,
                busy,
                "import",
              ),
              actionButton(
                "kit_new_folder",
                "folder",
                () =>
                  inputDialog(t("kit_new_folder"), t("kit_name"), "", (name) =>
                    work(() =>
                      mutate("mkdir", {
                        folder: folder,
                        name: name,
                      }),
                    ),
                  ),
                busy,
                "mkdir",
              ),
              actionButton("kit_refresh", "refresh", refresh, busy, "refresh"),
            ),
            h(
              "div",
              {
                class: "kit-actions",
              },
              actionButton(
                "kit_rename",
                "notes",
                renameDialog,
                busy || !any,
                "rename",
              ),
              actionButton(
                "kit_copy",
                "copy",
                () => {
                  requireSelection() &&
                    ((clip = {
                      paths: selectionRoots(),
                      mode: "copy",
                      space: mode,
                    }),
                    toast(t("kit_clip_copy"), "ok"),
                    drawTools());
                },
                busy || !any,
                "copy",
              ),
              actionButton(
                "kit_cut",
                "swap",
                () => {
                  requireSelection() &&
                    ((clip = {
                      paths: selectionRoots(),
                      mode: "move",
                      space: mode,
                    }),
                    toast(t("kit_clip_move"), "ok"),
                    drawTools());
                },
                busy || !any,
                "move",
              ),
              actionButton(
                "kit_paste",
                "clip",
                () => {
                  if (!clip || clip.space !== mode) return;
                  const saved = clip;
                  work(async () => {
                    (await mutate(saved.mode, {
                      paths: saved.paths,
                      folder: folder,
                    }),
                      (clip = null));
                  });
                },
                busy || !clip || clip.space !== mode,
                "paste",
              ),
              actionButton(
                "kit_delete",
                "trash",
                async () => {
                  if (
                    requireSelection() &&
                    (await confirmBox(
                      t("kit_delete"),
                      t("kit_delete_confirm"),
                      t("kit_delete"),
                    ))
                  ) {
                    const paths = selectionRoots();
                    work(async () => {
                      (await mutate("delete", {
                        paths: paths,
                      }),
                        selected.clear());
                    });
                  }
                },
                busy || !any,
                "delete",
              ),
            ),
            h(
              "div",
              {
                class: "kit-actions",
              },
              actionButton(
                "kit_undo",
                "back",
                () => work(() => mutate("undo")),
                busy || !view.canUndo,
                "undo",
              ),
              actionButton(
                "kit_redo",
                "next",
                () => work(() => mutate("redo")),
                busy || !view.canRedo,
                "redo",
              ),
              actionButton(
                "kit_clear_history",
                "trash",
                async () => {
                  (await confirmBox(
                    t("kit_clear_history"),
                    t("kit_clear_confirm"),
                    t("kit_clear_history"),
                  )) && work(() => mutate("clear_history"));
                },
                busy || !(view.canUndo || view.canRedo),
                "clear-history",
              ),
              null,
              actionButton(
                "kit_join_selected",
                "join",
                () => {
                  const entries = selectedEntries();
                  entries.length &&
                  !entries.some((entry) => "file" !== entry.type)
                    ? (() => {
                        const entries = selectedEntries();
                        if (
                          entries.length < 2 ||
                          entries.length > 999 ||
                          entries.some(
                            (entry) =>
                              "file" !== entry.type ||
                              !/\.\d{3}$/.test(entry.path),
                          )
                        )
                          return void toast(
                            t("kit_join_remote_unsupported"),
                            "bad",
                          );
                        const paths = entries.map((entry) => entry.path),
                          suggested = FileKitPath.base(paths[0]).replace(
                            /\.\d{3}$/,
                            "",
                          ),
                          filename = field({
                            type: "text",
                            value: suggested,
                            maxlength: "255",
                          }),
                          hash = field({
                            type: "text",
                            autocomplete: "off",
                            placeholder: t("kit_join_remote_hash"),
                            maxlength: "64",
                          }),
                          destination = folder,
                          submit = h(
                            "button",
                            {
                              class: "btn primary wide",
                              type: "button",
                              "data-kit-action": "run-remote-join",
                              onclick: () => {
                                const name = filename.value.trim(),
                                  digest = hash.value.trim();
                                try {
                                  if (
                                    (FileKitPath.name(name),
                                    digest && !/^[a-f\d]{64}$/i.test(digest))
                                  )
                                    throw new Error("invalid_hash");
                                  const sealed = FileKitCrypto.sealText(
                                    view.key,
                                    JSON.stringify({
                                      sha256: digest,
                                    }),
                                    "join-hash",
                                    ["join_raw", destination, name,
                                     String(paths.length), ...paths],
                                  );
                                  ((hash.value = ""),
                                    closeSheet(),
                                    work(() =>
                                      remote("join_raw", {
                                        paths: paths,
                                        folder: destination,
                                        name: name,
                                        sealed: sealed,
                                      }),
                                    ));
                                } catch (error) {
                                  toast(message(error), "bad");
                                }
                              },
                            },
                            t("kit_join_selected"),
                          );
                        openSheet(t("kit_join_remote_title"), [
                          h(
                            "p",
                            {
                              class: "muted small",
                            },
                            t("kit_join_remote_hint"),
                          ),
                          h(
                            "label",
                            {
                              class: "field-label",
                            },
                            t("kit_name"),
                          ),
                          filename,
                          h(
                            "label",
                            {
                              class: "field-label",
                            },
                            t("kit_join_remote_hash"),
                          ),
                          hash,
                          h(
                            "p",
                            {
                              class: "muted small",
                            },
                            t("kit_join_remote_hash_hint"),
                          ),
                          submit,
                        ]);
                      })()
                    : toast(t("kit_select_file"), "bad");
                },
                busy || !any,
                "join-selected",
              ),
            ),
            h(
              "small",
              {
                class: "muted",
              },
              t("kit_items", {
                n: selected.size,
              }),
            ),
          );
        },
        drawTree = () => {
          const children = new Map();
          for (const entry of view.entries) {
            const parent = FileKitPath.parent(entry.path);
            (children.has(parent) || children.set(parent, []),
              children.get(parent).push(entry));
          }
          for (const list of children.values())
            list.sort((a, b) =>
              a.type === b.type
                ? FileKitPath.base(a.path).localeCompare(
                    FileKitPath.base(b.path),
                    lang(),
                    {
                      numeric: !0,
                    },
                  )
                : "dir" === a.type
                  ? -1
                  : 1,
            );
          const nodes = [],
            visit = (parent, depth) => {
              for (const entry of children.get(parent) || []) {
                const isDir = "dir" === entry.type,
                  name = FileKitPath.base(entry.path),
                  open = expanded.has(entry.path),
                  check = h("input", {
                    type: "checkbox",
                    checked: selected.has(entry.path),
                    "aria-label": t("kit_select", {
                      name: name,
                    }),
                    onchange: (event) => {
                      (event.target.checked
                        ? selected.add(entry.path)
                        : selected.delete(entry.path),
                        drawSelection(),
                        drawTools(),
                        event.currentTarget
                          .closest(".kit-row")
                          .classList.toggle("selected", event.target.checked));
                    },
                  }),
                  toggle = isDir
                    ? h(
                        "button",
                        {
                          class: "kit-toggle",
                          type: "button",
                          "aria-label": `${t(open ? "kit_collapse" : "kit_expand")}: ${name}`,
                          "aria-expanded": String(open),
                          onclick: () => {
                            (open
                              ? expanded.delete(entry.path)
                              : expanded.add(entry.path),
                              drawTree());
                          },
                        },
                        icon(open ? "down" : "next"),
                      )
                    : h("span", {
                        class: "kit-toggle placeholder",
                      }),
                  openItem = h(
                    "button",
                    {
                      class: "kit-item",
                      type: "button",
                      "data-kit-open": entry.path,
                      onclick: () => {
                        isDir
                          ? ((folder = entry.path),
                            expanded.add(entry.path),
                            draw())
                          : showFile(entry);
                      },
                    },
                    icon(isDir ? "folder" : "file"),
                    h(
                      "span",
                      {
                        class: "kit-item-name",
                      },
                      name,
                    ),
                    isDir
                      ? null
                      : h(
                          "small",
                          {
                            class: "muted",
                          },
                          fmtSize(entry.size || 0),
                        ),
                  );
                (nodes.push(
                  h(
                    "div",
                    {
                      class: `kit-row${selected.has(entry.path) ? " selected" : ""}${folder === entry.path ? " current" : ""}`,
                      "data-kit-path": entry.path,
                      style: `padding-inline-start:${16 * Math.min(depth, 12) + 5}px`,
                    },
                    toggle,
                    check,
                    openItem,
                  ),
                ),
                  isDir && open && visit(entry.path, depth + 1));
              }
            };
          (visit("", 0),
            nodes.length ||
              nodes.push(
                h(
                  "p",
                  {
                    class: "kit-empty",
                  },
                  t("kit_empty"),
                ),
              ),
            fill(tree, ...nodes));
        },
        drawQuota = () => {
          // Additive server field (view.quota from "list"): older bots omit
          // it and the row simply stays empty. Numbers are re-validated so a
          // malformed payload can never render NaN or a negative quota.
          const quota = view.quota,
            num = (value) =>
              Number.isFinite(Number(value)) && Number(value) > 0
                ? Number(value)
                : 0;
          if (!quota || "object" != typeof quota) return fill(quotaBox);
          const stored = num(quota.storedBytes),
            maxStored = num(quota.maxStoredBytes),
            entries = num(quota.entries),
            maxEntries = num(quota.maxEntries),
            ops = num(quota.opsToday),
            opsLimit = num(quota.opsLimit),
            warn = (used, max) => max > 0 && used / max >= 0.9,
            chip = (bad, text) =>
              h(
                "span",
                { class: bad ? "chip warn" : "chip" },
                icon("folder"),
                text,
              );
          fill(
            quotaBox,
            chip(
              warn(stored, maxStored),
              maxStored
                ? t("kit_quota_storage", {
                    used: fmtSize(stored),
                    max: fmtSize(maxStored),
                  })
                : t("kit_quota_used", { used: fmtSize(stored) }),
            ),
            maxEntries
              ? chip(
                  warn(entries, maxEntries),
                  t("kit_quota_entries", { n: entries, m: maxEntries }),
                )
              : null,
            opsLimit
              ? chip(
                  warn(ops, opsLimit),
                  t("kit_quota_ops", { n: ops, m: opsLimit }),
                )
              : null,
          );
        },
        draw = () => {
          ((note.textContent = t("kit_remote_note")),
            drawQuota(),
            (importHint.textContent = `${t("kit_import_remote_hint")} ${t(
              "kit_upload_limit",
              {
                n: view.partMiB || 10,
              },
            )}`),
            (() => {
              const parts = folder ? folder.slice(1).split("/") : [],
                nodes = [
                  h(
                    "button",
                    {
                      class: "kit-crumb",
                      onclick: () => {
                        ((folder = ""), draw());
                      },
                    },
                    t("kit_root"),
                  ),
                ];
              let at = "";
              for (const part of parts) {
                at += "/" + part;
                const destination = at;
                nodes.push(
                  h(
                    "span",
                    {
                      "aria-hidden": "true",
                    },
                    "/",
                  ),
                  h(
                    "button",
                    {
                      class: "kit-crumb",
                      onclick: () => {
                        ((folder = destination), draw());
                      },
                    },
                    part,
                  ),
                );
              }
              (fill(crumbs, ...nodes),
                crumbs.setAttribute("aria-label", t("kit_folder")));
            })(),
            drawTree(),
            drawSelection(),
            drawTools());
        },
        refresh = async () => {
          const serial = ++listSerial;
          try {
            const next = await remote("list");
            if (!isHere() || serial !== listSerial) return;
            view = next;
            for (const path of [...selected])
              byPath(path) || selected.delete(path);
            (!folder ||
              (byPath(folder) && "dir" === byPath(folder).type) ||
              (folder = ""),
              draw());
          } catch (error) {
            throw (
              isHere() && serial === listSerial && toast(message(error), "bad"),
              error
            );
          }
        },
        sendDialog = (entry) => {
          const part = field({
              type: "number",
              min: "1",
              max: "100",
              step: "1",
              value: String(view.partMiB || 10),
            }),
            submit = h(
              "button",
              {
                class: "btn primary",
                onclick: () => {
                  const amount = Number(part.value);
                  !Number.isInteger(amount) || amount < 1 || amount > 20
                    ? toast(t("kit_err_invalid_volume"), "bad")
                    : (closeSheet(),
                      work(async () => {
                        (await remote("send", {
                          path: entry.path,
                          partMiB: amount,
                        }),
                          toast(t("kit_queued"), "ok"));
                      }, !1));
                },
              },
              t("kit_send"),
            );
          openSheet(t("kit_send"), [
            h(
              "p",
              {
                class: "muted small",
              },
              t("kit_part_hint", {
                n: view.partMiB || 10,
              }),
            ),
            h(
              "label",
              {
                class: "field-label",
              },
              t("kit_part_size"),
            ),
            part,
            submit,
          ]);
        },
        showFile = async (entry) => {
          const serial = ++previewSerial;
          (previewURL && URL.revokeObjectURL(previewURL),
            (previewURL = ""),
            fill(preview, loading(t("kit_preview"))));
          try {
            let blob, version;
            {
              const reply = FileKitCrypto.replyKey();
              try {
                const result = await remote("read", {
                    path: entry.path,
                    replyKey: reply.publicKey,
                    replyVersion: 2,
                  }),
                  raw = FileKitCrypto.openReply(
                    reply, result.sealed, "read-reply", ["read", entry.path],
                    view.key && view.key.sender);
                ((blob = new Blob([raw], {
                  type: result.mime || mimeOf(entry.path),
                })),
                  raw.fill(0),
                  (version = result.version));
              } finally {
                reply.secretKey.fill(0);
              }
            }
            if (!isHere() || serial !== previewSerial) return;
            const filename = FileKitPath.base(entry.path),
              type = blob.type || mimeOf(filename),
              extType = mimeOf(filename),
              effective = "application/octet-stream" === type ? extType : type,
              controls = h(
                "div",
                {
                  class: "kit-actions",
                },
                actionButton(
                  "kit_send",
                  "send",
                  () => sendDialog(entry),
                  !1,
                  "send",
                ),
              ),
              content = [],
              safeImage = /^image\/(png|jpeg|gif|webp|avif)$/i.test(effective),
              safeMedia =
                /^(audio|video)\/(mpeg|mp4|quicktime|webm|ogg|wav|x-wav|opus)$/i.test(
                  effective,
                );
            if (safeImage || safeMedia)
              ((previewURL = URL.createObjectURL(blob)),
                content.push(
                  safeImage
                    ? h("img", {
                        class: "kit-media",
                        src: previewURL,
                        alt: filename,
                      })
                    : h(effective.startsWith("audio/") ? "audio" : "video", {
                        class: "kit-media",
                        src: previewURL,
                        controls: !0,
                        preload: "metadata",
                        playsinline: !0,
                      }),
                ));
            else {
              const maxText = view.textBytes || 7e4;
              if (blob.size > maxText)
                content.push(
                  h(
                    "p",
                    {
                      class: "muted small",
                    },
                    t("kit_text_large", {
                      size: fmtSize(maxText),
                    }),
                  ),
                );
              else
                try {
                  const data = new Uint8Array(
                    await (function (blob) {
                      return blob.arrayBuffer
                        ? blob.arrayBuffer()
                        : new Promise((resolve, reject) => {
                            const reader = new FileReader();
                            ((reader.onload = () => resolve(reader.result)),
                              (reader.onerror = () =>
                                reject(
                                  reader.error || new Error("read_failed"),
                                )),
                              reader.readAsArrayBuffer(blob));
                          });
                    })(blob),
                  );
                  if (data.includes(0)) throw new Error("binary_not_text");
                  const value = new TextDecoder("utf-8", {
                      fatal: !0,
                    }).decode(data),
                    area = h("textarea", {
                      class: "kit-editor",
                      "aria-label": t("kit_preview"),
                      spellcheck: "false",
                      value: value,
                    }),
                    save = h(
                      "button",
                      {
                        class: "btn primary small",
                        "data-kit-action": "save-text",
                        onclick: () => {
                          const text = area.value;
                          new TextEncoder().encode(text).length > maxText
                            ? toast(
                                t("kit_text_large", {
                                  size: fmtSize(maxText),
                                }),
                                "bad",
                              )
                            : work(async () => {
                                const sealed = FileKitCrypto.sealText(
                                  view.key,
                                  text,
                                  "write-text",
                                  ["write", entry.path, version],
                                );
                                await remote("write", {
                                  path: entry.path,
                                  version: version,
                                  sealed: sealed,
                                });
                              }).then((ok) => {
                                ok &&
                                  isHere() &&
                                  showFile(byPath(entry.path) || entry);
                              });
                        },
                      },
                      t("kit_save_text"),
                    );
                  content.push(area, save);
                } catch (error) {
                  content.push(
                    h(
                      "p",
                      {
                        class: "muted small",
                      },
                      t("kit_preview_unknown"),
                    ),
                  );
                }
            }
            if (!isHere() || serial !== previewSerial) return;
            fill(
              preview,
              h(
                "div",
                {
                  class: "row between",
                },
                h(
                  "b",
                  {
                    class: "clamp1",
                  },
                  filename,
                ),
                h(
                  "small",
                  {
                    class: "muted",
                  },
                  fmtSize(blob.size),
                ),
              ),
              controls,
              ...content,
            );
          } catch (error) {
            isHere() &&
              serial === previewSerial &&
              fill(
                preview,
                h(
                  "p",
                  {
                    class: "note warn",
                  },
                  message(error),
                ),
                actionButton(
                  "kit_send",
                  "send",
                  () => sendDialog(entry),
                  !1,
                  "send",
                ),
              );
          }
        },
        archiveDialog = (action) => {
          if (!requireSelection()) return;
          const paths = selectionRoots(),
            files = selectedEntries().filter((entry) => "file" === entry.type);
          if ("extract" === action && !files.length)
            return void toast(t("kit_select_file"), "bad");
          const firstDefault =
              files.find((entry) =>
                /(?:\.001|\.part0*1\.rar)$/i.test(entry.path),
              ) || files[0],
            first = h(
              "select",
              {
                class: "field",
                "aria-label": t("kit_first"),
              },
              ...files.map((entry) =>
                h(
                  "option",
                  {
                    value: entry.path,
                    selected: entry === firstDefault,
                  },
                  entry.path,
                ),
              ),
            ),
            format = h(
              "select",
              {
                class: "field",
                "aria-label": t("kit_format"),
              },
              h(
                "option",
                {
                  value: "zip",
                },
                "ZIP",
              ),
              h(
                "option",
                {
                  value: "7z",
                },
                "7z",
              ),
            ),
            suggested =
              "create" === action
                ? "Paquete.zip"
                : (FileKitPath.base(firstDefault.path).replace(
                    /(?:\.part0*1\.rar|\.(?:zip|7z|rar)(?:\.001)?)$/i,
                    "",
                  ) || "Extraido") + " - archivos",
            filename = field({
              type: "text",
              value: suggested,
              maxlength: "255",
            });
          "create" === action &&
            format.addEventListener("change", () => {
              filename.value =
                filename.value.replace(/\.(zip|7z)$/i, "") + "." + format.value;
            });
          const password = field({
              type: "password",
              autocomplete: "new-password",
              placeholder: t("kit_password"),
            }),
            volume = field({
              type: "number",
              min: "0",
              max: "512",
              step: "1",
              value: "0",
            }),
            destination = folder,
            submit = h(
              "button",
              {
                class: "btn primary wide",
                "data-kit-action": "run-archive",
                onclick: async () => {
                  const name = filename.value.trim(),
                    amount = Number(volume.value),
                    chosen = first.value;
                  let pass = password.value;
                  try {
                    if (
                      (FileKitPath.name(name),
                      /[\u0000\r\n]/.test(pass) || pass.length > 1024)
                    )
                      throw new Error("invalid_password");
                    if (!Number.isInteger(amount) || amount < 0 || amount > 512)
                      throw new Error("invalid_volume");
                  } catch (error) {
                    return void toast(message(error), "bad");
                  }
                  if ("extract" === action && /\.rar\.\d{3}$/i.test(chosen))
                    toast(t("kit_rar_join_first"), "bad");
                  else {
                    if ("extract" === action && /\.rar$/i.test(chosen)) {
                      if (!view.rarNative)
                        return void toast(t("kit_rar_unavailable"), "bad");
                      if (
                        paths.some(
                          (path) =>
                            !byPath(path) || "file" !== byPath(path).type,
                        )
                      )
                        return void toast(t("kit_rar_only_files"), "bad");
                      let sealedPass = null,
                        sealedPassExtract = null;
                      try {
                        if (pass) {
                          // One single-use envelope per step: the listing
                          // envelope cannot be replayed for the extraction.
                          sealedPass = FileKitCrypto.seal(
                            view.key, pass, "rar-list-password",
                            ["rar_list", chosen, String(paths.length), ...paths]);
                          sealedPassExtract = FileKitCrypto.seal(
                            view.key, pass, "rar-extract-password",
                            ["rar_extract", destination, name, chosen,
                             String(paths.length), ...paths]);
                        }
                      } catch (error) {
                        return void toast(message(error), "bad");
                      }
                      ((password.value = ""), (pass = ""), closeSheet());
                      let listing = null;
                      const args = {
                        paths: paths,
                        first: chosen,
                        folder: destination,
                        name: name,
                      };
                      if (
                        (await work(
                          async () => {
                            const reply = FileKitCrypto.replyKey();
                            try {
                              const result = await remote("rar_list", {
                                  paths: paths,
                                  first: chosen,
                                  replyKey: reply.publicKey,
                                  replyVersion: 2,
                                  ...(sealedPass
                                    ? {
                                        secret: sealedPass,
                                      }
                                    : {}),
                                }),
                                raw = FileKitCrypto.openReply(
                                  reply,
                                  result.sealed,
                                  "rar-list-reply",
                                  ["rar_list", chosen,
                                   String(paths.length), ...paths],
                                  view.key && view.key.sender,
                                );
                              try {
                                listing = JSON.parse(
                                  new TextDecoder("utf-8", {
                                    fatal: !0,
                                  }).decode(raw),
                                );
                              } finally {
                                raw.fill(0);
                              }
                            } finally {
                              reply.secretKey.fill(0);
                            }
                          },
                          !1,
                          !1,
                          "",
                        )) &&
                        isHere()
                      )
                        try {
                          ((listing, args, sealedPass) => {
                            if (
                              !listing ||
                              !Array.isArray(listing.entries) ||
                              "string" != typeof listing.version
                            )
                              throw new Error("unsafe_listing");
                            const entries = listing.entries.filter(
                              (item) =>
                                item &&
                                "file" === item.type &&
                                "string" == typeof item.path,
                            );
                            if (!entries.length)
                              return void toast(t("kit_rar_no_files"), "bad");
                            const boxes = [],
                              list = h("div", {
                                class: "kit-rar-list",
                                tabindex: "0",
                                role: "group",
                                "aria-label": t("kit_rar_choose"),
                              }),
                              all = h("input", {
                                type: "checkbox",
                                "data-kit-action": "rar-select-all",
                              }),
                              go = h(
                                "button",
                                {
                                  class: "btn primary wide",
                                  type: "button",
                                  disabled: !0,
                                  "data-kit-action": "rar-extract-selected",
                                },
                                t("kit_rar_extract_selected"),
                              ),
                              update = () => {
                                const count = boxes.filter(
                                  (item) => item.box.checked,
                                ).length;
                                ((all.checked = count === boxes.length),
                                  (all.indeterminate =
                                    count > 0 && count < boxes.length),
                                  (go.disabled = 0 === count));
                              };
                            for (const entry of entries) {
                              const box = h("input", {
                                type: "checkbox",
                                "data-rar-member": entry.path,
                                onchange: update,
                              });
                              (boxes.push({
                                box: box,
                                path: entry.path,
                              }),
                                add(
                                  list,
                                  h(
                                    "label",
                                    {
                                      class: "kit-rar-row",
                                    },
                                    box,
                                    h("span", {}, entry.path),
                                    h("small", {}, fmtSize(entry.size || 0)),
                                  ),
                                ));
                            }
                            (all.addEventListener("change", () => {
                              for (const item of boxes)
                                item.box.checked = all.checked;
                              update();
                            }),
                              go.addEventListener("click", () => {
                                const members = boxes
                                  .filter((item) => item.box.checked)
                                  .map((item) => item.path);
                                if (!members.length)
                                  return void toast(t("kit_nothing"), "bad");
                                if (members.length > 1e3)
                                  return void toast(t("kit_rar_max"), "bad");
                                let sealed;
                                try {
                                  sealed = FileKitCrypto.sealText(
                                    view.key,
                                    JSON.stringify({
                                      members: members,
                                      version: listing.version,
                                    }),
                                    "rar-selection",
                                    ["rar_extract", args.folder, args.name,
                                     args.first, String(args.paths.length),
                                     ...args.paths],
                                  );
                                } catch (error) {
                                  return void toast(message(error), "bad");
                                }
                                (closeSheet(),
                                  work(() =>
                                    remote("rar_extract", {
                                      ...args,
                                      ...(sealedPass
                                        ? {
                                            secret: sealedPass,
                                          }
                                        : {}),
                                      sealed: sealed,
                                    }),
                                  ));
                              }),
                              openSheet(t("kit_rar_choose"), [
                                h(
                                  "p",
                                  {
                                    class: "muted small",
                                  },
                                  t("kit_rar_hint"),
                                ),
                                h(
                                  "p",
                                  {
                                    class: "muted small",
                                  },
                                  t("kit_rar_password_check"),
                                ),
                                listing.solid
                                  ? h(
                                      "p",
                                      {
                                        class: "note warn",
                                      },
                                      t("kit_rar_solid"),
                                    )
                                  : null,
                                h(
                                  "label",
                                  {
                                    class: "kit-select-all",
                                  },
                                  all,
                                  t("kit_rar_select_all"),
                                ),
                                list,
                                h(
                                  "p",
                                  {
                                    class: "muted small",
                                  },
                                  t("kit_rar_resource_hint"),
                                ),
                                go,
                              ]));
                          })(listing, args, sealedPassExtract);
                        } catch (error) {
                          toast(message(error), "bad");
                        }
                      return;
                    }
                    ((password.value = ""),
                      closeSheet(),
                      work(
                        async () => {
                          {
                            const args = {
                              paths: paths,
                              folder: destination,
                              name: name,
                            };
                            if ("create" === action) {
                              Object.assign(args, {
                                format: format.value,
                                volumeBytes: 1048576 * amount,
                              });
                              if (pass)
                                args.secret = FileKitCrypto.seal(
                                  view.key, pass, "archive-create-password",
                                  ["archive_create", destination, name,
                                   format.value, String(1048576 * amount),
                                   String(paths.length), ...paths]);
                            } else {
                              args.first = chosen;
                              if (pass)
                                args.secret = FileKitCrypto.seal(
                                  view.key, pass, "archive-extract-password",
                                  ["archive_extract", destination, name, chosen,
                                   String(paths.length), ...paths]);
                            }
                            await remote(
                              "create" === action
                                ? "archive_create"
                                : "archive_extract",
                              args,
                            );
                          }
                        },
                        !0,
                        !1,
                      ));
                  }
                },
              },
              t("kit_run"),
            ),
            labelSubmit = () => {
              submit.textContent = t(
                "extract" === action && /\.rar$/i.test(first.value)
                  ? "kit_rar_list"
                  : "kit_run",
              );
            };
          (first.addEventListener("change", labelSubmit),
            labelSubmit(),
            openSheet(t("create" === action ? "kit_create" : "kit_extract"), [
              "create" === action
                ? [
                    h(
                      "label",
                      {
                        class: "field-label",
                      },
                      t("kit_format"),
                    ),
                    format,
                  ]
                : [
                    h(
                      "label",
                      {
                        class: "field-label",
                      },
                      t("kit_first"),
                    ),
                    first,
                  ],
              h(
                "label",
                {
                  class: "field-label",
                },
                t(
                  "create" === action ? "kit_archive_name" : "kit_extract_name",
                ),
              ),
              filename,
              h(
                "label",
                {
                  class: "field-label",
                },
                t("kit_password"),
              ),
              password,
              h(
                "p",
                {
                  class: "muted small",
                },
                t("kit_password_hint"),
              ),
              "create" === action
                ? [
                    h(
                      "label",
                      {
                        class: "field-label",
                      },
                      t("kit_volume"),
                    ),
                    volume,
                  ]
                : null,
              h(
                "p",
                {
                  class: "muted small",
                },
                t("kit_server_engine"),
              ),
              "extract" === action
                ? h(
                    "p",
                    {
                      class: "muted small",
                    },
                    t("kit_rar_resource_hint"),
                  )
                : null,
              h(
                "p",
                {
                  class: "muted small",
                },
                t("kit_compat"),
              ),
              submit,
            ]));
        };
      (add(main, root),
        add(
          root,
          h(
            "div",
            {
              class: "kit-heading",
            },
            h(
              "div",
              {},
              h("h2", {}, t("kit_title")),
              h(
                "p",
                {
                  class: "muted small",
                },
                t("kit_archive_hint"),
              ),
            ),
          ),
          note,
          quotaBox,
          importHint,
          status,
          card(
            h(
              "div",
              {
                class: "row between",
              },
              h("h3", {}, t("kit_tree")),
              h(
                "small",
                {
                  class: "muted",
                },
                t("kit_folder"),
              ),
            ),
            crumbs,
            selectionBar,
            h(
              "p",
              {
                class: "muted small kit-scroll-hint",
              },
              t("kit_scroll_hint"),
            ),
            tree,
            tools,
          ),
          card(h("h3", {}, t("kit_preview")), preview),
          card(
            h("h3", {}, t("kit_archive")),
            h(
              "p",
              {
                class: "muted small",
              },
              t("kit_archive_hint"),
            ),
            h(
              "div",
              {
                class: "kit-actions",
              },
              actionButton(
                "kit_create",
                "join",
                () => archiveDialog("create"),
                !1,
                "archive-create",
              ),
              actionButton(
                "kit_extract",
                "open",
                () => archiveDialog("extract"),
                !1,
                "archive-extract",
              ),
            ),
            h(
              "p",
              {
                class: "muted small",
              },
              t("kit_compat"),
            ),
          ),
        ),
        draw(),
        refresh()
          .then(() => {
            var jobId, defaultName;
            isHere() &&
              options.jobId &&
              ((jobId = options.jobId),
              (defaultName = options.jobName),
              inputDialog(
                t("kit_import_job"),
                t("kit_job_folder"),
                defaultName || `Descarga ${jobId}`,
                (name) =>
                  work(() =>
                    remote("import_job", {
                      job: String(jobId),
                      folder: folder,
                      name: name,
                    }),
                  ),
                t("kit_import_job_hint"),
              ));
          })
          .catch(() => {}));
    },
    stop: stop,
  };
})();
