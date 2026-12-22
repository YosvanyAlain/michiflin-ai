// Bridge checks in plain Node: resends with the same id, acks, and chunked answers that survive an app reopen.
"use strict";
const fs = require("fs");
const path = require("path");
const assert = require("assert");

function boot(storage, sent, maximum = 128000, hello = undefined, schedule = setTimeout) {
  const listeners = {};
  const ctx = {
    console, Blob, TextEncoder, btoa, crypto, setTimeout: schedule, clearTimeout, setInterval: () => 0, Date, Math, JSON, Promise, Map, Set, Object, Array, String, Number,
    localStorage: { getItem: (k) => (k in storage ? storage[k] : null), setItem: (k, v) => { storage[k] = String(v); }, removeItem: (k) => { delete storage[k]; } },
    navigator: { language: "es" },
    document: { addEventListener: (n, f) => { listeners[n] = f; }, documentElement: { lang: "es", dataset: {} }, visibilityState: "visible",
      createElement: () => ({ style: {}, setAttribute() {}, append() {}, classList: { add() {}, remove() {}, toggle() {} } }), querySelector: () => null, body: null },
    indexedDB: undefined, hello,
  };
  ctx.window = ctx;
  ctx.window.webxdc = { sendUpdate: (update) => sent.push(update.payload), selfAddr: "me@x", selfName: "Me", sendUpdateMaxSize: maximum };
  ctx.window.addEventListener = () => {};
  const vm = require("vm");
  vm.createContext(ctx);
  for (const file of ["i18n/es.js", "i18n/en.js", "i18n/index.js", "core.js"]) vm.runInContext(fs.readFileSync(path.join(__dirname, "..", "webxdc", file), "utf8"), ctx, { filename: file });
  return vm.runInContext("bridge", ctx);
}

const storage = {};
let sent = [];
let bridge = boot(storage, sent);

// 1. a request is resent with the same id and an increasing retry counter
const { id } = bridge.request("search", { q: "gatos" });
assert.strictEqual(sent.length, 1);
assert.ok(bridge.lastSentAt > 0, "normal sends update the quiet-refresh clock");
const pending = bridge.pending();
pending[id].sent -= 50000;
bridge.save(pending);
bridge.lastSentAt = 0;
bridge.tick();
assert.ok(bridge.lastSentAt > 0, "a resend also updates the quiet-refresh clock");
assert.strictEqual(sent.length, 2);
assert.strictEqual(sent[1].id, id);
assert.strictEqual(sent[1].retry, 1);

// 2. an ack stops the fast resends
bridge.receive({ serial: 1, payload: { t: "ack", re: id } });
const after = bridge.pending();
after[id].sent -= 200000;
bridge.save(after);
bridge.tick();
assert.strictEqual(sent.length, 2, "acknowledged requests wait instead of resending");

// 3. half of a chunked answer arrives, the app closes, reopens and replays from the floor
const answer = JSON.stringify({ t: "res", re: id, ok: true, data: { text: "y".repeat(50) } });
const half = Math.ceil(answer.length / 2);
bridge.receive({ serial: 2, payload: { t: "chunk", re: id, i: 0, n: 2, s: answer.slice(0, half) } });
assert.ok(bridge.pending()[id], "still waiting for the second chunk");
assert.strictEqual(bridge.startSerial(), 1, "listener restarts before the first chunk");
sent = [];
bridge = boot(storage, sent); // reopen: the in-memory chunks are gone
let pushes = 0;
bridge.pushes.job = () => { pushes += 1; };
let settled = null;
bridge.handlers.search = (data) => { settled = data; };
const from = bridge.startSerial();
const log = [
  { serial: 1, payload: { t: "ack", re: id } },
  { serial: 2, payload: { t: "chunk", re: id, i: 0, n: 2, s: answer.slice(0, half) } },
  { serial: 3, payload: { t: "push", kind: "job", data: {} } },
  { serial: 4, payload: { t: "chunk", re: id, i: 1, n: 2, s: answer.slice(half) } },
];
log.filter((u) => u.serial > from).forEach((u) => bridge.receive(u));
assert.deepStrictEqual(settled, { text: "y".repeat(50) });
assert.strictEqual(pushes, 1, "new pushes are delivered once");
assert.strictEqual(Object.keys(bridge.pending()).length, 0);
assert.strictEqual(bridge.startSerial(), 4, "floor dropped once the answer is complete");

// 4. repair resends what can be resent and gives up on the rest
const second = bridge.request("rates", {});
const pend = bridge.pending();
pend[second.id].p = null;
bridge.save(pend);
const third = bridge.request("search", { q: "x" });
let failed = 0;
second.promise.catch(() => { failed += 1; });
sent = sent.slice(0, 0);
bridge.repair();
setImmediate(() => {
  assert.strictEqual(failed, 1); // promise rejection microtask has been processed
  assert.ok(bridge.pending()[third.id], "resendable request kept");
  console.log("bridge ok");
});

// 5. A project larger than one update is split in bounded UTF-8-safe parts.
{
  const chunksSent = [];
  const separate = boot({}, chunksSent);
  const timestamps = [];
  let last = 0;
  Object.defineProperty(separate, 'lastSentAt', { get: () => last, set: value => { last = value; timestamps.push(value); } });
  const project = { text: 'continue', files: [{ path: 'x.txt', text: '🌴á'.repeat(35000) }] };
  const sentRequest = separate.request('code', project);
  assert.ok(sentRequest.id);
  assert.ok(chunksSent.length > 1);
  assert.equal(timestamps.length, chunksSent.length, 'every chunk updates the quiet-refresh clock');
  assert.ok(timestamps.every(value => value > 0));
  assert.ok(chunksSent.every(p => p.t === 'req_chunk' && p.id === sentRequest.id && p.s.length <= 74000));
  const reconstructed = JSON.parse(Buffer.from(chunksSent.map(p => p.s).join(''), 'base64').toString('utf8'));
  assert.strictEqual(reconstructed.args.files[0].text, project.files[0].text);
  assert.strictEqual(reconstructed.op, 'code');
  assert.strictEqual(separate.pending()[sentRequest.id].p, null, 'large projects are not silently resent');
}

// 6. A changed bot session refreshes only; the uncertain request is not repeated.
{
  const sent = [];
  let refreshed = 0;
  const timers = [];
  const safe = boot({ "mf.botSession": JSON.stringify("old-process") }, sent, 128000, (force) => {
    assert.strictEqual(force, true);
    refreshed += 1;
  }, (callback, delay) => { timers.push({ callback, delay }); return timers.length; });
  const requested = safe.request("image", { prompt: "fixture" });
  assert.strictEqual(sent[0].session, "old-process");
  safe.receive({ serial: 1, payload: { t: "chunk", re: requested.id, i: 0, n: 2, s: "partial" } });
  assert.strictEqual(safe.chunks.size, 1);
  safe.receive({ serial: 2, payload: { t: "res", re: requested.id, ok: false, code: "session_changed", error: "check charges" } });
  assert.strictEqual(safe.chunks.size, 0);
  safe.receive({ serial: 3, payload: { t: "chunk", re: requested.id, i: 1, n: 2, s: "late" } });
  assert.strictEqual(safe.chunks.size, 0, "late fragments for a settled request are ignored");
  assert.strictEqual(timers.length, 1);
  assert.strictEqual(timers[0].delay, 0);
  timers[0].callback(); // exercise the scheduled refresh deterministically
  assert.strictEqual(refreshed, 1);
  assert.strictEqual(sent.filter(item => item.op === "image").length, 1);
}

// 7. Respect a messenger's advertised smaller update limit when splitting.
{
  const sent = [];
  const small = boot({}, sent, 60000);
  const requested = small.request('code', { text:'x', files:[{path:'x.txt', text:'é'.repeat(60000)}] });
  assert.ok(requested.id);
  assert.ok(sent.length > 1);
  assert.ok(sent.every(payload => new Blob([JSON.stringify({payload})]).size <= 60000));
  const decoded = JSON.parse(Buffer.from(sent.map(p => p.s).join(''), 'base64').toString('utf8'));
  assert.equal(decoded.args.files[0].text.length, 60000);
}

// 8. Request ids are long and unique; malformed chunks cannot wedge an answer.
{
  const sent = [];
  const b = boot({}, sent);
  const ids = new Set();
  for (let i = 0; i < 50; i += 1) {
    const { id } = b.request("search", { q: "x" + i });
    assert.ok(id.length >= 16, "rid is not guessable from the clock");
    ids.add(id);
  }
  assert.strictEqual(ids.size, 50);
  const target = [...ids][0];
  // Inconsistent piece count and conflicting duplicate are dropped.
  b.receive({ serial: 1, payload: { t: "chunk", re: target, i: 0, n: 2, s: '{"re":"' + target + '","ok":true,' } });
  b.receive({ serial: 2, payload: { t: "chunk", re: target, i: 1, n: 3, s: '"data":1}' } });
  b.receive({ serial: 3, payload: { t: "chunk", re: target, i: 0, n: 2, s: "conflict" } });
  assert.ok(b.pending()[target], "malformed pieces do not settle the request");
  b.receive({ serial: 4, payload: { t: "chunk", re: target, i: 1, n: 2, s: '"data":1}' } });
  assert.ok(!b.pending()[target], "consistent pieces settle the request");
  // Oversized piece counts are refused outright.
  const other = [...ids][1];
  b.receive({ serial: 5, payload: { t: "chunk", re: other, i: 0, n: 1000, s: "x" } });
  assert.strictEqual(b.chunks.size, 0);
}

// 9. A throwing view handler does not swallow the answer for the waiter.
{
  const sent = [];
  const b = boot({}, sent);
  b.handlers.search = () => { throw new Error("view boom"); };
  const { id, promise } = b.request("search", { q: "y" });
  b.receive({ serial: 1, payload: { t: "res", re: id, ok: true, data: { hits: 1 } } });
  promise.then((data) => assert.deepStrictEqual(data, { hits: 1 }));
}

// 10. Mutations carry a per-intention nonce; a double tap in flight sends once.
{
  const storage = {};
  const sent = [];
  const b = boot(storage, sent);
  const first = b.request("queue", { do: "resend", id: "job1", part: 1 });
  assert.strictEqual(sent.length, 1);
  assert.match(sent[0].nonce, /^[0-9a-f]{32}$/, "mutation carries a cryptographic nonce");
  const doubleTap = b.request("queue", { part: 1, id: "job1", do: "resend" }); // same intention, key order aside
  assert.strictEqual(sent.length, 1, "double tap does not send again");
  assert.strictEqual(doubleTap.id, first.id);
  assert.strictEqual(doubleTap.promise, first.promise);
  // A different intention in flight is not blocked.
  const other = b.request("queue", { do: "resend", id: "job2", part: 1 });
  assert.strictEqual(sent.length, 2);
  assert.notStrictEqual(sent[1].nonce, sent[0].nonce);
  // Reads carry no nonce and are not deduplicated.
  b.request("search", { q: "x" });
  b.request("search", { q: "x" });
  assert.strictEqual(sent.length, 4);
  assert.ok(!("nonce" in sent[2]) && !("nonce" in sent[3]), "reads have no nonce");
  // Sensitive mutations get a nonce but persist neither payload nor intention.
  const note = b.request("notas", { do: "add", text: "secreto" });
  const noteTap = b.request("notas", { do: "add", text: "secreto" });
  assert.match(sent[4].nonce, /^[0-9a-f]{32}$/);
  assert.strictEqual(noteTap.id, note.id, "sensitive double tap still guarded in memory");
  assert.strictEqual(sent.length, 5);
  assert.ok(!JSON.stringify(storage).includes("secreto"), "sensitive payload/intention not persisted");
  // After the intention settles, the same tap is a new intention: fresh nonce.
  b.receive({ serial: 1, payload: { t: "res", re: first.id, ok: true, data: {} } });
  const again = b.request("queue", { do: "resend", id: "job1", part: 1 });
  assert.strictEqual(sent.length, 6);
  assert.notStrictEqual(again.id, first.id);
  assert.notStrictEqual(sent[5].nonce, sent[0].nonce, "new intention, new nonce");
  // Reopening with the intention still unsettled reuses its nonce (the bot
  // then answers with the original result instead of executing twice).
  const reopenedSent = [];
  const reopened = boot(storage, reopenedSent);
  const retry = reopened.request("queue", { do: "resend", id: "job1", part: 1 });
  assert.strictEqual(reopenedSent.length, 1);
  assert.strictEqual(reopenedSent[0].nonce, sent[5].nonce, "unsettled intention reuses its nonce after reopen");
  assert.notStrictEqual(retry.id, again.id);
  // Resends of the same request keep id and nonce.
  const pending = reopened.pending();
  pending[retry.id].sent -= 50000;
  reopened.save(pending);
  reopened.tick();
  assert.strictEqual(reopenedSent.length, 2);
  assert.strictEqual(reopenedSent[1].id, retry.id);
  assert.strictEqual(reopenedSent[1].nonce, sent[5].nonce);
  assert.strictEqual(reopenedSent[1].retry, 1);
}
