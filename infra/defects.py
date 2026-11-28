"""The catalogue of planted defects, and how each one changes the deployed stack.

Each defect is a realistic cloud bug. Clean mode switches them all off; defects mode switches them all on;
--defects D03 switches on just one. Some live in the function code (read from the DEFECTS environment
variable), some in the infrastructure (applied to the CloudFormation template before it is deployed).
"""
import copy

DEFECTS = {
    "D01": ("Non-idempotent handler",
            "The batch idempotency guard is skipped and batch counters are added to, so a duplicate S3 event "
            "reloads the file: the load-complete message is sent twice, rejects are queued twice and the batch "
            "counts double. (The claims table itself looks fine, because items are keyed by claim_id.)"),
    "D02": ("Missing dead-letter queue",
            "The intake queue has no redrive policy, so a poison file is retried forever and never reaches the DLQ."),
    "D03": ("PHI written to logs",
            "When a row is rejected the whole CSV row is logged, including member name and date of birth."),
    "D04": ("Over-broad IAM policy",
            "The validator role gets dynamodb:* and s3:* on every resource (Resource \"*\")."),
    "D05": ("Wrong retry and timeout settings",
            "maxReceiveCount is 1, so one transient failure sends a good file to the DLQ, and the function timeout "
            "is raised to 25 s while the queue visibility timeout stays 30 s (AWS advises at least 6x)."),
    "D06": ("Hard-coded secret",
            "The API key is written into the template as a literal and passed to the API function as a plain "
            "environment variable instead of being read from Secrets Manager."),
    "D07": ("Unhandled throttling",
            "SDK retries are switched off and BatchWriteItem UnprocessedItems are ignored, so throttled writes are "
            "silently lost or fail the whole file."),
    "D08": ("Wrong load-complete counts",
            "The SNS message and batch record count rejected rows as loaded."),
    "D09": ("API returns PHI",
            "GET /claims/{id} returns every stored attribute, including member name and date of birth."),
    "D10": ("Correlation id missing from logs",
            "Log lines no longer carry the correlation id, so one file's journey cannot be found in CloudWatch Logs."),
}

# Planted literal for D06. It only exists when D06 is on; clean mode generates a random key at deploy time.
HARDCODED_API_KEY = "k11-lab-hardcoded-api-key-0000000001"


def parse(mode="clean", defects=None):
    """Return the sorted list of active defect ids for a mode and an optional comma-separated override."""
    if defects:
        ids = {d.strip().upper() for d in str(defects).split(",") if d.strip()}
        unknown = ids - set(DEFECTS)
        if unknown:
            raise ValueError("Unknown defect id(s): %s. Known: %s" % (sorted(unknown), ", ".join(DEFECTS)))
        return sorted(ids)
    if mode == "clean":
        return []
    if mode == "defects":
        return sorted(DEFECTS)
    raise ValueError("mode must be 'clean' or 'defects', not %r" % mode)


def apply(template, active):
    """Return a copy of the template (a dict) with the infrastructure defects applied."""
    t = copy.deepcopy(template)
    r = t["Resources"]
    if "D02" in active:
        r["IntakeQueue"]["Properties"].pop("RedrivePolicy", None)
    if "D04" in active:
        statements = r["ValidatorRole"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
        statements.append({"Sid": "QuickFixForAccessDenied", "Effect": "Allow",
                           "Action": ["dynamodb:*", "s3:*"], "Resource": "*"})
    if "D05" in active:
        if "RedrivePolicy" in r["IntakeQueue"]["Properties"]:
            r["IntakeQueue"]["Properties"]["RedrivePolicy"]["maxReceiveCount"] = 1
        r["ValidatorFunction"]["Properties"]["Timeout"] = 25
    if "D06" in active:
        secret = r["ApiKeySecret"]["Properties"]
        secret.pop("GenerateSecretString", None)
        secret["SecretString"] = '{"client": "claims-lab", "api_key": "%s"}' % HARDCODED_API_KEY
        r["ApiFunction"]["Properties"]["Environment"]["Variables"]["API_KEY"] = HARDCODED_API_KEY
    return t
