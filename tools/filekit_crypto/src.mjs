// X25519 + HKDF-SHA256 + ChaCha20-Poly1305. A fresh key and nonce are used for
// each payload; private keys remain in memory. No Math.random fallback.
//
// Envelope v2 binds every payload to one purpose, the sender tag issued by
// the bot, a short expiry and a hash of the operation context (the cleartext
// arguments), in both the HKDF info and the AEAD additional data. This client
// only emits and opens v2: there is deliberately no v1 fallback, so a forged
// or stale key announcement cannot downgrade a password to the legacy format.
import { x25519 } from '@noble/curves/ed25519.js';
import { chacha20poly1305 } from '@noble/ciphers/chacha.js';
import { hkdf } from '@noble/hashes/hkdf.js';
import { sha256 } from '@noble/hashes/sha2.js';

const PREFIX = 'michiflin-filekit/v2';
const PURPOSES = new Set([
  'import-digest', 'write-text', 'join-hash', 'rar-selection',
  'rar-list-password', 'rar-extract-password',
  'archive-create-password', 'archive-extract-password',
]);
const REPLY_PURPOSES = new Set(['read-reply', 'rar-list-reply']);
const ENVELOPE_TTL = 1800; // seconds; the bot enforces the same bound
const REPLY_TTL = 2700;
const CLOCK_SKEW = 300;
const encoder = new TextEncoder();
const encode = (bytes) => {
  let binary = '';
  for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(binary);
};
const decode = (value) => Uint8Array.from(atob(value), (character) => character.charCodeAt(0));
const rng = () => {
  if (!globalThis.crypto || typeof crypto.getRandomValues !== 'function') throw new Error('secure_random_unavailable');
};
const hex = (bytes) => [...bytes].map((value) => value.toString(16).padStart(2, '0')).join('');

// Length-prefixed UTF-8 fields, hashed identically by the bot
// (filekit_crypto.context_hash), so paths/names cannot blur field boundaries.
function contextHash(fields) {
  if (!Array.isArray(fields) || fields.some((field) => typeof field !== 'string')) {
    throw new Error('secret_invalid');
  }
  const hash = sha256.create();
  for (const field of fields) {
    const raw = encoder.encode(field);
    const length = new Uint8Array(4);
    new DataView(length.buffer).setUint32(0, raw.length, false);
    hash.update(length);
    hash.update(raw);
  }
  return hex(hash.digest());
}

function aad(purpose, keyBinding, sender, exp, context) {
  return encoder.encode(
    `${PREFIX}|${purpose}|${keyBinding}|${sender}|${exp}|${contextHash(context)}`);
}

function protect(publicInfo, text, maxBytes, purpose, context) {
  rng();
  if (!publicInfo || publicInfo.v !== 2 || typeof publicInfo.keyId !== 'string'
      || !/^[a-zA-Z0-9_-]{16,64}$/.test(publicInfo.keyId)
      || typeof publicInfo.sender !== 'string' || !/^[a-f0-9]{32}$/.test(publicInfo.sender)
      || !PURPOSES.has(purpose)) throw new Error('secret_invalid');
  if (typeof text !== 'string') throw new Error('secret_invalid');
  const server = decode(publicInfo.publicKey || '');
  if (server.length !== 32) throw new Error('secret_invalid');
  const plain = encoder.encode(text);
  if (plain.length > maxBytes) throw new Error('input_limit');
  const exp = Math.floor(Date.now() / 1000) + ENVELOPE_TTL;
  const pair = x25519.keygen();
  const nonce = crypto.getRandomValues(new Uint8Array(12));
  let shared, key;
  try {
    shared = x25519.getSharedSecret(pair.secretKey, server);
    key = hkdf(sha256, shared, nonce, encoder.encode(`${PREFIX}/${purpose}`), 32);
    const ciphertext = chacha20poly1305(
      key, nonce, aad(purpose, publicInfo.keyId, publicInfo.sender, exp, context)).encrypt(plain);
    return {
      v: 2, purpose, keyId: publicInfo.keyId, sender: publicInfo.sender, exp,
      ephemeral: encode(pair.publicKey), nonce: encode(nonce), ciphertext: encode(ciphertext),
    };
  } catch (_error) {
    throw new Error('secret_invalid');
  } finally {
    pair.secretKey.fill(0);
    if (shared) shared.fill(0);
    if (key) key.fill(0);
    plain.fill(0);
  }
}

export function seal(publicInfo, password, purpose, context) {
  if (typeof password !== 'string' || password.length > 1024 || /[\u0000\r\n]/.test(password)) throw new Error('invalid_password');
  return protect(publicInfo, password, 4096, purpose, context);
}

export function sealText(publicInfo, text, purpose, context) {
  return protect(publicInfo, text, 70000, purpose, context);
}

export async function hashBlob(blob) {
  if (!(blob instanceof Blob)) throw new Error('invalid_file');
  const hash = sha256.create();
  const width = 4 * 1024 * 1024;
  for (let offset = 0; offset < blob.size; offset += width) {
    const part = blob.slice(offset, Math.min(offset + width, blob.size));
    const buffer = part.arrayBuffer ? await part.arrayBuffer() : await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error('read_failed'));
      reader.readAsArrayBuffer(part);
    });
    hash.update(new Uint8Array(buffer));
  }
  return [...hash.digest()].map((value) => value.toString(16).padStart(2, '0')).join('');
}

export function replyKey() {
  rng();
  const pair = x25519.keygen();
  return { publicKey: encode(pair.publicKey), secretKey: pair.secretKey };
}

export function openReply(reply, envelope, purpose, context, sender) {
  if (!reply || !(reply.secretKey instanceof Uint8Array) || typeof reply.publicKey !== 'string'
      || !envelope || envelope.v !== 2 || envelope.purpose !== purpose
      || !REPLY_PURPOSES.has(purpose)
      || typeof envelope.sender !== 'string' || !/^[a-f0-9]{32}$/.test(envelope.sender)
      || (sender !== undefined && envelope.sender !== sender)
      || !Number.isInteger(envelope.exp)) throw new Error('secret_invalid');
  const now = Math.floor(Date.now() / 1000);
  if (envelope.exp < now - CLOCK_SKEW || envelope.exp > now + REPLY_TTL + CLOCK_SKEW) {
    throw new Error('secret_expired');
  }
  let shared, key;
  try {
    const ephemeral = decode(envelope.ephemeral || ''), nonce = decode(envelope.nonce || ''), ciphertext = decode(envelope.ciphertext || '');
    if (ephemeral.length !== 32 || nonce.length !== 12 || ciphertext.length < 16 || ciphertext.length > 300016) throw new Error('secret_invalid');
    shared = x25519.getSharedSecret(reply.secretKey, ephemeral);
    key = hkdf(sha256, shared, nonce, encoder.encode(`${PREFIX}/${purpose}`), 32);
    return chacha20poly1305(
      key, nonce, aad(purpose, reply.publicKey, envelope.sender, envelope.exp, context)).decrypt(ciphertext);
  } catch (_error) {
    throw new Error('secret_invalid');
  } finally {
    reply.secretKey.fill(0);
    if (shared) shared.fill(0);
    if (key) key.fill(0);
  }
}
