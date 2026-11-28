"""Secrets: the API key lives in Secrets Manager only. Not in code, not in the template, not in a function's
environment variables (anyone with lambda:GetFunctionConfiguration can read those), not in logs."""
import os
import re

from conftest import FUNCTIONS, LOG_GROUPS, ROOT

SECRET_NAME_HINTS = re.compile(r"(PASSWORD|SECRET|TOKEN|API_KEY|PRIVATE_KEY)", re.I)
SAFE_SUFFIXES = ("_ID", "_ARN", "_NAME")
LITERAL_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),                                                   # AWS access key id
    re.compile(r"""(api[_-]?key|secret|password|token)\s*[:=]\s*["'][A-Za-z0-9_\-]{12,}["']""", re.I),
    re.compile(r"-----BEGIN (RSA |EC )?PRIVATE KEY-----"),
]


def _env(lab, name):
    cfg = lab.session.client("lambda").get_function_configuration(FunctionName=name)
    return cfg.get("Environment", {}).get("Variables", {})


def test_secret_value_is_generated_not_written_in_the_template(template):
    props = template["Resources"]["ApiKeySecret"]["Properties"]
    assert "SecretString" not in props, "the template contains a literal secret value"
    assert "GenerateSecretString" in props


def test_no_function_environment_contains_the_secret_value(lab):
    for name in FUNCTIONS:
        leaked = [k for k, v in _env(lab, name).items() if lab.api_key in v]
        assert not leaked, "%s has the API key in env var(s) %s" % (name, leaked)


def test_no_environment_variable_looks_like_a_secret(lab):
    for name in FUNCTIONS:
        suspicious = [k for k in _env(lab, name) if SECRET_NAME_HINTS.search(k) and not k.endswith(SAFE_SUFFIXES)]
        assert not suspicious, "%s: env vars that look like secrets: %s (store an id/ARN, not the value)" % (name, suspicious)


def test_source_code_and_template_have_no_secret_literals():
    """A tiny secret scanner. In a real pipeline use gitleaks, trufflehog or detect-secrets as well."""
    hits = []
    paths = [os.path.join(ROOT, "infra", "template.yaml")]
    for folder, _, files in os.walk(os.path.join(ROOT, "app")):
        paths += [os.path.join(folder, f) for f in files if f.endswith(".py")]
    for p in paths:
        text = open(p, encoding="utf-8").read()
        hits += ["%s: %s" % (os.path.relpath(p, ROOT), m.group(0)[:40]) for pat in LITERAL_PATTERNS for m in pat.finditer(text)]
    assert not hits, hits


def test_the_secret_value_never_appears_in_logs(lab, loaded):
    lab.api_get("/claims/" + loaded.expected["valid"][0]["claim_id"])
    lab.api_get("/claims/" + loaded.expected["valid"][0]["claim_id"], api_key="a-wrong-key-to-trigger-a-warning")
    events = lab.logs.all_events(LOG_GROUPS, since_ms=lab.started_ms)
    assert events
    assert not [e for e in events if lab.api_key in e.message]


def test_api_function_reads_the_secret_by_id(lab):
    env = _env(lab, "claims-lab-api")
    assert env.get("API_KEY_SECRET_ID", "").startswith("arn:aws:secretsmanager:")
