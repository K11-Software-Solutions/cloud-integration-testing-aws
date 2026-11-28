"""IAM least privilege as STATIC POLICY CHECKS. Read this label carefully:

These tests read the policies (from the template, and from the IAM API of the deployed stack) and check what
they ALLOW. They do not prove that AWS DENIES anything: LocalStack's free community image does not enforce
IAM, so a function with no permissions would still work here. Enforcement can only be tested on real AWS
(or a paid LocalStack plan); see tutorial 08 and the NOT RUN outline in tutorial 11.
"""
import json
import urllib.parse

import pytest

ALLOWED = {  # the only actions each function needs
    "ValidatorRole": {"logs:CreateLogStream", "logs:PutLogEvents", "s3:GetObject", "sqs:ReceiveMessage",
                      "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ChangeMessageVisibility", "sqs:SendMessage",
                      "dynamodb:BatchWriteItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:GetItem",
                      "sns:Publish"},
    "SummaryRole": {"logs:CreateLogStream", "logs:PutLogEvents", "dynamodb:Query", "s3:PutObject"},
    "ApiRole": {"logs:CreateLogStream", "logs:PutLogEvents", "dynamodb:GetItem", "dynamodb:Query",
                "secretsmanager:GetSecretValue"},
}
ROLE_NAMES = {"ValidatorRole": "claims-lab-validator-role", "SummaryRole": "claims-lab-summary-role",
              "ApiRole": "claims-lab-api-role"}


def _listify(v):
    return v if isinstance(v, list) else [v]


def _statements(role_props):
    for policy in role_props.get("Policies", []):
        for s in _listify(policy["PolicyDocument"]["Statement"]):
            yield s


@pytest.mark.offline
@pytest.mark.parametrize("role", sorted(ALLOWED))
def test_no_wildcard_actions(template, role):
    props = template["Resources"][role]["Properties"]
    bad = [a for s in _statements(props) for a in _listify(s["Action"]) if "*" in a]
    assert not bad, "%s allows wildcard actions %s" % (role, bad)


@pytest.mark.offline
@pytest.mark.parametrize("role", sorted(ALLOWED))
def test_no_wildcard_resources(template, role):
    props = template["Resources"][role]["Properties"]
    bad = [s.get("Sid") for s in _statements(props) if "*" in _listify(s.get("Resource"))]
    assert not bad, "%s has Resource \"*\" in statement(s) %s" % (role, bad)


@pytest.mark.offline
@pytest.mark.parametrize("role", sorted(ALLOWED))
def test_only_the_actions_the_function_needs(template, role):
    props = template["Resources"][role]["Properties"]
    actions = {a for s in _statements(props) for a in _listify(s["Action"])}
    assert actions <= ALLOWED[role], "%s: unexpected actions %s" % (role, sorted(actions - ALLOWED[role]))


@pytest.mark.offline
@pytest.mark.parametrize("role", sorted(ALLOWED))
def test_no_managed_policies_and_only_lambda_can_assume(template, role):
    props = template["Resources"][role]["Properties"]
    assert not props.get("ManagedPolicyArns"), "managed policies hide what is allowed"
    principals = [s["Principal"] for s in props["AssumeRolePolicyDocument"]["Statement"]]
    assert principals == [{"Service": "lambda.amazonaws.com"}]


@pytest.mark.offline
def test_no_notaction_or_notresource(template):
    for role in ALLOWED:
        for s in _statements(template["Resources"][role]["Properties"]):
            assert "NotAction" not in s and "NotResource" not in s, (role, s.get("Sid"))


@pytest.mark.offline
def test_intake_queue_accepts_messages_only_from_the_inbound_bucket(template):
    s = template["Resources"]["IntakeQueuePolicy"]["Properties"]["PolicyDocument"]["Statement"][0]
    assert s["Principal"] == {"Service": "s3.amazonaws.com"}
    assert "aws:SourceArn" in s["Condition"]["ArnLike"]


@pytest.mark.offline
def test_buckets_block_public_access_and_encrypt(template):
    for name in ("InboundBucket", "ReportsBucket"):
        p = template["Resources"][name]["Properties"]
        assert all(p["PublicAccessBlockConfiguration"].values()), name
        assert p["BucketEncryption"]["ServerSideEncryptionConfiguration"], name


@pytest.mark.parametrize("role", sorted(ALLOWED))
def test_deployed_policy_has_no_wildcards_either(lab, role):
    """Same check on what IAM actually stored for the deployed role (catches drift from the template)."""
    iam = lab.session.client("iam")
    name = ROLE_NAMES[role]
    docs = []
    for pname in iam.list_role_policies(RoleName=name)["PolicyNames"]:
        doc = iam.get_role_policy(RoleName=name, PolicyName=pname)["PolicyDocument"]
        docs.append(json.loads(urllib.parse.unquote(doc)) if isinstance(doc, str) else doc)
    assert docs, "no inline policy on %s" % name
    statements = [s for d in docs for s in _listify(d["Statement"])]
    assert not [a for s in statements for a in _listify(s["Action"]) if "*" in a]
    assert not [s.get("Sid") for s in statements if "*" in _listify(s.get("Resource"))]
    assert iam.list_attached_role_policies(RoleName=name)["AttachedPolicies"] == []
