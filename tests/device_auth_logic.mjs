import assert from "node:assert/strict";
import {
  createUserCode,
  normalizeUserCode,
  deviceExpiresAt,
  buildVerificationUri,
  DEVICE_CODE_TTL_MS,
  DEVICE_POLL_INTERVAL
} from "../server/worker/src/device_auth_logic.js";
import { deviceVerificationPage } from "../server/worker/src/device_auth.js";

const code = createUserCode(Uint8Array.from([0,1,2,3,4,5,6,7]));
assert.match(code, /^[A-HJ-NP-Z2-9]{8}$/);
assert.equal(normalizeUserCode(" abcd-efgh "), "ABCDEFGH");
assert.equal(normalizeUserCode("ABCDEFGH"), "ABCDEFGH");
assert.throws(() => normalizeUserCode("ABCD-123"));
assert.throws(() => normalizeUserCode("ABCI-EFGH"));
assert.equal(DEVICE_CODE_TTL_MS, 600000);
assert.equal(DEVICE_POLL_INTERVAL, 3);
assert.equal(deviceExpiresAt(0), "1970-01-01T00:10:00.000Z");
assert.equal(
  buildVerificationUri("https://darkz-chess-api.enzolas140.workers.dev", "ABCD-EFGH"),
  "https://darkz-chess-api.enzolas140.workers.dev/device?code=ABCD-EFGH"
);
assert.equal(
  new URL(buildVerificationUri("https://example.test/", "ABCD-EFGH")).searchParams.get("token"),
  null,
);
const pageResponse = deviceVerificationPage();
assert.equal(pageResponse.status, 200);
assert.match(pageResponse.headers.get("content-type"), /text\/html/);
assert.match(pageResponse.headers.get("cache-control"), /no-store/);
const page = await pageResponse.text();
assert.match(page, /id="approveBtn"/);
assert.match(page, /id="denyBtn"/);
assert.match(page, /\/api\/auth\/["']\+mode/);
assert.match(page, /loginBtn/);
assert.match(page, /registerBtn/);
assert.match(page, /\/api\/device\/approve/);
assert.match(page, /\/api\/device\/deny/);
assert.match(pageResponse.headers.get("content-security-policy"), /frame-ancestors 'none'/);
assert.doesNotMatch(page, /device_code/);
console.log("DEVICE AUTH LOGIC AND VERIFICATION PAGE TESTS: PASS");
