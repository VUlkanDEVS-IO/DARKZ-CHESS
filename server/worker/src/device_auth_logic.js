const USER_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";

export const DEVICE_CODE_TTL_MS = 10 * 60 * 1000;
export const DEVICE_POLL_INTERVAL = 3;
export const DEVICE_USER_CODE_LENGTH = 8;

export function createUserCode(randomBytes) {
  if (!(randomBytes instanceof Uint8Array) || randomBytes.length < DEVICE_USER_CODE_LENGTH) {
    throw new TypeError("Eight or more cryptographically random bytes are required.");
  }
  let code = "";
  for (let index = 0; index < DEVICE_USER_CODE_LENGTH; index += 1) {
    // The alphabet contains exactly 32 symbols, so masking avoids modulo bias.
    code += USER_CODE_ALPHABET[randomBytes[index] & 31];
  }
  return code;
}

export function normalizeUserCode(value) {
  if (typeof value !== "string") throw new TypeError("A device user code is required.");
  const code = value.toUpperCase().replace(/[\\s-]/g, "");
  if (code.length !== DEVICE_USER_CODE_LENGTH || [...code].some(character => !USER_CODE_ALPHABET.includes(character))) {
    throw new TypeError("Invalid device code.");
  }
  return code;
}

export function deviceExpiresAt(nowMs = Date.now()) {
  if (!Number.isFinite(nowMs)) throw new TypeError("A valid timestamp is required.");
  return new Date(nowMs + DEVICE_CODE_TTL_MS).toISOString();
}

export function buildVerificationUri(apiBase, userCode) {
  const code = normalizeUserCode(userCode);
  const base = new URL(apiBase);
  if (base.protocol !== "https:" && base.hostname !== "localhost" && base.hostname !== "127.0.0.1") {
    throw new TypeError("Device login requires HTTPS.");
  }
  const verification = new URL("/device", base.origin);
  verification.searchParams.set("code", code.match(/.{4}/g).join("-"));
  return verification.toString();
}
