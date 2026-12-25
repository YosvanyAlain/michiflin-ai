"use strict";

/* Version constants live in core (always loaded) so Settings/startup checks
   never need the lazy changelog component just to name the current build. */
var APP_VERSION = "6.2.16";
var APP_MINIAPP_VERSION = "v21";
var APP_MINIAPP_RELEASE = "international-v21";

function shortMiniappVersion(release) {
  const raw = String(release || "").trim();
  const match = raw.match(/(?:^|-)v(\d+)$/i);
  return match ? `v${match[1]}` : (raw || APP_MINIAPP_VERSION);
}

const $ = (selector, root = document) => root.querySelector(selector);
const PROPS = new Set(["value", "checked", "disabled", "selected", "hidden", "multiple", "readOnly"]);

function append(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function add(node, ...children) {
  return append(node, children);
}

function fill(node, ...children) {
  node.replaceChildren();
  return append(node, children);
}

function h(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (PROPS.has(key)) node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  return append(node, children);
}

const ICONS = {
  eyeOff: '<path d="m3 3 18 18M10.5 5.2A11 11 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-4 4.5M6.2 6.3A21 21 0 0 0 2 12s4 7 10 7a12 12 0 0 0 5-1.4"/>',
  eye: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  code: '<path d="m8 8-4 4 4 4"/><path d="m16 8 4 4-4 4"/><path d="m14 5-4 14"/>',
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/>',
  ai: '<path d="M12 3l1.8 4.7 4.7 1.8-4.7 1.8L12 16l-1.8-4.7-4.7-1.8 4.7-1.8z"/><path d="M19 15l.8 2.2 2.2.8-2.2.8L19 21l-.8-2.2-2.2-.8 2.2-.8z"/>',
  web: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18 14 14 0 0 1 0-18"/>',
  apps: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  downloads: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  back: '<path d="m15 18-6-6 6-6"/>',
  next: '<path d="m9 18 6-6-6-6"/>',
  up: '<path d="m18 15-6-6-6 6"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  send: '<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4z"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
  image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21"/>',
  youtube: '<rect x="2" y="5" width="20" height="14" rx="4"/><path d="m10 9 5 3-5 3z"/>',
  rates: '<circle cx="8" cy="8" r="6"/><path d="M18.1 10.4A6 6 0 1 1 10.3 18"/><path d="M7 6h1v4"/><path d="m16.7 13.9.7.7-2.8 2.8"/>',
  book: '<path d="M4 4h6a3 3 0 0 1 3 3v13a3 3 0 0 0-3-3H4z"/><path d="M20 4h-4a3 3 0 0 0-3 3v13a3 3 0 0 1 3-3h4z"/>',
  cloudrain: '<path d="M6 15a4 4 0 0 1-.4-8 5.5 5.5 0 0 1 10.6 1.3A3.5 3.5 0 0 1 18 15z"/><path d="m8 18-1 2m5-2-1 2m5-2-1 2"/>',
  cloudsnow: '<path d="M6 14a4 4 0 0 1-.4-8 5.5 5.5 0 0 1 10.6 1.3A3.5 3.5 0 0 1 18 14z"/><path d="M8 17v4m-2-2h4m4-2v4m-2-2h4"/>',
  cloudstorm: '<path d="M6 14a4 4 0 0 1-.4-8 5.5 5.5 0 0 1 10.6 1.3A3.5 3.5 0 0 1 18 14z"/><path d="m13 14-3 5h3l-2 3"/>',
  cloudfog: '<path d="M6 13a4 4 0 0 1-.4-8 5.5 5.5 0 0 1 10.6 1.3A3.5 3.5 0 0 1 18 13z"/><path d="M5 17h14M8 20h11"/>',
  moon: '<path d="M20 15A8 8 0 0 1 9 4a8 8 0 1 0 11 11z"/>',
  wind: '<path d="M3 8h12c3 0 3-4 1-4-1.5 0-2 1-2 2M2 12h17c3 0 3 4 1 4-1.5 0-2-1-2-2M3 16h9c3 0 3 4 1 4-1.5 0-2-1-2-2"/>',
  drop: '<path d="M12 3s-6 7-6 11a6 6 0 0 0 12 0c0-4-6-11-6-11z"/>',
  weather: '<path d="M7 19a4.5 4.5 0 0 1-.6-9 6 6 0 0 1 11.4 1.6A3.8 3.8 0 0 1 17.5 19z"/>',
  news: '<path d="M4 4h13a1 1 0 0 1 1 1v14a2 2 0 0 0 2 2H6a2 2 0 0 1-2-2z"/><path d="M18 8h2a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2"/><path d="M8 8h6M8 12h6M8 16h4"/>',
  translate: '<path d="m5 8 6 6"/><path d="m4 14 6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/><path d="m22 22-5-10-5 10"/><path d="M14 18h6"/>',
  tools: '<rect x="5" y="2" width="14" height="20" rx="2"/><path d="M8 6h8M8 11h.01M12 11h.01M16 11h.01M8 15h.01M12 15h.01M16 15h.01M8 19h.01M12 19h.01M16 19h.01"/>',
  join: '<path d="m12 2 10 5-10 5L2 7z"/><path d="m2 12 10 5 10-5"/><path d="m2 17 10 5 10-5"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  qr: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><path d="M14 14h3v3h-3zM20 14h1M14 20h1M19 17v4h2"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
  trash: '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>',
  copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  share: '<path d="M4 12v7a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7"/><path d="m16 6-4-4-4 4"/><path d="M12 2v13"/>',
  chat: '<path d="M21 11.5a8.4 8.4 0 0 1-12.5 7.4L3 21l2.1-5.5A8.5 8.5 0 1 1 21 11.5z"/>',
  chatDots: '<path d="M21 11.5a8.4 8.4 0 0 1-12.5 7.4L3 21l2.1-5.5A8.5 8.5 0 1 1 21 11.5z"/><circle cx="8.8" cy="11.5" r=".9" fill="currentColor" stroke="none"/><circle cx="12.5" cy="11.5" r=".9" fill="currentColor" stroke="none"/><circle cx="16.2" cy="11.5" r=".9" fill="currentColor" stroke="none"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="3.5"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.5a3.5 3.5 0 0 1 0 6.8"/>',
  megaphone: '<path d="m3 11 16-6v14L3 13v-2z"/><path d="M11.6 16.8a3 3 0 1 1-5.8-1.6"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  unlock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.6-1.7"/>',
  star: '<path d="m12 2.8 2.9 5.9 6.5.9-4.7 4.6 1.1 6.5L12 17.6l-5.8 3.1 1.1-6.5L2.6 9.6l6.5-.9z"/>',
  chart: '<path d="M4 20h16"/><rect x="6" y="11" width="3" height="6" rx=".7"/><rect x="10.5" y="6" width="3" height="11" rx=".7"/><rect x="15" y="9" width="3" height="8" rx=".7"/>',
  reply: '<path d="M9 14 4 9l5-5"/><path d="M20 20v-7a4 4 0 0 0-4-4H4"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  bulb: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.7.5 1.1 1.2 1.2 2.1h4.6c.1-.9.5-1.6 1.2-2.1A6 6 0 0 0 12 3z"/>',
  bug: '<path d="M8 7a4 4 0 0 1 8 0v8a4 4 0 0 1-8 0z"/><path d="M9 3 7.5 5M15 3l1.5 2M4 10h4M16 10h4M4 14h4M16 14h4M5 18l3-2M19 18l-3-2M8 10h8"/>',
  noLink: '<path d="m3 3 18 18"/><path d="M9.5 14.5a4.5 4.5 0 0 1 0-6.4l1-1"/><path d="M14.5 9.5a4.5 4.5 0 0 1 0 6.4l-1 1"/><path d="m14 7 1.5-1.5a4 4 0 0 1 5.7 5.7L19.7 12.7"/><path d="m10 17-1.5 1.5a4 4 0 0 1-5.7-5.7L4.3 11.3"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  pdf: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8M8 17h6"/>',
  camera: '<path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/>',
  audio: '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
  video: '<rect x="2" y="2" width="20" height="20" rx="2.5"/><path d="M7 2v20M17 2v20M2 12h20M2 7h5M2 17h5M17 17h5M17 7h5"/>',
  pause: '<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>',
  play: '<path d="m6 3 14 9-14 9z"/>',
  close: '<path d="M18 6 6 18M6 6l12 12"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  alert: '<circle cx="12" cy="12" r="9"/><path d="M12 8v4M12 16h.01"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  swap: '<path d="m17 3 4 4-4 4"/><path d="M3 7h18"/><path d="m7 21-4-4 4-4"/><path d="M21 17H3"/>',
  bolt: '<path d="M13 2 3 14h9l-1 8 10-12h-9z"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/>',
  health: '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
  help: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z"/><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  open: '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
  subtitles: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M7 15h4M15 15h2M7 11h2M13 11h4"/>',
  pin: '<path d="M12 17v5"/><path d="M9 10.8V4h6v6.8l3 3.2v2H6v-2z"/>',
  ban: '<circle cx="12" cy="12" r="9"/><path d="m5.6 5.6 12.8 12.8"/>',
  clip: '<path d="m21 11.5-8.6 8.6a5.5 5.5 0 0 1-7.8-7.8l8.6-8.6a3.7 3.7 0 0 1 5.2 5.2l-8.6 8.6a1.8 1.8 0 0 1-2.6-2.6l7.9-7.9"/>',
  more: '<circle cx="5" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="19" cy="12" r="1.2"/>',
  notes: '<rect x="4" y="3" width="16" height="19" rx="3"/><path d="M8 2v3M16 2v3M8 10h8M8 14h8M8 18h5"/>',
  links: '<path d="M10.5 13.5a4.5 4.5 0 0 0 6.4 0l2.6-2.6a4.5 4.5 0 0 0-6.4-6.4l-1.5 1.5"/><path d="M13.5 10.5a4.5 4.5 0 0 0-6.4 0l-2.6 2.6a4.5 4.5 0 0 0 6.4 6.4l1.5-1.5"/>',
  status: '<circle cx="12" cy="12" r="9"/><path d="M5 12h3l2-4 3 8 2-4h4"/>',
  live: '<rect x="2.5" y="4" width="19" height="14" rx="2.5"/><path d="M8 21h8M12 18v3"/><circle cx="12" cy="11" r="2.2"/><path d="M8.5 8.5a5 5 0 0 0 0 5M15.5 8.5a5 5 0 0 1 0 5"/>',
  checkAll: '<path d="M18 6 7 17l-5-5"/><path d="m22 10-7.5 7.5L13 16"/>',
  grid: '<rect x="3" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.5"/>',
  strip: '<rect x="2.5" y="5" width="6.5" height="14" rx="1.5"/><rect x="11" y="5" width="6.5" height="14" rx="1.5"/><path d="M20 6v12"/>',
  hash: '<path d="M4 9h16M4 15h16M10 3 8 21M16 3l-2 18"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9M17 6l3 3M14.5 8.5 17 11"/>',
  palette: '<path d="M12 2a10 10 0 0 0 0 20 1.8 1.8 0 0 0 1.8-1.8c0-.5-.2-.9-.5-1.2-.3-.3-.5-.7-.5-1.2a1.8 1.8 0 0 1 1.8-1.8H17a5 5 0 0 0 5-5c0-4.9-4.5-9-10-9z"/><circle cx="7.5" cy="10.5" r="1"/><circle cx="10.5" cy="7.5" r="1"/><circle cx="15" cy="7.5" r="1"/><circle cx="17" cy="11" r="1"/>',
  percent: '<path d="M19 5 5 19"/><circle cx="6.5" cy="6.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/>',
  braces: '<path d="M8 3H7a2 2 0 0 0-2 2v4a2 2 0 0 1-2 2 2 2 0 0 1 2 2v4a2 2 0 0 0 2 2h1M16 3h1a2 2 0 0 1 2 2v4a2 2 0 0 0 2 2 2 2 0 0 0-2 2v4a2 2 0 0 1-2 2h-1"/>',
  fingerprint: '<path d="M12 10a2 2 0 0 0-2 2c0 1.8-.3 4-1 6M14 13.1c0 2.1-.3 4.3-1 6.4M7.5 10a4.5 4.5 0 0 1 9 0v1.5M5 12a7 7 0 0 1 13.7-2M17 16c0 1.2-.2 2.4-.5 3.5M4.5 16.5c.3-1.2.5-2.6.5-4.5"/>',
  calc: '<rect x="4" y="2.5" width="16" height="19" rx="2.5"/><path d="M8 6.5h8v3H8zM8 13h.01M12 13h.01M16 13h.01M8 16.5h.01M12 16.5h.01M16 16.5h.01"/>',
  timer: '<path d="M10 2h4M12 14l3-3"/><circle cx="12" cy="14" r="8"/>',
  encode: '<path d="m7 8-4 4 4 4M17 8l4 4-4 4M14 4l-4 16"/>',
  slug: '<path d="M4 7h16M4 12h10M4 17h14M18 11l3 3-3 3"/>',
  textdoc: '<path d="M4 6h16M4 10h16M4 14h10M4 18h12"/>',
  ruler: '<path d="M21.3 8.7 8.7 21.3a1 1 0 0 1-1.4 0l-4.6-4.6a1 1 0 0 1 0-1.4L15.3 2.7a1 1 0 0 1 1.4 0l4.6 4.6a1 1 0 0 1 0 1.4zM7.5 10.5l2 2M10.5 7.5l2 2M13.5 4.5l2 2M4.5 13.5l2 2"/>',
};

function icon(name, extra = "") {
  const holder = document.createElement("span");
  const key = Object.prototype.hasOwnProperty.call(ICONS, name) ? name : "info";
  const art = ICONS[key];
  holder.innerHTML = `<svg class="ic ${extra}" viewBox="0 0 24 24" aria-hidden="true">${art}</svg>`;
  return holder.firstChild;
}

const store = {
  get(key, fallback) {
    try {
      const raw = localStorage.getItem("mf." + key);
      const value = raw === null ? fallback : JSON.parse(raw);
      // A valid JSON value can still have the wrong shape after an interrupted
      // write/import. Ignore that cache entry; never erase unrelated user data.
      if (Array.isArray(fallback) && !Array.isArray(value)) return fallback;
      if (fallback && typeof fallback === "object" && !Array.isArray(fallback) &&
          (!value || typeof value !== "object" || Array.isArray(value))) return fallback;
      return value;
    } catch (error) {
      return fallback;
    }
  },
  // Global storage budget (audit P2-12): per-piece caps existed, but chats
  // in several spaces, the Coder project, unread notices and caches could
  // still exhaust the WebView quota and many callers ignored the false.
  // Soft cap in UTF-16 code units of mf.* keys+values, below the usual
  // ~5M localStorage quota: disposable caches are pruned first, critical
  // records (bridge tracking, prefs, notices, chats, Coder, image queue)
  // always attempt the write, and non-critical writes over budget fail
  // loudly instead of silently evicting something the user needs.
  BUDGET: 4500000,
  _usage: null,
  _warned: false,
  _toastAt: 0,
  usage(refresh = false) {
    if (this._usage === null || refresh) {
      let total = 0;
      try {
        for (let i = 0; i < localStorage.length; i += 1) {
          const key = localStorage.key(i);
          if (key && key.startsWith("mf.")) total += key.length + (localStorage.getItem(key) || "").length;
        }
      } catch (error) { /* usage stays an estimate */ }
      this._usage = total;
    }
    return this._usage;
  },
  _critical(key) {
    return ["pending", "intents", "serial", "floors", "prefs", "botSession",
      "notices", "noticeCodes", "coder", "cache", "img.pending",
      "help-group.draft"].includes(key) || key.startsWith("chat.");
  },
  _pruneDisposable(except) {
    for (const key of ["resultCache", "rates.history", "rates.observations",
        "img.errors", "recent", "visited", "tool.last", "weather.error"]) {
      if (key === except) continue;
      try {
        const old = localStorage.getItem("mf." + key);
        if (old !== null) { localStorage.removeItem("mf." + key); this._usage -= ("mf." + key).length + old.length; }
      } catch (error) { /* keep going */ }
    }
  },
  _warn(key) {
    // Throttled: a full store must not toast on every keystroke (drafts).
    const moment = Date.now();
    if (moment - this._toastAt < 30000) return;
    this._toastAt = moment;
    toast(t(key), "bad");
  },
  set(key, value, quiet = false) {
    let raw;
    try { raw = JSON.stringify(value); } catch (error) { return false; }
    if (raw === undefined) raw = "null";
    const fullKey = "mf." + key;
    let old = null;
    try { old = localStorage.getItem(fullKey); } catch (error) { /* treated as absent */ }
    const delta = fullKey.length + raw.length - (old === null ? 0 : fullKey.length + old.length);
    if (this.usage() + delta > this.BUDGET) {
      this._pruneDisposable(key);
      // The estimate may be stale (direct writes, other views): recount
      // before refusing anything.
      this.usage(true);
      try { old = localStorage.getItem(fullKey); } catch (error) { old = null; }
      const retryDelta = fullKey.length + raw.length - (old === null ? 0 : fullKey.length + old.length);
      if (this._usage + retryDelta > this.BUDGET && !this._critical(key)) {
        if (!quiet) this._warn("storage_budget");
        return false;
      }
    }
    try {
      localStorage.setItem(fullKey, raw);
      this._usage = Math.max(0, this.usage() + delta);
      if (this._usage > this.BUDGET * 0.85 && !this._warned) {
        this._warned = true;
        if (!quiet) toast(t("storage_near_full"), "bad");
      } else if (this._usage < this.BUDGET * 0.7) this._warned = false;
      return true;
    } catch (error) {
      this.usage(true);
      if (!quiet) this._warn("storage_full");
      return false;
    }
  },
  del(key) {
    try {
      const old = localStorage.getItem("mf." + key);
      localStorage.removeItem("mf." + key);
      if (old !== null && this._usage !== null)
        this._usage = Math.max(0, this._usage - ("mf." + key).length - old.length);
      return true;
    } catch (error) { this._warn("storage_full"); return false; }
  },
};

// One shared catalogue keeps the saved preference and the accessible selector in sync.
const VISUAL_STYLES = Object.freeze([
  "michiflin", "material", "ocean", "pearl", "onyx", "emerald", "sapphire",
  "amethyst", "ruby", "copper", "arctic", "mocha", "aurora"
]);
// Swatches for the appearance picker: [light bg, surface, accent, dark bg],
// copied from the :root[data-style] blocks in app.css (a test keeps them in
// sync) so choosing a look is no longer done blind.
const STYLE_SWATCHES = Object.freeze({
  michiflin: ["#f3f6f6", "#ffffff", "#0e8577", "#0a1413"],
  material: ["#f8f7ff", "#fffaff", "#65499c", "#15121b"],
  ocean: ["#edf5fa", "#ffffff", "#12638a", "#081a26"],
  pearl: ["#f6f2ea", "#fffdf9", "#795127", "#1c1714"],
  onyx: ["#f0f1f2", "#ffffff", "#46505e", "#13161b"],
  emerald: ["#eef6f1", "#fbfefc", "#176346", "#0a1b14"],
  sapphire: ["#eef3fb", "#fcfdff", "#244f92", "#0d1627"],
  amethyst: ["#f7f0fa", "#fefbff", "#763c8c", "#1b1221"],
  ruby: ["#fbf1f2", "#fffbfb", "#8b3550", "#211216"],
  copper: ["#f9f1ec", "#fffbf8", "#954128", "#211610"],
  arctic: ["#edf7f8", "#faffff", "#126273", "#0b1b20"],
  mocha: ["#f8f2ed", "#fffaf6", "#72503d", "#1c1512"],
  aurora: ["#f3f3fb", "#fdfdff", "#584b96", "#151522"],
});
// Accent dots; "style" follows the chosen look, so it has no fixed colour.
const ACCENT_SWATCHES = Object.freeze({
  style: null, teal: "#087365", violet: "#65489a", blue: "#175e9d", rose: "#9d335f",
});
const prefs = Object.assign({ lang: "auto", theme: "system", style: "michiflin", accent: "style", engine: "web" }, store.get("prefs", {}));

function savePrefs() {
  store.set("prefs", prefs);
}

function systemLang() {
  const pool = [];
  try {
    if (navigator.languages && navigator.languages.length) pool.push(...navigator.languages);
  } catch (_e) {}
  try {
    if (navigator.language) pool.push(navigator.language);
  } catch (_e) {}
  try {
    if (navigator.userLanguage) pool.push(navigator.userLanguage); // legacy Android WebView
  } catch (_e) {}
  for (const raw of pool) {
    const tag = String(raw || "").toLowerCase().replace("_", "-");
    const primary = tag.split("-")[0];
    if (primary === "es" || primary === "spa") return "es";
    if (primary === "en" || primary === "eng") return "en";
  }
  return "en";
}

function lang() {
  return prefs.lang === "es" || prefs.lang === "en" ? prefs.lang : systemLang();
}

function has(key) {
  return Object.prototype.hasOwnProperty.call(I18N[lang()], key);
}

function t(key, vars) {
  // Only one dictionary is loaded at boot; fall back to the other language
  // (once loaded) instead of showing the raw key.
  const other = lang() === "es" ? "en" : "es";
  let text = has(key) ? I18N[lang()][key]
    : (I18N[other] && Object.prototype.hasOwnProperty.call(I18N[other], key) ? I18N[other][key] : key);
  const simpleWeb = {
    web_hint: ['Busca o pega un enlace para leerlo.','Search or paste a link to read it.'],
    tour_5_b: ['Puedes repetir esta guía en Inicio → Cómo funciona.','Replay this guide under Home → How it works.']
  };
  if (typeof cache !== 'undefined' && !cache.admin && simpleWeb[key]) text=simpleWeb[key][lang()==='en'?1:0];
  return vars ? text.replace(/\{(\w+)\}/g, (match, name) => (name in vars ? vars[name] : match)) : text;
}

function applyLook() {
  if (!VISUAL_STYLES.includes(prefs.style)) { prefs.style = "michiflin"; savePrefs(); }
  document.documentElement.dataset.theme = ["system", "light", "dark"].includes(prefs.theme) ? prefs.theme : "system";
  document.documentElement.dataset.style = VISUAL_STYLES.includes(prefs.style) ? prefs.style : "michiflin";
  document.documentElement.dataset.accent = ["style", "teal", "violet", "blue", "rose"].includes(prefs.accent) ? prefs.accent : "style";
  document.documentElement.lang = lang();
}

function fmtNumber(value, digits = 0) {
  return Number(value).toLocaleString(lang(), { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}

function fmtSize(bytes) {
  const units = ["B", "KB", "MB", "GB"];
  let value = Number(bytes) || 0;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${fmtNumber(value, index > 1 ? 1 : 0)} ${units[index]}`;
}

function fmtDuration(seconds) {
  const total = Math.max(0, Math.round(seconds));
  if (total < 60) return `${total} s`;
  const minutes = Math.floor(total / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${hours} h ${String(minutes % 60).padStart(2, "0")} min`;
  return `${Math.floor(hours / 24)} ${t("days_short")}`;
}

function fmtTime(seconds) {
  const value = Number(seconds);
  if (!Number.isFinite(value) || value <= 0) return "—";
  // Accept seconds (normal) or accidental milliseconds from older payloads.
  const ms = value > 1e12 ? value : value > 1e10 ? value : value * 1000;
  const date = new Date(ms);
  if (Number.isNaN(date.getTime())) return "—";
  const sameDay = date.toDateString() === new Date().toDateString();
  const options = sameDay ? { hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" };
  return date.toLocaleString(lang(), options);
}

function now() {
  return Date.now() / 1000;
}

// Load a dictionary on demand (language switch, or a boot race where the
// inline loader's file has not executed yet). Resolves immediately when the
// dictionary is already present.
function ensureLanguage(code) {
  const wanted = code === "es" ? "es" : "en";
  if (I18N[wanted] && Object.keys(I18N[wanted]).length) return Promise.resolve();
  const loaded = wanted === "es"
    ? (typeof I18N_ES !== "undefined" ? I18N_ES : null)
    : (typeof I18N_EN !== "undefined" ? I18N_EN : null);
  if (loaded) { I18N[wanted] = loaded; return Promise.resolve(); }
  return ensureScript("i18n/" + wanted + ".js").then(() => {
    I18N[wanted] = wanted === "es" ? I18N_ES : I18N_EN;
  });
}

const __loadedScripts = new Set();
const __loadingScripts = new Map();
// Lazy scripts are local package files: if one neither loads nor errors
// (stuck WebView fetch), fail instead of leaving the view on "Loading"
// forever. Callers already render view_failed_body on rejection, and a
// later attempt may retry because the in-flight entry is dropped.
const SCRIPT_LOAD_TIMEOUT_MS = 20000;
function ensureScript(src) {
  if (__loadedScripts.has(src)) return Promise.resolve();
  if (__loadingScripts.has(src)) return __loadingScripts.get(src);
  const existing = document.querySelector(`script[data-lazy-src="${src}"]`) || document.querySelector(`script[src="${src}"]`);
  if (existing && existing.dataset.loaded) {
    __loadedScripts.add(src);
    return Promise.resolve();
  }
  // An existing tag is not proof of execution: the boot language script is
  // inserted dynamically and can still be in flight when deferred scripts
  // run, so wait for its load event instead of resolving early.
  const pending = new Promise((resolve, reject) => {
    const node = existing || document.createElement("script");
    let settled = false;
    const forget = () => { if (__loadingScripts.get(src) === pending) __loadingScripts.delete(src); };
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      forget();
      node.remove();
      reject(new Error(src));
    }, SCRIPT_LOAD_TIMEOUT_MS);
    node.addEventListener("load", () => {
      node.dataset.loaded = "1"; __loadedScripts.add(src); forget();
      if (!settled) { settled = true; clearTimeout(timer); resolve(); }
    }, { once: true });
    node.addEventListener("error", () => {
      forget(); node.remove();
      if (!settled) { settled = true; clearTimeout(timer); reject(new Error(src)); }
    }, { once: true });
    if (!existing) {
      node.src = src;
      node.dataset.lazySrc = src;
      node.async = false;
      document.head.appendChild(node);
    } else {
      node.dataset.lazySrc = src;
    }
  });
  __loadingScripts.set(src, pending);
  return pending;
}

// View stylesheets load with their lazy view instead of at startup:
// community.css only serves the help group and feedback, so parsing it
// on every boot taxed users who never open either. Same contract as
// ensureScript: deduped, timed out, retryable after a failure. The
// link is inserted synchronously so the loading skeleton is styled as
// soon as the local file arrives, before the view script runs.
const __loadedStyles = new Set();
const __loadingStyles = new Map();
function ensureStyle(href) {
  if (__loadedStyles.has(href)) return Promise.resolve();
  if (__loadingStyles.has(href)) return __loadingStyles.get(href);
  const existing = document.querySelector(`link[data-lazy-href="${href}"]`)
    || document.querySelector(`link[href="${href}"]`);
  if (existing && existing.dataset.loaded) {
    __loadedStyles.add(href);
    return Promise.resolve();
  }
  const pending = new Promise((resolve, reject) => {
    const node = existing || document.createElement("link");
    let settled = false;
    const forget = () => { if (__loadingStyles.get(href) === pending) __loadingStyles.delete(href); };
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      forget();
      node.remove();
      reject(new Error(href));
    }, SCRIPT_LOAD_TIMEOUT_MS);
    node.addEventListener("load", () => {
      node.dataset.loaded = "1"; __loadedStyles.add(href); forget();
      if (!settled) { settled = true; clearTimeout(timer); resolve(); }
    }, { once: true });
    node.addEventListener("error", () => {
      forget(); node.remove();
      if (!settled) { settled = true; clearTimeout(timer); reject(new Error(href)); }
    }, { once: true });
    if (!existing) {
      node.rel = "stylesheet";
      node.href = href;
      node.dataset.lazyHref = href;
      document.head.appendChild(node);
    } else {
      node.dataset.lazyHref = href;
    }
  });
  __loadingStyles.set(href, pending);
  return pending;
}


const EMOJI = /(?:[\p{Extended_Pictographic}\u{1F1E6}-\u{1F1FF}][\u{FE0F}\u{200D}\u{20E3}\u{1F3FB}-\u{1F3FF}\p{Extended_Pictographic}]*|[\u{FE0F}\u{200D}\u{20E3}]) ?/gu;

function plain(text) {
  return String(text || "").replace(EMOJI, "").replace(/[ \t]+$/gm, "").trim();
}

// Countdowns and elapsed counters refresh themselves once per second.
function until(seconds, doneText = "") {
  return h("span", { class: "until", "data-until": String(seconds), "data-done": doneText }, fmtDuration(seconds - now()));
}

function since(seconds) {
  return h("span", { class: "since", "data-since": String(seconds) }, fmtDuration(now() - seconds));
}

setInterval(() => {
  const moment = now();
  document.querySelectorAll("[data-until]").forEach((node) => {
    const left = Number(node.dataset.until) - moment;
    node.textContent = left > 0 ? fmtDuration(left) : node.dataset.done || fmtDuration(0);
  });
  document.querySelectorAll("[data-since]").forEach((node) => {
    node.textContent = fmtDuration(moment - Number(node.dataset.since));
  });
}, 1000);

function toast(text, kind = "") {
  const box = $("#toasts");
  const node = h("div", { class: `toast ${kind}` }, icon(kind === "bad" ? "alert" : kind === "ok" ? "check" : "info"), h("span", {}, plain(text)));
  box.append(node);
  setTimeout(() => node.classList.add("out"), 3600);
  setTimeout(() => node.remove(), 4000);
  return node;
}

// Global recovery (audit P2-17): an unexpected view error must not leave a
// dead screen with no word. Report once a minute, refresh the pending
// indicators, and never swallow the error (return false / no preventDefault)
// so diagnostics and the boot watchdog keep working.
let lastAppErrorToast = 0;
function reportAppError() {
  try {
    const moment = Date.now();
    if (moment - lastAppErrorToast < 60000) return;
    lastAppErrorToast = moment;
    if (document.getElementById("toasts")) toast(t("app_error_recovered"), "bad");
    if (typeof bridge !== "undefined") bridge.changed();
  } catch (error) { /* recovery must never throw */ }
}
window.addEventListener("error", () => { reportAppError(); });
window.addEventListener("unhandledrejection", () => { reportAppError(); });

let sheetRevision = 0;
let sheetReturnFocus = null;
let sheetOnClose = null;
let sheetBackgroundInert = false;

function sheetFocusable() {
  return [...$("#sheet").querySelectorAll('button, input, select, textarea, a[href], [tabindex]')]
    .filter((node) => !node.disabled && node.tabIndex >= 0 && !node.closest('[inert]')
      && node.getClientRects().length && getComputedStyle(node).visibility !== "hidden");
}

function closeSheet() {
  const sheet = $("#sheet");
  if (sheet.hidden) return;
  const revision = ++sheetRevision;
  const onClose = sheetOnClose;
  sheetOnClose = null;
  sheet.classList.remove("open");
  setTimeout(() => {
    // A newer sheet may already have replaced this one during its animation.
    if (revision !== sheetRevision) return;
    sheet.hidden = true;
    fill(sheet);
    $("#app").inert = sheetBackgroundInert;
    const target = sheetReturnFocus;
    sheetReturnFocus = null;
    if (target && target.isConnected && !target.closest('[inert]')) target.focus({ preventScroll: true });
    // Only acknowledge the current result after the sheet has really closed.
    if (typeof revealVisibleNotices === "function") revealVisibleNotices();
    else if (typeof markVisibleNoticesRead === "function") markVisibleNoticesRead();
  }, 220);
  // Escape, scrim and close must settle an awaiting confirmation too.
  if (onClose) onClose();
}

document.addEventListener("keydown", (event) => {
  if ($("#sheet").hidden) return;
  if (event.key === "Escape") {
    event.preventDefault();
    closeSheet();
  } else if (event.key === "Tab") {
    const nodes = sheetFocusable(), first = nodes[0], last = nodes[nodes.length - 1];
    if (!first) {
      event.preventDefault();
      $("#sheet .sheet-panel").focus({ preventScroll: true });
    } else if (!$("#sheet").contains(document.activeElement) ||
               (event.shiftKey ? document.activeElement === first : document.activeElement === last)) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus({ preventScroll: true });
    }
  }
});

function openSheet(title, body, onClose = null) {
  const sheet = $("#sheet"), revision = ++sheetRevision;
  const previousClose = sheetOnClose;
  sheetOnClose = null;
  if (previousClose) previousClose();
  if (sheet.hidden) {
    sheetReturnFocus = document.activeElement;
    sheetBackgroundInert = $("#app").inert;
  }
  sheetOnClose = onClose;
  const titleId = `sheet-title-${revision}`;
  const panel = h("div", { class: "sheet-panel", role: "dialog", "aria-modal": "true", "aria-labelledby": titleId, tabindex: "-1" },
    h("div", { class: "sheet-head" }, h("h2", { id: titleId }, title), h("button", { class: "icon-btn", "aria-label": t("close"), onclick: closeSheet }, icon("close"))),
    h("div", { class: "sheet-body" }, body));
  fill(sheet, h("div", { class: "sheet-scrim", onclick: closeSheet }), panel);
  sheet.hidden = false;
  $("#app").inert = true;
  requestAnimationFrame(() => {
    if (revision !== sheetRevision) return;
    sheet.classList.add("open");
    (sheetFocusable()[0] || panel).focus({ preventScroll: true });
  });
  return panel;
}

function confirmBox(title, text, okLabel) {
  return new Promise((resolve) => {
    const done = (value) => {
      // Settle the explicit choice before close invokes the dismissal callback.
      resolve(value);
      closeSheet();
    };
    openSheet(title, [
      h("p", { class: "muted" }, text),
      h("div", { class: "row end" },
        h("button", { class: "btn ghost", onclick: () => done(false) }, t("cancel")),
        h("button", { class: "btn danger", onclick: () => done(true) }, okLabel || t("confirm"))),
    ], () => resolve(false));
  });
}

async function copyText(text) {
  let copied = false;
  try {
    await navigator.clipboard.writeText(text);
    copied = true;
  } catch (error) {
    const area = h("textarea", { value: text, style: "position:fixed;opacity:0" });
    document.body.append(area);
    try { area.select(); copied = document.execCommand("copy"); } catch (fallbackError) { /* client refused clipboard */ }
    finally { area.remove(); }
  }
  toast(t(copied ? "copied" : "copy_failed"), copied ? "ok" : "bad");
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

function base64ToBlob(data, type) {
  const binary = atob(data);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return new Blob([bytes], { type });
}

// Readable file name: keeps letters (accents included), digits and spaces; drops characters file systems reject.
function niceName(text, fallback = "file") {
  const clean = String(text || "").replace(/[\u0000-\u001f\/\\:*?"<>|#%{}^~\[\]`]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 60).trim();
  return clean.replace(/^\.+/, "") || fallback;
}

async function sendToChat(blob, name, text = "") {
  if (!window.webxdc || typeof window.webxdc.sendToChat !== "function") throw new Error("unsupported");
  try {
    await window.webxdc.sendToChat({ file: { name, blob }, text });
  } catch (error) {
    // Cancellation is not a reason to open a second chooser. Fall back to the
    // portable base64 representation only for a rejected Blob draft.
    if (error && error.name === "AbortError") return;
    if (blob.size > 40 * 1024 * 1024) throw error;
    await window.webxdc.sendToChat({ file: { name, base64: await blobToBase64(blob) }, text });
  }
}

async function saveFile(blob, name) {
  const file = new File([blob], name, { type: blob.type || "application/octet-stream" });
  let canShare = false;
  try { canShare = !!(navigator.share && navigator.canShare && navigator.canShare({ files: [file] })); }
  catch (_) { /* Unsupported capability detection. */ }
  if (canShare) {
    try { await navigator.share({ files: [file] }); }
    catch (error) { if (!error || error.name !== "AbortError") throw error; }
    return;
  }
  // In a WebXDC sandbox an <a download> can fail silently. Ask the host to
  // open its own chooser instead; some clients offer Save to device there.
  // This API does not report whether the person saved, shared or cancelled.
  if (window.webxdc && typeof window.webxdc.sendToChat === "function") return sendToChat(blob, name);
  const url = URL.createObjectURL(blob);
  const anchor = h("a", { href: url, download: name });
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  toast(t("export_check_download"));
}

function exportSheet(blob, name, text = "") {
  const run = (job) => async () => {
    closeSheet();
    try {
      await job();
    } catch (error) {
      if (!error || error.name !== "AbortError") toast(t("export_failed"), "bad");
    }
  };
  openSheet(t("export"), [
    h("p", { class: "muted small" }, `${name} · ${fmtSize(blob.size)}`),
    h("div", { class: "choice-list" },
      h("button", { class: "choice", onclick: run(() => sendToChat(blob, name, text)) }, icon("chat"),
        h("span", {}, h("b", {}, t("export_chat")), h("small", {}, t("export_chat_hint")))),
      h("button", { class: "choice", onclick: run(() => saveFile(blob, name)) }, icon("share"),
        h("span", {}, h("b", {}, t("export_device")), h("small", {}, t("export_device_hint"))))),
  ]);
}

// Requests travel as webxdc updates (e-mails); answers can arrive minutes later or after the app was closed.
const STALE_MS = 45 * 60 * 1000;
const UPDATE_MAX = 126000; // webxdc caps one update at 128000 bytes
const CODE_REQUEST_MAX = 600000; // large coding projects are split into bounded request updates
const REQUEST_CHUNK = 74000;
// Unanswered requests are resent with the same id (the bot answers a resend from its cache or says it is working).
const RESEND_AFTER = [45000, 90000, 180000, 300000];
const RESENDABLE = 24000; // bytes; bigger requests (attachments) are not stored for a resend
// Past this without any sign from the bot, a request is given up; an acknowledged one gets ACK_WAIT more.
const ANSWER_MS = 12 * 60 * 1000;
const ACK_WAIT = 16 * 60 * 1000;
// The bot lets filekit run up to 2100 s (OP_LIMITS in miniapp.py) before it
// answers with a timeout. Abandoning it at ACK_WAIT and dropping the
// intention let a manual retry mint a fresh nonce and execute the same
// mutation a second time while the first was still running, so filekit
// waits past the server limit plus delivery margin, acked or not.
const OP_WAIT_MS = { filekit: 40 * 60 * 1000 };
const ackWaitMs = (meta) => OP_WAIT_MS[meta.op] || ACK_WAIT;
const answerWaitMs = (meta) => OP_WAIT_MS[meta.op] || ANSWER_MS;

// Idempotency for mutations: one cryptographic nonce per user intention.
// A double tap (same op+args while the first attempt is still in flight)
// returns the in-flight promise instead of sending again, and resends reuse
// the stored payload, nonce included. Once the intention settles, the next
// identical tap is a new intention with a fresh nonce. The bot deduplicates
// by sender+nonce, so even a repeated intention after reopening the app
// returns the original result instead of executing twice. Reads need no
// nonce. This classification mirrors _is_mutation in the bot; unknown ops
// count as mutations (dedupe rather than execute twice).
const READ_OPS = new Set(["hello", "models", "health", "repair", "estado", "search", "youtube_search",
  "music_search", "music_item", "read", "tool", "rates", "weather", "translate", "youtube_thumbs", "books"]);
function isMutation(op, args = {}) {
  if (READ_OPS.has(op)) return false;
  const action = String(args.do || "");
  if (op === "queue" || op === "admin") return !!action;
  if (op === "settings") return !!(args.set && Object.keys(args.set).length) || !!args.reset || "pin" in args;
  if (op === "notas" || op === "enlaces") return (action || "list") !== "list";
  if (op === "owner_only") return "enabled" in args;
  if (op === "maintenance_notice") return "active" in args;
  if (op === "guidance") return args.dismiss === true;
  if (op === "invitacion") return !!args.refresh;
  if (op === "public_groups" || op === "personal_ai" || op === "browser_session")
    return (action || "status") !== "status";
  if (op === "youtube_account" || op === "facebook_account" || op === "tiktok_account")
    return !["status", "poll"].includes(action || "status");
  if (op === "action") return String(args.kind || "") !== "transcript";
  if (op === "filekit") return !["list", "read", "rar_list"].includes(String(args.action || ""));
  if (op === "community") return !["sync", "status", "members", "get_media", "typing"].includes(action || "sync");
  if (op === "feedback") return !["summary", "get", "read", "list"].includes(action || "list");
  return true;
}
function canonicalArgs(value) {
  if (Array.isArray(value)) return "[" + value.map(canonicalArgs).join(",") + "]";
  if (value && typeof value === "object")
    return "{" + Object.keys(value).sort().map((key) => JSON.stringify(key) + ":" + canonicalArgs(value[key])).join(",") + "}";
  return JSON.stringify(value === undefined ? null : value);
}
// Two cyrb53 passes (~106 bits): only a storage key for the intention, the
// in-memory guard below compares the exact canonical form.
function intentionHash(text) {
  const pass = (seed) => {
    let h1 = 0xdeadbeef ^ seed, h2 = 0x41c6ce57 ^ seed;
    for (let i = 0; i < text.length; i += 1) {
      const ch = text.charCodeAt(i);
      h1 = Math.imul(h1 ^ ch, 2654435761);
      h2 = Math.imul(h2 ^ ch, 1597334677);
    }
    h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
    h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
    return (h2 >>> 0).toString(16).padStart(8, "0") + (h1 >>> 0).toString(16).padStart(8, "0");
  };
  return pass(0) + pass(0x9e3779b9);
}
// Persisted resend copies are an allowlist, not a denylist (audit P2-9):
// only operations whose arguments are enums, opaque ids or numbers may be
// written to localStorage in mf.pending / mf.intents. Anything carrying
// free text, URLs, history, sealed secrets or control data (ask, code,
// command, search, translate, queue with a URL, filekit, admin, community,
// feedback text, notes/links text, personal_ai sealed, settings pin...)
// keeps its resend copy in memory only: same-session retries are unchanged,
// but a storage copy or a later opening never sees the payload, and no
// dictionary-checkable hash of it is persisted either. After a reopen the
// pending row (op + rid) still lets the answer arrive and be routed; only
// the automatic resend is unavailable, exactly as for >24 KB payloads and
// the previously excluded sensitive ops.
const RESEND_PERSIST = {
  hello: [], models: [], health: [], estado: [], repair: [], reinstall: [],
  rates: ["history", "days"],
  weather: ["place_id"],
  youtube_thumbs: ["ids", "quality"],
  queue: ["do", "id", "part"],
  settings: ["set", "reset"],
  guidance: ["dismiss"],
  weather_settings: ["do", "on", "place_id"],
  notas: ["do", "id"], enlaces: ["do", "id"],
  feedback: ["do", "id", "revision"],
  books: ["do", "id", "page", "source", "language"],
  browser_session: ["do", "site"],
  personal_ai: ["do"],
  public_groups: ["do"],
};
const TOKEN_VALUE = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$/;
function persistableValue(value) {
  if (typeof value === "boolean") return true;
  if (typeof value === "number") return Number.isFinite(value);
  if (typeof value === "string") return TOKEN_VALUE.test(value);
  if (Array.isArray(value)) return value.length <= 20 && value.every(persistableValue);
  if (value && typeof value === "object") {
    const entries = Object.entries(value);
    return entries.length <= 12 && entries.every(([key, item]) =>
      TOKEN_VALUE.test(key) && (typeof item === "boolean" || typeof item === "number" && Number.isFinite(item) ||
        typeof item === "string" && TOKEN_VALUE.test(item)));
  }
  return false;
}
function persistableRequest(op, args) {
  const allowed = RESEND_PERSIST[op];
  if (!allowed || !args || typeof args !== "object" || Array.isArray(args)) return false;
  return Object.entries(args).every(([key, value]) => allowed.includes(key) && persistableValue(value));
}
// The routing context is persisted with the pending row, so it gets the
// same treatment: keep only navigation/routing tokens, never the prompt,
// the result key (which embeds the query) or free-text params. The full
// context stays in memory for this opening (bridge.ctxs); after a reopen
// the handler receives this scrubbed form and keys its result by rid.
function scrubCtx(ctx) {
  if (!ctx || typeof ctx !== "object" || Array.isArray(ctx)) return null;
  const out = {};
  for (const key of ["kind", "category", "label", "space"])
    if (typeof ctx[key] === "string" && TOKEN_VALUE.test(ctx[key])) out[key] = ctx[key];
  if (ctx.chatImage === true) out.chatImage = true;
  const target = ctx.target;
  if (target && typeof target === "object" && typeof target.view === "string" && TOKEN_VALUE.test(target.view)) {
    const params = {};
    if (target.params && typeof target.params === "object" && !Array.isArray(target.params))
      for (const [key, value] of Object.entries(target.params))
        if (TOKEN_VALUE.test(key) && persistableValue(value) && typeof value !== "object") params[key] = value;
    out.target = { view: target.view, params };
  }
  return Object.keys(out).length ? out : null;
}
function validPersistedPayload(meta) {
  const payload = meta && meta.p;
  return !!(payload && typeof payload === "object" && payload.t === "req" &&
    payload.op === meta.op && persistableRequest(payload.op, payload.args || {}));
}

function newNonce() {
  try {
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    return [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  } catch (_e) {
    let nonce = "";
    while (nonce.length < 32) nonce += Math.random().toString(16).slice(2);
    return nonce.slice(0, 32);
  }
}

// Request id: 8 base36 chars of creation time (ms; 8 chars until 2059) plus
// 12 crypto-random base36 chars. The bot's anti-replay ledger is keyed by
// rid alone, so the random tail keeps ids unguessable; the timestamp prefix
// is what the bot's handover fence uses to tell a fresh session-less request
// from one queued before a cutover. A purely random id (the previous shape)
// left a fresh instance unable to bootstrap through that fence at all.
function newRequestId() {
  const stamp = Date.now().toString(36).padStart(8, "0").slice(-8);
  let tail = "";
  try {
    const bytes = new Uint8Array(24);
    crypto.getRandomValues(bytes);
    for (const byte of bytes) {
      if (byte < 252) tail += (byte % 36).toString(36); // rejection: no modulo bias
      if (tail.length === 12) break;
    }
  } catch (_e) { /* fall through to the Math.random tail below */ }
  while (tail.length < 12) tail += Math.floor(Math.random() * 36).toString(36);
  return stamp + tail;
}

// Minimal response schemas (audit P2-17): a malformed or mismatched answer
// must fail as bad_answer, not crash a view handler or be treated as data.
// Only fields every legitimate answer carries are required; everything
// else stays permissive so server additions never break the client.
const RESPONSE_FIELDS = {
  hello: [["version", "string"]], health: [["version", "string"]],
  estado: [["es", "string"]], models: [["providers", "array"]],
  ask: [["text", "string"]], command: [["text", "string"]],
  tool: [["text", "string"]], translate: [["text", "string"]],
  search: [["results", "array"]], youtube_search: [["results", "array"]],
  music_search: [["results", "array"]], music_item: [["files", "array"]],
  image: [["sent", "boolean"]], queue: [["jobs", "array"]],
  notas: [["notes", "array"]], enlaces: [["links", "array"]],
  guidance: [["dismissed", "boolean"]],
  weather_settings: [["auto", "boolean"]],
};
// Alternatives: any one field with the right type satisfies the schema.
// personal_ai answers providers[] for status/add/... but the handshake
// answers {algorithm, public_key, challenge} instead (CI 2026-12-23).
const RESPONSE_ANY = {
  read: [["html", "string"], ["text", "string"], ["file", "boolean"]],
  rates: [["rates", "object"], ["history", "array"]],
  weather: [["current", "object"], ["candidates", "array"]],
  personal_ai: [["providers", "array"], ["public_key", "string"]],
};
function fieldType(value, kind) {
  if (kind === "array") return Array.isArray(value);
  if (kind === "object") return !!value && typeof value === "object" && !Array.isArray(value);
  return typeof value === kind;
}
function validAnswer(op, answer) {
  if (!answer || typeof answer.ok !== "boolean") return false;
  if (!answer.ok) return typeof answer.error === "string" || answer.error === undefined;
  const data = answer.data;
  // settings legitimately answers with a list of groups; all other ops
  // answer with an object. Scalars/arrays elsewhere are not bot answers.
  if (op === "settings") return Array.isArray(data);
  if (!fieldType(data, "object")) return false;
  for (const [field, kind] of RESPONSE_FIELDS[op] || [])
    if (!fieldType(data[field], kind)) return false;
  const alternatives = RESPONSE_ANY[op];
  if (alternatives && !alternatives.some(([field, kind]) => fieldType(data[field], kind))) return false;
  return true;
}

const bridge = {
  serial: store.get("serial", 0),
  waiting: new Map(),
  intents: new Map(), // canonical op+args -> { id, promise } while a mutation is in flight
  copies: new Map(), // rid -> resend payload, memory only (never persisted unless allowlisted)
  ctxs: new Map(), // rid -> full routing context, memory only; storage keeps scrubCtx()
  keptNonces: new Map(), // intentKey -> {nonce, ts}: filekit cancel/timeout, memory only
  chunks: new Map(),
  // Keep just identifiers for this opening. A failed cleanup can leave even
  // an acknowledged entry in storage indefinitely, including past STALE_MS.
  // Forgetting its tombstone would revive and possibly resend completed work.
  finished: new Set(),
  handlers: {},
  pushes: {},
  watchers: new Set(),
  // In-memory only: end-to-end observations for this opening, never content.
  timings: { sync: null, request: null },
  bootedAt: Date.now(),
  lastSentAt: 0,
  lastRecvAt: 0,
  pending() {
    const pending = store.get("pending", {});
    const limit = Date.now() - STALE_MS;
    let scrubbed = false;
    for (const [id, meta] of Object.entries(pending)) {
      if (this.finished.has(id) || !meta || typeof meta !== "object" || (meta.ts < limit && !meta.ack)) {
        delete pending[id];
        continue;
      }
      // Migration: copies/contexts persisted by older builds under the old
      // denylist are removed on first read, not kept until they expire.
      if (meta.p && !validPersistedPayload(meta)) { delete meta.p; scrubbed = true; }
      const cleanCtx = scrubCtx(meta.ctx);
      if (JSON.stringify(cleanCtx) !== JSON.stringify(meta.ctx || null)) { meta.ctx = cleanCtx; scrubbed = true; }
      if (meta.intent && !Object.prototype.hasOwnProperty.call(RESEND_PERSIST, meta.op)) {
        // An intent hash is only kept for allowlisted (non-sensitive) ops;
        // legacy hashes of free-text intentions are dictionary-checkable.
        meta.intent = null; scrubbed = true;
      }
    }
    if (scrubbed) store.set("pending", pending, true);
    if (!this._intentsScrubbed) {
      this._intentsScrubbed = true;
      const stored = store.get("intents", {});
      let changed = false;
      for (const [hash, meta] of Object.entries(stored))
        if (!meta || !(meta.ts > limit) || !Object.prototype.hasOwnProperty.call(RESEND_PERSIST, meta.op)) {
          delete stored[hash]; changed = true;
        }
      if (changed) store.set("intents", stored, true);
    }
    return pending;
  },
  canResend(id, meta) {
    return !!(meta && (meta.p || this.copies.has(id)) && !this.finished.has(id));
  },
  save(pending, reportFailure = true) {
    // A caller may hold an older snapshot while another reply is settled.
    for (const id of Object.keys(pending)) if (this.finished.has(id)) delete pending[id];
    // Defence in depth: never write a non-allowlisted payload copy, even if
    // a caller rebuilt the snapshot by hand.
    for (const meta of Object.values(pending)) if (meta.p && !validPersistedPayload(meta)) delete meta.p;
    if (store.set("pending", pending, true)) return true;
    // store.set reports failure rather than throwing. Preserve the minimal
    // request metadata, dropping optional resend copies to save space.
    let removed = false;
    const dropped = new Map();
    for (const [id, meta] of Object.entries(pending)) {
      if (meta.p || this.copies.has(id)) removed = true;
      delete meta.p;
      if (this.copies.has(id)) dropped.set(id, this.copies.get(id));
      this.copies.delete(id);
    }
    if (store.set("pending", pending, true)) {
      if (removed) toast(t("storage_resend_limited"), "bad");
      return true;
    }
    // Nothing was saved: the in-memory resend copies are still the only
    // retry path, so a failed save must not destroy them (CI 2026-12-23).
    for (const [id, copy] of dropped) if (!this.finished.has(id)) this.copies.set(id, copy);
    if (reportFailure) toast(t("storage_full"), "bad");
    return false;
  },
  // Lowest serial the listener must start from: chunks of an unfinished answer are replayed after a reopen.
  startSerial() {
    const floors = Object.values(store.get("floors", {})).map((item) => item.s);
    return Math.max(0, Math.min(this.serial, ...floors));
  },
  request(op, args = {}, ctx = null, options = {}) {
    // In-flight guard: the same mutation intention tapped again while the
    // first attempt has not settled is the same intention, not a new one.
    const mutation = isMutation(op, args);
    const intentKey = mutation ? op + "\0" + canonicalArgs(args) : "";
    if (mutation) {
      const inFlight = this.intents.get(intentKey);
      if (inFlight) return { id: inFlight.id, promise: inFlight.promise, duplicate: true };
    }
    const id = newRequestId();
    // The bot rotates this value after every restart. Requests queued under an
    // older session are refused rather than silently repeating provider calls.
    const payload = { t: "req", id, op, args, lang: lang(), session: store.get("botSession", "") };
    if (mutation) payload.nonce = "0".repeat(32); // placeholder, replaced below; keeps size exact
    const size = new Blob([JSON.stringify({ payload })]).size;
    // Resend copy: memory for every small payload (same-session retries),
    // localStorage only for the allowlist above. The intention hash+nonce
    // is persisted under the same rule, so a reopened app reuses the nonce
    // for allowlisted mutations; other intentions are recognized in memory
    // while in flight and by their pending row after a reopen, but no
    // dictionary-checkable hash of free-text args is ever stored.
    const resendable = size <= RESENDABLE;
    const persistable = resendable && persistableRequest(op, args);
    let intentHash = "";
    if (mutation) {
      if (persistable) {
        intentHash = intentionHash(intentKey);
        const stored = store.get("intents", {});
        const limit = Date.now() - STALE_MS;
        for (const [hash, meta] of Object.entries(stored))
          // Entries without an op are legacy hashes of possibly free-text
          // intentions: purge them instead of keeping them checkable.
          if (!meta || !(meta.ts > limit) || !Object.prototype.hasOwnProperty.call(RESEND_PERSIST, meta.op)) delete stored[hash];
        const previous = stored[intentHash];
        payload.nonce = previous && typeof previous.nonce === "string" ? previous.nonce : newNonce();
        stored[intentHash] = { nonce: payload.nonce, ts: Date.now(), op };
        store.set("intents", stored, true);
      } else {
        // A cancelled/timed-out filekit intention kept its nonce in memory
        // so an identical retry in this opening reuses it (bot dedupes);
        // it is never persisted with a hash of its sensitive args.
        const kept = this.keptNonces.get(intentKey);
        payload.nonce = kept && Date.now() - kept.ts < STALE_MS ? kept.nonce : newNonce();
      }
    }
    const reported = Number(window.webxdc.sendUpdateMaxSize) || 128000;
    const maxUpdate = Math.min(UPDATE_MAX, reported);
    const chunkSize = Math.min(REQUEST_CHUNK, Math.floor((maxUpdate - 500) / 4) * 4);
    // Bound the number of stored fragments and do not send an unusable partial request.
    const canSplit = chunkSize >= 1024 && Math.ceil(size * 4 / 3 / chunkSize) <= 12;
    if (size > maxUpdate && (op !== "code" || size > CODE_REQUEST_MAX || !canSplit)) {
      const error = t("request_big");
      toast(error, "bad");
      const promise = Promise.reject(new Error(error));
      promise.catch(() => {});
      return { id: null, promise, error };
    }
    const pending = this.pending();
    pending[id] = { op, ctx: scrubCtx(ctx), quiet: options.quiet === true || op === "youtube_thumbs" || op === "guidance" || op === "books" && ["cover", "search", "archive_files"].includes(args.do), ts: Date.now(), sent: Date.now(), tries: 0, ack: 0, intent: intentHash || null, p: persistable ? payload : null };
    // Never send a potentially chargeable operation if the app cannot retain
    // even its minimal tracking metadata for a later response or reopen.
    if (!this.save(pending, false)) {
      const error = t("storage_request_unsent"), promise = Promise.reject(new Error(error));
      toast(error, "bad");
      promise.catch(() => {});
      return { id: null, promise, error };
    }
    // If storage pressure already dropped the persisted copy, do not keep a
    // memory copy either: the limited-resend notice must stay truthful.
    if (resendable && !(persistable && !pending[id].p)) this.copies.set(id, payload);
    if (ctx) this.ctxs.set(id, ctx);
    const promise = new Promise((resolve, reject) => this.waiting.set(id, { resolve, reject }));
    promise.catch(() => {});
    if (mutation) this.intents.set(intentKey, { id, promise });
    let sent = true;
    if (size > maxUpdate) {
      // Encode UTF-8 first so splitting never divides a Unicode surrogate pair.
      const bytes = new TextEncoder().encode(JSON.stringify(payload));
      let binary = "";
      for (let offset = 0; offset < bytes.length; offset += 8192)
        binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
      const encoded = btoa(binary);
      const count = Math.ceil(encoded.length / chunkSize);
      for (let i = 0; i < count && sent; i += 1)
        sent = this.send({ t: "req_chunk", id, i, n: count,
          s: encoded.slice(i * chunkSize, (i + 1) * chunkSize) });
    } else {
      sent = this.send(payload);
    }
    if (!sent) {
      // The host refused the update synchronously: it may or may not have
      // queued it, so keep the intention nonce (memory/allowlist) for a
      // manual retry and fail this attempt instead of waiting forever.
      const error = t("send_failed");
      toast(error, "bad");
      this.settle({ re: id, ok: false, error }, false, mutation);
      this.changed();
      return { id, promise, error };
    }
    this.changed();
    return { id, promise };
  },
  call(op, args = {}, options = {}) {
    return this.request(op, args, null, options).promise;
  },
  // One place for synchronous host failures (audit P2-17): sendUpdate can
  // throw (host gone, oversized update, bridge variant). Callers decide
  // the recovery; nobody may assume the update was queued.
  send(payload) {
    try {
      this.lastSentAt = Date.now();
      window.webxdc.sendUpdate({ payload }, "");
      return true;
    } catch (error) {
      return false;
    }
  },
  resend(id, pending = this.pending()) {
    const meta = pending[id];
    if (!this.canResend(id, meta)) return false;
    const payload = meta.p || this.copies.get(id); // save() may remove the optional copy
    meta.tries = (meta.tries || 0) + 1;
    meta.sent = Date.now();
    if (!this.save(pending, false)) { toast(t("storage_retry_unsent"), "bad"); return false; }
    if (!this.send(Object.assign({}, payload, { retry: meta.tries }))) {
      toast(t("send_failed"), "bad");
      this.changed();
      return false;
    }
    this.changed();
    return true;
  },
  // The intention settled (answer, timeout or abandonment): the next
  // identical tap is a new intention and must get a fresh nonce.
  dropIntent(id, meta, keepStored = false) {
    for (const [key, intent] of this.intents)
      if (intent.id === id) {
        this.intents.delete(key);
        const nonce = this.copies.get(id) && this.copies.get(id).nonce;
        if (keepStored && nonce) this.keptNonces.set(key, { nonce, ts: Date.now() });
        else if (!keepStored) this.keptNonces.delete(key);
      }
    this.copies.delete(id);
    if (meta && meta.intent && !keepStored) {
      // A duplicate intention under another rid may still be in flight.
      const shared = Object.entries(this.pending()).some(([other, item]) => other !== id && item.intent === meta.intent);
      if (!shared) {
        const stored = store.get("intents", {});
        if (stored[meta.intent]) {
          delete stored[meta.intent];
          store.set("intents", stored, true);
        }
      }
    }
  },
  forget(id) {
    const pending = this.pending();
    // Cancelling the row does not cancel work on the bot: keep a filekit
    // intention stored so an identical retry reuses its nonce (the bot
    // then returns the original result instead of executing twice).
    this.dropIntent(id, pending[id], !!(pending[id] && pending[id].op === "filekit"));
    this.finished.add(id);
    delete pending[id];
    this.save(pending);
    const waiter = this.waiting.get(id);
    if (waiter) waiter.reject(Object.assign(new Error(t("cancelled")), { cancelled: true }));
    this.waiting.delete(id);
    this.ctxs.delete(id);
    this.changed();
  },
  receive(update) {
    const replay = update.serial <= this.serial;
    if (!replay) {
      this.serial = update.serial;
      store.set("serial", this.serial);
    }
    const payload = update.payload;
    if (!payload || typeof payload !== "object") return;
    if (!replay) this.noteContact(payload);
    if (payload.t === "res") this.settle(payload, true);
    else if (payload.t === "chunk") this.piece(payload, update.serial);
    else if (payload.t === "ack") this.acked(payload.re);
    else if (payload.t === "push" && !replay && typeof payload.kind === "string" && Object.prototype.hasOwnProperty.call(this.pushes, payload.kind)) this.pushes[payload.kind](payload.data);
  },
  // Proof of life: the server stamps updates with `at`, so queued mail
  // keeps its age and replays never count. Unstamped servers only prove
  // life by answering a request sent in this opening (settle/acked).
  noteContact(payload) {
    if (!["res", "chunk", "ack", "push"].includes(payload.t)) return;
    const at = Number(payload.at);
    if (!Number.isFinite(at) || at <= 0) return;
    const stamped = Math.min(Date.now(), at * 1000);
    if (stamped > this.lastRecvAt) this.lastRecvAt = stamped;
  },
  acked(id) {
    const pending = this.pending();
    if (typeof id !== "string" || !Object.prototype.hasOwnProperty.call(pending, id)) return;
    if (!pending[id].ack) pending[id].ack = Date.now();
    if (Number(pending[id].sent) >= this.bootedAt) this.lastRecvAt = Date.now();
    this.save(pending);
    this.changed();
  },
  piece(payload, serial) {
    if (typeof payload.re !== "string" || (!this.pending()[payload.re] && !this.waiting.has(payload.re))) return;
    // The bot caps one answer at 3 MB in 22500-char pieces: anything beyond
    // ~140 pieces or inconsistent counts is not a bot answer, drop it rather
    // than buffering tens of MB from a malformed update.
    if (!Number.isInteger(payload.n) || payload.n < 1 || payload.n > 140 || !Number.isInteger(payload.i)
        || payload.i < 0 || payload.i >= payload.n || typeof payload.s !== "string" || payload.s.length > 45000) return;
    const parts = this.chunks.get(payload.re) || [];
    if (parts.n !== undefined && parts.n !== payload.n) return;
    if (parts[payload.i] !== undefined && parts[payload.i] !== payload.s) return;
    parts.n = payload.n;
    if (!parts.length && this.pending()[payload.re]) {
      const floors = store.get("floors", {});
      if (!floors[payload.re]) {
        floors[payload.re] = { s: Math.max(0, serial - 1), ts: Date.now() };
        store.set("floors", floors);
      }
    }
    parts[payload.i] = payload.s;
    this.chunks.set(payload.re, parts);
    if (parts.filter((part) => part !== undefined).length === payload.n) {
      this.chunks.delete(payload.re);
      this.dropFloor(payload.re);
      try {
        this.settle(JSON.parse(parts.join("")), true);
      } catch (error) {
        this.settle({ re: payload.re, ok: false, error: t("bad_answer") }, true);
      }
    }
  },
  dropFloor(id) {
    const floors = store.get("floors", {});
    const limit = Date.now() - STALE_MS;
    let changed = false;
    for (const [key, item] of Object.entries(floors)) {
      if (key === id || item.ts < limit || !this.pending()[key]) {
        delete floors[key];
        changed = true;
      }
    }
    if (changed) store.set("floors", floors);
  },
  settle(answer, received = false, keepStoredIntent = false) {
    if (!answer || typeof answer.re !== "string") return;
    const pending = this.pending();
    const meta = pending[answer.re];
    const waiter = this.waiting.get(answer.re);
    if (!meta && !waiter) return;
    if (!validAnswer(meta && meta.op, answer))
      answer = { re: answer.re, ok: false, error: t("bad_answer") };
    const observed = meta && Number(meta.ts) > 0 ? Date.now() - Number(meta.ts) : -1;
    const group = meta && meta.op === "hello" ? "sync" : meta &&
      ["ask", "image", "code", "read", "search", "youtube_search", "music_search", "music_item", "action", "tool", "translate", "weather"].includes(meta.op) ? "request" : "";
    // Timeouts and locally abandoned requests are not responses. Ignore
    // negative or very old intervals, which are not useful measurements.
    if (received && group && Number.isFinite(observed) && observed >= 0 && observed <= STALE_MS)
      this.timings[group] = { op: meta.op, ms: observed, ok: !!answer.ok };
    this.finished.add(answer.re);
    this.dropIntent(answer.re, meta, keepStoredIntent);
    delete pending[answer.re];
    this.save(pending);
    this.chunks.delete(answer.re);
    this.dropFloor(answer.re);
    const error = answer.ok ? "" : plain(answer.error) || t("failed");
    const data = answer.ok ? answer.data : null;
    // Refresh the session but never repeat the uncertain work automatically.
    if (answer.code === "session_changed" && typeof hello === "function") setTimeout(() => hello(true), 0);
    if (data && typeof data === "object" && !Array.isArray(data) && "quota" in data && typeof onQuota === "function") onQuota(data.quota);
    // Any answer to a request sent in this opening proves the bot is there.
    if (received && meta && Number(meta.sent) >= this.bootedAt) this.lastRecvAt = Date.now();
    // A throwing view handler must not swallow the answer for the waiter.
    // In this opening the handler gets the full in-memory context; after a
    // reopen only the scrubbed persisted context exists.
    if (meta && this.handlers[meta.op]) {
      try { this.handlers[meta.op](answer.ok ? answer.data : null, error, this.ctxs.get(answer.re) || meta.ctx, answer.re, received); }
      catch (_e) { /* waiter below still settles */ }
    }
    this.ctxs.delete(answer.re);
    if (waiter) {
      this.waiting.delete(answer.re);
      if (answer.ok) waiter.resolve(answer.data);
      else waiter.reject(new Error(error));
    }
    this.changed();
  },
  // Evidence only: online = contact within ONLINE_MS (or acked job in its
  // expected silence); connecting = fresh unanswered probe; maintenance =
  // server pause with fresh contact; else offline, never a cached claim.
  linkState(maintenance = false) {
    const ONLINE_MS = 5 * 60 * 1000, CONNECTING_MS = 60 * 1000;
    const nowMs = Date.now();
    const age = this.lastRecvAt ? Math.max(0, nowMs - this.lastRecvAt) : null;
    const entries = Object.values(this.pending() || {});
    const working = entries.some((meta) => meta && meta.ack && nowMs - Number(meta.ack) < ackWaitMs(meta));
    if (working || (age !== null && age <= ONLINE_MS))
      return { code: maintenance ? "maintenance" : "online", age };
    const probe = Math.max(0, ...entries.filter(m => m && !m.ack).map(m => Number(m.sent) || 0));
    if ((!this.lastRecvAt && !this.lastSentAt) || (probe > this.lastRecvAt && nowMs - probe <= CONNECTING_MS))
      return { code: "connecting", age };
    return { code: "offline", age };
  },
  changed() {
    this.watchers.forEach((watch) => watch());
  },
  // Every few seconds: resend what got no sign of life, give up on what is clearly lost.
  tick(eager = false) {
    const pending = this.pending();
    const nowMs = Date.now();
    for (const [id, meta] of Object.entries(pending)) {
      const tries = meta.tries || 0;
      if (meta.ack) {
        if (nowMs - meta.ack > ackWaitMs(meta))
          this.settle({ re: id, ok: false, error: t("no_answer") }, false, meta.op === "filekit");
        else if (nowMs - meta.sent > ackWaitMs(meta) / 2 && tries < RESEND_AFTER.length) this.resend(id, pending);
        continue;
      }
      const wait = RESEND_AFTER[Math.min(tries, RESEND_AFTER.length - 1)] / (eager ? 3 : 1);
      if (this.canResend(id, meta) && tries < RESEND_AFTER.length && nowMs - meta.sent > wait) this.resend(id, pending);
      // Long operations keep asking (same id+nonce) after the fast resends,
      // so a lost ack/answer is recovered instead of silently waiting.
      else if (this.canResend(id, meta) && OP_WAIT_MS[meta.op] && nowMs - meta.sent > 5 * 60 * 1000
               && nowMs - meta.ts < answerWaitMs(meta)) this.resend(id, pending);
      else if (nowMs - meta.ts > answerWaitMs(meta) && (!this.canResend(id, meta) || tries >= RESEND_AFTER.length))
        this.settle({ re: id, ok: false, error: t("no_answer") }, false, meta.op === "filekit");
    }
  },
  // Manual repair: drop half-received answers, resend everything resendable now, refuse the rest.
  repair() {
    this.chunks.clear();
    store.set("floors", {});
    const pending = this.pending();
    for (const [id, meta] of Object.entries(pending)) {
      if (this.canResend(id, meta)) this.resend(id, pending);
      // Repair must not abandon a long operation the bot may still be
      // running just because its payload was too big to store for resend.
      else if (OP_WAIT_MS[meta.op] && Date.now() - meta.ts < OP_WAIT_MS[meta.op]) continue;
      else this.settle({ re: id, ok: false, error: t("no_answer") }, false, meta.op === "filekit");
    }
    this.changed();
  },
  watchExpiry() {
    this.tick(true);
    setInterval(() => this.tick(), 5000);
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") this.tick(true);
    });
    window.addEventListener("focus", () => this.tick(true));
  },
};

// Rich text: fenced code, headings, lists, bold, inline code, links and tap commands, built as DOM nodes.
const INLINE = /(\*\*[^*\n]+\*\*|\*[^*\s](?:[^*\n]*[^*\s])?\*(?![\w*]))|(`[^`\n]+`)|(https?:\/\/[^\s<>"']+[^\s<>"'.,;:!?)\]])|(^|[\s(])(\/[a-zA-Z][\w.@-]*)/g;

function inline(text, hooks) {
  const out = [];
  let last = 0;
  INLINE.lastIndex = 0;
  for (let match = INLINE.exec(text); match; match = INLINE.exec(text)) {
    if (match[1] && match[1][1] !== "*" && /[\w*]/.test(text[match.index - 1] || "")) continue;
    const start = match.index + (match[4] ? match[4].length : 0);
    out.push(text.slice(last, start));
    if (match[1]) out.push(h("strong", {}, match[1].replace(/^\*+|\*+$/g, "")));
    else if (match[2]) out.push(h("code", {}, match[2].slice(1, -1)));
    else if (match[3]) out.push(h("a", { href: "#", class: "link", onclick: (event) => { event.preventDefault(); hooks.link(match[3]); } }, match[3]));
    else out.push(hooks.command(match[5]));
    last = match.index + match[0].length;
  }
  out.push(text.slice(last));
  return out;
}

function rich(text, hooks) {
  const root = h("div", { class: "rich" });
  const blocks = plain(text).split(/```[\w-]*\n?/);
  blocks.forEach((block, index) => {
    if (index % 2 === 1) {
      root.append(h("pre", {}, h("code", {}, block.replace(/\n$/, ""))));
      return;
    }
    let list = null;
    let paragraph = null;
    for (const line of block.split("\n")) {
      const heading = line.match(/^#{1,4}\s+(.*)/);
      const bullet = line.match(/^\s*(?:[-*•·]|\d+[.)])\s+(.*)/);
      if (!line.trim()) {
        list = paragraph = null;
      } else if (heading) {
        list = paragraph = null;
        root.append(h("h4", {}, inline(heading[1], hooks)));
      } else if (bullet) {
        paragraph = null;
        const ordered = /^\s*\d/.test(line);
        if (!list || list.tagName !== (ordered ? "OL" : "UL")) {
          list = h(ordered ? "ol" : "ul");
          root.append(list);
        }
        list.append(h("li", {}, inline(bullet[1], hooks)));
      } else {
        list = null;
        if (paragraph) paragraph.append(h("br"));
        else root.append((paragraph = h("p")));
        append(paragraph, inline(line, hooks));
      }
    }
  });
  return root;
}

// Reader pages arrive as HTML: keep the structure, drop anything active.
// Allowlist by construction (audit P2-11): the parsed tree is never
// imported or serialized; a fresh tree is built node by node with only
// known tags/attributes/URL schemes, so foreign-content (svg/math),
// template/noscript and mutation-XSS shapes cannot survive a reparse in
// another WebView. Unknown tags are unwrapped (children kept); active
// tags are dropped with their content.
const SANITIZE_TAGS = new Set(("p br hr h1 h2 h3 h4 h5 h6 ul ol li dl dt dd " +
  "table thead tbody tfoot tr td th caption colgroup col blockquote pre code " +
  "em strong b i u s small sub sup mark abbr cite q span div section article " +
  "header footer main figure figcaption img a time address details summary").split(" "));
const SANITIZE_DROP = new Set(("script style iframe object embed form input button " +
  "select textarea keygen link meta base title head svg math noscript template " +
  "video audio source track canvas dialog frame frameset applet portal area map").split(" "));

function sanitizeUrl(value, image) {
  // Browsers strip ASCII whitespace/control inside schemes; validate the
  // same normalized form so "java\tscript:" cannot slip past a prefix check.
  const clean = String(value || "").replace(/[\u0000-\u0020\u007f]/g, "");
  if (image) return /^data:image\/(png|jpe?g|gif|webp|avif|bmp)[;,]/i.test(clean) ? clean : "";
  return /^(https?:\/\/|mailto:|#)/i.test(clean) ? clean : "";
}

function sanitize(html, hooks) {
  const doc = new DOMParser().parseFromString(`<div>${String(html || "").slice(0, 2000000)}</div>`, "text/html");
  const source = doc.body.firstChild;
  const fragment = h("div", { class: "page-body" });
  let budget = 30000; // nodes; reader pages are far smaller, abuse is not
  const numeric = (value) => /^\d{1,5}$/.test(value || "") ? value : "";
  const build = (node, parent, depth) => {
    for (const child of [...node.childNodes]) {
      if (budget-- <= 0 || depth > 100) return;
      if (child.nodeType === 3) {
        parent.append(document.createTextNode(child.nodeValue.replace(EMOJI, "")));
        continue;
      }
      if (child.nodeType !== 1) continue; // comments, doctypes, PIs
      const tag = child.tagName.toLowerCase();
      if (SANITIZE_DROP.has(tag)) continue;
      if (!SANITIZE_TAGS.has(tag)) { build(child, parent, depth + 1); continue; }
      if (tag === "img") {
        const src = sanitizeUrl(child.getAttribute("src"), true);
        if (!src) continue; // only inline raster images; no network/tracking
        const img = h("img", { src, alt: String(child.getAttribute("alt") || "").slice(0, 500) });
        const width = numeric(child.getAttribute("width")), height = numeric(child.getAttribute("height"));
        if (width) img.setAttribute("width", width);
        if (height) img.setAttribute("height", height);
        parent.append(img);
        continue;
      }
      const element = document.createElement(tag);
      const title = child.getAttribute("title");
      if (title && ["a", "abbr", "img"].includes(tag)) element.setAttribute("title", title.slice(0, 500));
      if (tag === "article" && child.getAttribute("data-card") === "1") element.setAttribute("data-card", "1");
      if (tag === "td" || tag === "th") {
        for (const name of ["colspan", "rowspan"]) {
          const value = numeric(child.getAttribute(name));
          if (value) element.setAttribute(name, value);
        }
      }
      if (tag === "col") { const span = numeric(child.getAttribute("span")); if (span) element.setAttribute("span", span); }
      if (tag === "ol") { const start = numeric(child.getAttribute("start")); if (start) element.setAttribute("start", start); }
      if (tag === "li") { const value = numeric(child.getAttribute("value")); if (value) element.setAttribute("value", value); }
      if (tag === "time") {
        const datetime = String(child.getAttribute("datetime") || "");
        if (/^[0-9TZ:+.\- ]{1,40}$/.test(datetime)) element.setAttribute("datetime", datetime);
      }
      parent.append(element);
      build(child, element, depth + 1);
      if (tag === "a") {
        const href = sanitizeUrl(child.getAttribute("href"), false);
        if (href) {
          element.classList.add("link");
          element.setAttribute("role", "link");
          element.tabIndex = 0;
          element.addEventListener("keydown", (event) => {
            if (event.key === "Enter") { event.preventDefault(); hooks.href(href); }
          });
          element.addEventListener("click", (event) => {
            event.preventDefault();
            hooks.href(href);
          });
        }
      }
    }
  };
  if (source) build(source, fragment, 0);
  return fragment;
}

function mailBody(href) {
  const match = /[?&]body=([^&]*)/.exec(href);
  return match ? decodeURIComponent(match[1]) : "";
}

// Shared file selection and MIME helpers; no local archive or join engine.
const MIME = { mp4: "video/mp4", m4v: "video/mp4", mov: "video/quicktime", webm: "video/webm", mkv: "video/x-matroska", mp3: "audio/mpeg", m4a: "audio/mp4",
  opus: "audio/ogg", ogg: "audio/ogg", wav: "audio/wav", jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", gif: "image/gif", webp: "image/webp",
  pdf: "application/pdf", zip: "application/zip", epub: "application/epub+zip", txt: "text/plain" };

function mimeOf(name) {
  return MIME[(name.split(".").pop() || "").toLowerCase()] || "application/octet-stream";
}

async function pickFiles(multiple = true) {
  if (window.webxdc.importFiles) return window.webxdc.importFiles({ multiple });
  return new Promise((resolve) => {
    const input = h("input", { type: "file", multiple, style: "display:none", onchange: () => { resolve([...input.files]); input.remove(); } });
    add(document.body, input);
    input.click();
  });
}

const extOf = name => (name.split(".").pop() || "").toLowerCase();
