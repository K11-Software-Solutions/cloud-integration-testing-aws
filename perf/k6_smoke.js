// k6 SMOKE test of the claims API on LocalStack: FUNCTIONAL ONLY.
//
// It proves the script, the auth header and the checks work, so the same script is ready for real AWS.
// Response times from LocalStack say nothing about API Gateway or Lambda performance on AWS: LocalStack runs
// on your laptop, has no real throttling, no autoscaling and different cold starts. See tutorial 11.
//
// Run it with:  python scripts/k6_smoke.py      (prepares data, then runs k6 in Docker)
import http from "k6/http";
import { check } from "k6";

export const options = {
  vus: 2,
  iterations: 20,
  thresholds: {
    checks: ["rate==1.0"],         // every functional check must pass
    http_req_failed: ["rate==0"],  // 401/404 are expected below, so they are marked as expected responses
  },
};

const BASE = __ENV.BASE_URL;
const KEY = __ENV.API_KEY;
const CLAIM = __ENV.CLAIM_ID;
const BATCH = __ENV.BATCH_ID;
const expected = http.expectedStatuses(200, 401, 404);

export default function () {
  const ok = http.get(`${BASE}/claims/${CLAIM}`, { headers: { "x-api-key": KEY }, responseCallback: expected });
  check(ok, {
    "claim: 200": (r) => r.status === 200,
    "claim: right id": (r) => r.json("claim_id") === CLAIM,
    "claim: no member name (PHI)": (r) => r.json("member_name") === undefined,
  });

  const noKey = http.get(`${BASE}/claims/${CLAIM}`, { responseCallback: expected });
  check(noKey, { "no key: 401": (r) => r.status === 401 });

  const batch = http.get(`${BASE}/batches/${BATCH}`, { headers: { "x-api-key": KEY }, responseCallback: expected });
  check(batch, {
    "batch: 200": (r) => r.status === 200,
    "batch: COMPLETE": (r) => r.json("status") === "COMPLETE",
  });

  const missing = http.get(`${BASE}/claims/CLM-00000000`, { headers: { "x-api-key": KEY }, responseCallback: expected });
  check(missing, { "unknown claim: 404": (r) => r.status === 404 });
}
