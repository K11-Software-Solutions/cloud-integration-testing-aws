#!/usr/bin/env python3
"""Load one small claims file, wait for it, then run perf/k6_smoke.js with k6 in Docker against the API.

    python infra/deploy.py          # stack must be deployed (clean mode)
    python scripts/k6_smoke.py      # writes results/sample/k6_smoke.txt

Functional smoke only: LocalStack timings are not AWS performance numbers (tutorial 11).
"""
import json
import os
import subprocess
import sys
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cloudtest.aws import AwsSession, DynamoTable, S3Store  # noqa: E402
from cloudtest.wait import wait_until  # noqa: E402
from data.generate_claims import make_batch, to_csv  # noqa: E402

K6_IMAGE = "grafana/k6:2.4.0"


def main():
    info = json.load(open(os.path.join(ROOT, ".stack-outputs.json"), encoding="utf-8"))
    out, s = info["outputs"], AwsSession()
    batch_id = "k6-" + uuid.uuid4().hex[:6]
    rows, expected = make_batch(5, 1, seed=batch_id)
    S3Store(s.client("s3"), out["InboundBucketName"]).put("inbound/%s.csv" % batch_id, to_csv(rows), {"correlation-id": "corr-" + batch_id})
    batches = DynamoTable(s.client("dynamodb"), out["BatchesTableName"])
    wait_until(lambda: (batches.get({"batch_id": batch_id}) or {}).get("status") == "COMPLETE", timeout=90, what="k6 batch")
    key = json.loads(s.client("secretsmanager").get_secret_value(SecretId=out["ApiKeySecretArn"])["SecretString"])["api_key"]
    base = "http://host.docker.internal:4566/restapis/%s/%s/_user_request_" % (out["ApiId"], out["ApiStage"])
    cmd = ["docker", "run", "--rm", "-i", "--add-host=host.docker.internal:host-gateway",
           "-e", "BASE_URL=" + base, "-e", "API_KEY=" + key, "-e", "CLAIM_ID=" + expected["valid"][0]["claim_id"],
           "-e", "BATCH_ID=" + batch_id, "-e", "K6_NO_COLOR=true", K6_IMAGE, "run", "--quiet", "-"]
    with open(os.path.join(ROOT, "perf", "k6_smoke.js"), "rb") as f:
        proc = subprocess.run(cmd, stdin=f, capture_output=True, text=True)
    text = (proc.stdout + proc.stderr).replace(key, "<api-key>")
    os.makedirs(os.path.join(ROOT, "results", "sample"), exist_ok=True)
    with open(os.path.join(ROOT, "results", "sample", "k6_smoke.txt"), "w", encoding="utf-8") as f:
        f.write("# k6 smoke on LocalStack: functional checks only, NOT a performance result\n")
        f.write("# image %s, exit code %d\n\n" % (K6_IMAGE, proc.returncode))
        f.write(text)
    print(text)
    sys.exit(proc.returncode)


if __name__ == "__main__":
    main()
