"""Secrets: the API key lives in Key Vault only. Not in code, not as a literal app setting, not in logs; and the app
has no keys or connection strings for the other services at all (it uses its managed identity).

What the emulators can and cannot show: there is no Key Vault emulator, so the reference is checked in the
compiled template, and locally the key is passed straight to the app (the stand-in for the resolved reference)."""
import os
import re

from conftest import LOG_SOURCES, ROOT, app_settings_in_template, arm_resources

LITERAL_PATTERNS = [
    re.compile(r"""(api[_-]?key|secret|password|token)\s*[:=]\s*["'][A-Za-z0-9_\-]{12,}["']""", re.I),
    re.compile(r"AccountKey=[A-Za-z0-9+/=]{20,}"),
    re.compile(r"SharedAccessKey=[A-Za-z0-9+/=]{20,}"),
    re.compile(r"-----BEGIN (RSA |EC )?PRIVATE KEY-----"),
]
SECRET_SETTING_HINTS = re.compile(r"(KEY|SECRET|PASSWORD|TOKEN|CONNECTION)", re.I)
ALLOWED_SETTINGS = {"API_KEY", "ServiceBusConnection__fullyQualifiedNamespace", "APPLICATIONINSIGHTS_CONNECTION_STRING"}


def test_api_key_app_setting_is_a_key_vault_reference(arm, parameters):
    value = app_settings_in_template(arm)["API_KEY"]
    assert "@Microsoft.KeyVault(SecretUri=" in value, value
    assert parameters["apiKeyLiteral"] == "", "the deployment passes a literal API key instead of the reference"


def test_no_other_app_setting_holds_a_key_or_connection_string(arm):
    """APPLICATIONINSIGHTS_CONNECTION_STRING is an ingestion endpoint, not a credential, and local auth is off."""
    suspicious = [k for k in app_settings_in_template(arm) if SECRET_SETTING_HINTS.search(k) and k not in ALLOWED_SETTINGS]
    assert not suspicious, "app settings that look like credentials: %s (use the managed identity)" % suspicious


def test_key_vault_uses_rbac_and_soft_delete(arm):
    vault, = arm_resources(arm, "Microsoft.KeyVault/vaults")
    assert vault["properties"]["enableRbacAuthorization"] is True
    assert vault["properties"]["enableSoftDelete"] is True


def test_source_code_and_template_have_no_secret_literals():
    """A tiny secret scanner. In a real pipeline use gitleaks, trufflehog or detect-secrets as well."""
    paths = [os.path.join(ROOT, "infra", "azure", "main.bicep")]
    for folder, _, files in os.walk(os.path.join(ROOT, "app", "azure_functions")):
        paths += [os.path.join(folder, f) for f in files if f.endswith((".py", ".json"))]
    hits = []
    for p in paths:
        text = open(p, encoding="utf-8").read()
        hits += ["%s: %s" % (os.path.relpath(p, ROOT), m.group(0)[:40]) for pat in LITERAL_PATTERNS for m in pat.finditer(text)]
    assert not hits, hits


def test_the_deployed_api_key_is_not_written_anywhere_in_the_repository(lab):
    found = []
    for top in ("app", "infra", "cloudtest", "azure_tests"):
        for folder, _, files in os.walk(os.path.join(ROOT, top)):
            for f in files:
                if f.endswith((".py", ".bicep", ".json", ".yml", ".yaml")):
                    p = os.path.join(folder, f)
                    if lab.api_key in open(p, encoding="utf-8", errors="replace").read():
                        found.append(os.path.relpath(p, ROOT))
    assert not found, "the API key in use is a literal in %s" % found


def test_the_secret_value_never_appears_in_logs(lab, loaded):
    lab.api_get("/claims/" + loaded.expected["valid"][0]["claim_id"])
    lab.api_get("/claims/" + loaded.expected["valid"][0]["claim_id"], api_key="a-wrong-key-to-trigger-a-warning")
    events = lab.logs.all_events(LOG_SOURCES, since_ms=lab.started_ms)
    assert events
    assert not [e for e in events if lab.api_key in e.message]
