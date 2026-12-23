"use strict";
/* Incremental community paint (audit P3-16) without a browser: a minimal
   DOM stub, the real views/community.js, and identity assertions on the
   message nodes across polls. Run by tests/test_webxdc.py. */
const fs = require("fs");
const path = require("path");
const assert = require("assert");

class El {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = []; this.parent = null; this.attrs = {};
    this.dataset = {}; this.listeners = {}; this._class = "";
    this.hidden = false; this.disabled = false; this.value = "";
    this.scrollTop = 0; this.scrollHeight = 1000; this.clientHeight = 500;
    this.style = { setProperty() {}, removeProperty() {} };
    const self = this;
    this.classList = {
      add(...names) { const set = new Set(self._class.split(/\s+/).filter(Boolean)); names.forEach(n => set.add(n)); self._class = [...set].join(" "); },
      remove(...names) { const set = new Set(self._class.split(/\s+/).filter(Boolean)); names.forEach(n => set.delete(n)); self._class = [...set].join(" "); },
      toggle(name, force) { const has = this.contains(name); if (force === undefined ? !has : force) this.add(name); else this.remove(name); },
      contains(name) { return self._class.split(/\s+/).includes(name); },
    };
  }
  get className() { return this._class; }
  set className(value) { this._class = String(value || ""); }
  get childNodes() { return this.children; }
  get firstChild() { return this.children[0] || null; }
  get lastChild() { return this.children[this.children.length - 1] || null; }
  get isConnected() { let node = this; while (node.parent) node = node.parent; return node === ROOT; }
  setAttribute(name, value) {
    this.attrs[name] = String(value);
    if (name.startsWith("data-")) {
      const key = name.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
      this.dataset[key] = String(value);
    }
    if (name === "class") this._class = String(value);
  }
  getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; }
  append(...nodes) { for (const node of nodes.flat(9)) this._insert(node, null); }
  prepend(...nodes) { const ref = this.firstChild; for (const node of nodes.flat(9)) this._insert(node, ref); }
  _insert(node, ref) {
    if (node === null || node === undefined || node === false) return;
    if (typeof node === "string" || typeof node === "number") node = new Text(String(node));
    if (node.parent) node.parent.children = node.parent.children.filter(c => c !== node);
    node.parent = this;
    const index = ref ? this.children.indexOf(ref) : -1;
    if (index < 0) this.children.push(node); else this.children.splice(index, 0, node);
  }
  insertBefore(node, ref) { this._insert(node, ref || null); return node; }
  replaceChildren(...nodes) { for (const child of this.children) child.parent = null; this.children = []; this.append(...nodes); }
  remove() { if (this.parent) { this.parent.children = this.parent.children.filter(c => c !== this); this.parent = null; } }
  contains(node) { let current = node; while (current) { if (current === this) return true; current = current.parent; } return false; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  dispatch(type, event = {}) { for (const fn of this.listeners[type] || []) fn({ preventDefault() {}, target: this, ...event }); }
  click() { this.dispatch("click"); }
  focus() {}
  scrollTo() {}
  getBoundingClientRect() { return { top: 0, height: 40 }; }
  set textContent(value) { this.children = []; if (value) this.append(String(value)); }
  get textContent() { return this.children.map(c => c.textContent).join(""); }
  querySelectorAll(selector) {
    const out = [];
    const walk = node => { for (const child of node.children) { if (child instanceof El) { if (matches(child, selector)) out.push(child); walk(child); } } };
    walk(this); return out;
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  closest(selector) { let node = this; while (node instanceof El) { if (matches(node, selector)) return node; node = node.parent; } return null; }
}
class Text {
  constructor(text) { this._text = text; this.parent = null; this.children = []; }
  get textContent() { return this._text; }
}
function matches(el, selector) {
  return selector.split(",").some(part => {
    part = part.trim();
    const attr = part.match(/\[([\w-]+)(?:="([^"]*)")?\]/);
    const cls = part.match(/\.([\w-]+)/g) || [];
    const tag = part.match(/^[a-z]+/i);
    if (tag && el.tagName !== tag[0].toUpperCase()) return false;
    if (!cls.every(c => el.classList.contains(c.slice(1)))) return false;
    if (attr) {
      const value = attr[1].startsWith("data-")
        ? el.dataset[attr[1].slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())]
        : el.attrs[attr[1]];
      if (value === undefined) return false;
      if (attr[2] !== undefined && String(value) !== attr[2]) return false;
    }
    return true;
  });
}

const ROOT = new El("div");
global.window = global;
global.document = {
  createElement: tag => new El(tag),
  createElementNS: (_ns, tag) => new El(tag),
  createTextNode: text => new Text(text),
  documentElement: { dataset: { theme: "light", style: "michiflin", accent: "style" } },
  visibilityState: "visible",
  activeElement: null,
};
global.matchMedia = () => ({ matches: false });
global.getComputedStyle = () => ({ backgroundColor: "rgb(255, 255, 255)" });
global.URL.createObjectURL = () => "blob:stub";
global.URL.revokeObjectURL = () => {};
global.VIEWS = {};
global.lang = () => "es";
global.t = key => key;
global.icon = () => new El("svg");
global.toast = () => {};
global.openSheet = () => {};
global.closeSheet = () => {};
global.confirmBox = async () => true;
global.copyText = () => {};
global.saveFile = async () => {};
global.current = { view: "community" };
global.resultsVisible = () => true;
global.viewReady = () => true;
global.elementInView = () => true;
global.feedbackNoticeRead = () => {};
global.segmented = () => new El("div");
const storeData = {};
global.store = { get: (key, fallback) => (key in storeData ? storeData[key] : fallback), set: (key, value) => { storeData[key] = value; } };
const PROPS = new Set(["hidden", "disabled", "value", "type", "rows", "maxlength", "placeholder", "selected", "checked"]);
global.h = (tag, props, ...children) => {
  const node = new El(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (PROPS.has(key)) node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat(9));
  return node;
};
global.add = (node, ...children) => { node.append(...children.flat(9)); return node; };
global.fill = (node, ...children) => { node.replaceChildren(...children.flat(9)); return node; };
global.field = props => global.h("input", { class: "input", ...props });
global.createHelpGroupLoading = () => global.h("section", { class: "help-group hg-pro hg-opening" },
  global.h("header", { class: "hg-header" }),
  global.h("div", { class: "hg-messages" },
    global.h("div", { class: "hg-opening-status" }, global.h("b", {}, "Cargando"))),
  global.h("footer", { class: "hg-footer" }));

let snapshot = null;
let pollFn = null;
const realSetInterval = setInterval;
global.setInterval = fn => { pollFn = fn; return 1; };
global.clearInterval = () => {};
global.bridge = {
  call: async (op, args) => {
    if (args.do === "read") return {};
    return JSON.parse(JSON.stringify(snapshot));
  },
};

const NOW = Math.floor(Date.now() / 1000);
function message(id, seq, text, extra = {}) {
  return {
    id, seq, uid: extra.uid || "u2", at: NOW - 3600 + seq * 60, text,
    author: { alias: extra.alias || "Bea", color: "blue", avatar: "1234567890abcdef12345678", role: extra.role || "" },
    reactions: extra.reactions || [], reply_to: extra.reply_to || "",
    edited_at: extra.edited_at || 0, read_count: extra.read_count || 0,
    poll: extra.poll || null, attachment: extra.attachment || null,
  };
}
function snap(messages, seq, extra = {}) {
  return {
    joined: true, seq, server_time: NOW, pinned: extra.pinned || "",
    me: { uid: "me", alias: "Ana", color: "teal", avatar: "1234567890abcdef12345678" },
    members: extra.members || [
      { uid: "me", alias: "Ana", color: "teal", avatar: "1234567890abcdef12345678" },
      { uid: "u2", alias: "Bea", color: "blue", avatar: "1234567890abcdef12345678" },
    ],
    messages, colors: ["teal", "blue"], admin: false, staff: false,
    reaction_options: ["👍"],
  };
}
const tick = () => new Promise(resolve => setImmediate(resolve));
async function poll() { pollFn(); await tick(); await tick(); }

(async () => {
  const source = fs.readFileSync(path.join(__dirname, "..", "webxdc", "views", "community.js"), "utf8");
  eval(source);

  const main = new El("main"); ROOT.append(main);
  const base = [];
  for (let i = 1; i <= 40; i++) base.push(message("m" + i, i, "mensaje " + i));
  base.push(message("m41", 41, "respuesta", { reply_to: "m1" }));
  snapshot = snap(base, 41);
  window.CommunityApp.mount(main, {});
  await tick(); await tick();

  const list = main.querySelector(".hg-messages");
  const nodesById = () => Object.fromEntries(
    list.querySelectorAll(".hg-message").map(node => [node.dataset.id, node]));
  let before = nodesById();
  assert.strictEqual(Object.keys(before).length, 41, "initial render");
  const headerBefore = main.querySelector(".hg-header").children.slice();
  assert.ok(list.querySelector(".hg-date"), "date separator rendered");

  // Poll with one new message, one edit and one reaction: everything
  // else must keep its exact DOM node (no full rebuild).
  const next = base.map(m => ({ ...m }));
  next[4] = { ...next[4], text: "mensaje 5 editado", edited_at: NOW };
  next[9] = { ...next[9], reactions: [{ emoji: "👍", count: 2, mine: false }] };
  next.push(message("m42", 42, "nuevo"));
  snapshot = snap(next, 42);
  await poll();
  let after = nodesById();
  assert.strictEqual(Object.keys(after).length, 42, "new message appended");
  for (const id of Object.keys(before)) {
    if (id === "m5" || id === "m10") assert.notStrictEqual(after[id], before[id], id + " rebuilt after change");
    else assert.strictEqual(after[id], before[id], id + " node reused");
  }
  assert.ok(after.m5.textContent.includes("editado"), "edited text painted");
  assert.deepStrictEqual(main.querySelector(".hg-header").children, headerBefore,
    "header not rebuilt when member count is unchanged");

  // Identical snapshot again: no node is replaced.
  before = after;
  await poll();
  after = nodesById();
  for (const id of Object.keys(before)) assert.strictEqual(after[id], before[id], id + " stable on no-op poll");

  // Deleting a message removes only its node; neighbours keep theirs
  // (grouping of the following message may rebuild it, nothing else).
  snapshot = snap(next.filter(m => m.id !== "m20"), 43);
  await poll();
  after = nodesById();
  assert.ok(!after.m20, "deleted message removed");
  assert.strictEqual(after.m1, before.m1, "far neighbour reused after delete");
  assert.strictEqual(after.m42, before.m42, "last node reused after delete");

  // Search filters through the same cache: clearing restores nodes.
  const search = main.querySelector(".hg-tools").querySelector("input");
  search.value = "mensaje 3"; search.dispatch("input");
  const filtered = nodesById();
  assert.ok(filtered.m3 && !filtered.m1, "search filters");
  // m3 loses its grouping when m2 is filtered out, so it is rebuilt
  // with an author line; m31 keeps its grouping and its cached node.
  assert.notStrictEqual(filtered.m3, after.m3, "regrouped node rebuilt");
  assert.strictEqual(filtered.m31, after.m31, "filtered node is the cached one");
  search.value = ""; search.dispatch("input");
  const restored = nodesById();
  assert.strictEqual(restored.m1, after.m1, "clearing search restores cached nodes");

  window.CommunityApp.stopPolling();
  console.log("community paint ok");
})().catch(error => { console.error(error); process.exit(1); });
