#!/usr/bin/env python3
"""Package the Lambda code and deploy infra/template.yaml with CloudFormation.

    python infra/deploy.py                          # LocalStack (http://localhost:4566), clean mode
    python infra/deploy.py --mode defects           # every planted defect on
    python infra/deploy.py --defects D02,D05        # chosen defects only
    python infra/deploy.py --delete                 # remove the stack
    python infra/deploy.py --target aws --artifact-bucket my-bucket --region us-east-1
                                                    # a real AWS account: NOT RUN for this repo (tutorial 11)

The stack is deleted and created fresh on every deploy, so each test session starts from a known state.
Outputs (bucket names, queue URLs, API id ...) are written to .stack-outputs.json for the tests.
"""
import argparse
import io
import json
import os
import sys
import time
import zipfile

import boto3
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from infra import defects as catalogue  # noqa: E402

STACK = "claims-lab"
OUTPUTS_FILE = os.path.join(ROOT, ".stack-outputs.json")
LOCALSTACK_URL = "http://localhost:4566"


def session_kwargs(target, region):
    if target == "localstack":
        return {"region_name": region, "aws_access_key_id": "test", "aws_secret_access_key": "test"}
    return {"region_name": region}  # real AWS: your normal credentials (profile, SSO, env vars)


def clients(target, region):
    kw = session_kwargs(target, region)
    endpoint = os.environ.get("AWS_ENDPOINT_URL", LOCALSTACK_URL) if target == "localstack" else None
    s = boto3.session.Session(**kw)
    return lambda name: s.client(name, endpoint_url=endpoint)


def build_zip():
    """Zip app/claims_app. boto3 is already in the Lambda Python runtime, so there are no dependencies to add."""
    buf = io.BytesIO()
    src = os.path.join(ROOT, "app")
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for folder, dirs, files in os.walk(os.path.join(src, "claims_app")):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for f in sorted(files):
                if f.endswith(".py"):
                    full = os.path.join(folder, f)
                    z.write(full, os.path.relpath(full, src).replace("\\", "/"))
    return buf.getvalue()


def load_template():
    with open(os.path.join(HERE, "template.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def rendered_template(active):
    return catalogue.apply(load_template(), set(active))


def stack_exists(cfn, name):
    try:
        status = cfn.describe_stacks(StackName=name)["Stacks"][0]["StackStatus"]
        return status != "DELETE_COMPLETE"
    except cfn.exceptions.ClientError:
        return False


def empty_bucket(s3, bucket):
    try:
        while True:
            page = s3.list_object_versions(Bucket=bucket)
            objs = [{"Key": o["Key"], "VersionId": o["VersionId"]} for o in page.get("Versions", []) + page.get("DeleteMarkers", [])]
            if not objs:
                break
            s3.delete_objects(Bucket=bucket, Delete={"Objects": objs})
    except s3.exceptions.ClientError:
        pass


def delete_stack(c, name, log=print):
    cfn = c("cloudformation")
    if not stack_exists(cfn, name):
        return
    log("Deleting stack %s ..." % name)
    for res in cfn.describe_stack_resources(StackName=name)["StackResources"]:
        if res["ResourceType"] == "AWS::S3::Bucket":
            empty_bucket(c("s3"), res["PhysicalResourceId"])
        if res["ResourceType"] == "AWS::SecretsManager::Secret":
            # Without this, a new stack could not reuse the name for the 7-30 day recovery window.
            try:
                c("secretsmanager").delete_secret(SecretId=res["PhysicalResourceId"], ForceDeleteWithoutRecovery=True)
            except Exception:
                pass
    cfn.delete_stack(StackName=name)
    cfn.get_waiter("stack_delete_complete").wait(StackName=name, WaiterConfig={"Delay": 2, "MaxAttempts": 150})


def deploy(target="localstack", mode="clean", defects=None, region="us-east-1", artifact_bucket=None,
           stack=STACK, log=print):
    active = catalogue.parse(mode, defects)
    c = clients(target, region)
    s3, cfn = c("s3"), c("cloudformation")
    t0 = time.perf_counter()

    delete_stack(c, stack, log)

    bucket = artifact_bucket or ("claims-lab-artifacts" if target == "localstack" else None)
    if not bucket:
        raise SystemExit("--artifact-bucket is required for --target aws")
    if target == "localstack":
        try:
            s3.create_bucket(Bucket=bucket)
        except (s3.exceptions.BucketAlreadyOwnedByYou, s3.exceptions.BucketAlreadyExists):
            pass
    key = "claims-lab/claims_app-%d.zip" % int(time.time() * 1000)
    s3.put_object(Bucket=bucket, Key=key, Body=build_zip())

    body = json.dumps(rendered_template(active))
    # Fault injection is on for LocalStack. On AWS it stays off unless you set LAB_ALLOW_CHAOS=true (sandbox only).
    chaos = target == "localstack" or os.environ.get("LAB_ALLOW_CHAOS") == "true"
    params = {"ArtifactBucket": bucket, "ArtifactKey": key, "AllowChaos": "true" if chaos else "false",
              "Defects": ",".join(active)}
    log("Creating stack %s on %s (defects: %s) ..." % (stack, target, ",".join(active) or "none"))
    cfn.create_stack(StackName=stack, TemplateBody=body, Capabilities=["CAPABILITY_NAMED_IAM"],
                     Parameters=[{"ParameterKey": k, "ParameterValue": v} for k, v in params.items()],
                     Tags=[{"Key": "project", "Value": "k11-claims-lab"}, {"Key": "defects", "Value": ",".join(active) or "none"}])
    try:
        cfn.get_waiter("stack_create_complete").wait(StackName=stack, WaiterConfig={"Delay": 2, "MaxAttempts": 300})
    except Exception:
        events = cfn.describe_stack_events(StackName=stack)["StackEvents"]
        bad = [e for e in events if "FAILED" in e.get("ResourceStatus", "")]
        for e in bad[:10]:
            log("  %s %s: %s" % (e["LogicalResourceId"], e["ResourceStatus"], e.get("ResourceStatusReason")))
        raise
    outputs = {o["OutputKey"]: o["OutputValue"] for o in cfn.describe_stacks(StackName=stack)["Stacks"][0].get("Outputs", [])}
    info = {"target": target, "region": region, "stack": stack, "defects": active, "allow_chaos": params["AllowChaos"],
            "deploy_seconds": round(time.perf_counter() - t0, 1), "outputs": outputs}
    with open(OUTPUTS_FILE, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2)
    log("Stack ready in %.0f s. Outputs written to %s" % (info["deploy_seconds"], os.path.relpath(OUTPUTS_FILE, ROOT)))
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", choices=["localstack", "aws"], default="localstack")
    ap.add_argument("--mode", choices=["clean", "defects"], default="clean")
    ap.add_argument("--defects", help="comma-separated ids, e.g. D02,D05 (overrides --mode)")
    ap.add_argument("--region", default=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"))
    ap.add_argument("--artifact-bucket", help="real AWS only: an existing bucket for the code zip")
    ap.add_argument("--stack", default=STACK)
    ap.add_argument("--delete", action="store_true", help="delete the stack and exit")
    ap.add_argument("--print-template", action="store_true", help="print the rendered template (JSON) and exit")
    a = ap.parse_args()
    if a.print_template:
        print(json.dumps(rendered_template(catalogue.parse(a.mode, a.defects)), indent=2))
        return
    if a.delete:
        delete_stack(clients(a.target, a.region), a.stack)
        return
    info = deploy(a.target, a.mode, a.defects, a.region, a.artifact_bucket, a.stack)
    for k, v in info["outputs"].items():
        print("  %-22s %s" % (k, v))


if __name__ == "__main__":
    main()
