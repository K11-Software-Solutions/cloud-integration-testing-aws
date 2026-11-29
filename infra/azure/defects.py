"""The planted defects for the Azure version of the lab, and the deployment parameters they change.

Same ids and the same ideas as the AWS catalogue (infra/defects.py), but each one is written the way the bug
would really look on Azure. Code defects are read by the functions from the DEFECTS app setting. Infrastructure
defects change the parameters that go to infra/azure/main.bicep and, locally, to the emulators' configuration.
"""
DEFECTS = {
    "D01": ("Non-idempotent handler",
            "The batch idempotency guard is skipped and batch counters are added to, so a duplicate BlobCreated "
            "event reloads the file: the load-complete message is sent twice, rejects are queued twice and the batch "
            "counts double. (The claims container looks fine, because items are keyed by claim id.)"),
    "D02": ("Errors swallowed, nothing dead-lettered",
            "The validator catches every exception and returns normally, so the Functions host completes the "
            "message. A poison file is dropped silently instead of reaching the dead-letter queue, and a file whose "
            "first attempt fails is never retried."),
    "D03": ("PHI written to logs",
            "When a row is rejected the whole CSV row is logged, including member name and date of birth."),
    "D04": ("Over-broad RBAC role",
            "The function app's managed identity is given the Contributor role on the whole resource group "
            "instead of only the data-plane roles it needs."),
    "D05": ("Wrong retry and lock settings",
            "MaxDeliveryCount is 1, so one transient failure sends a good file to the dead-letter queue; and the "
            "function timeout is raised to 60 s with automatic lock renewal switched off while the queue lock is "
            "30 s, so a slow attempt loses its lock and the message is delivered again while still running."),
    "D06": ("Hard-coded secret",
            "The API key is written into the deployment as a literal app setting instead of a Key Vault reference."),
    "D07": ("Unhandled throttling",
            "The Cosmos DB client gives up on HTTP 429 almost at once and the writer skips claims that are still "
            "throttled, so claims are silently lost under load."),
    "D08": ("Wrong load-complete counts",
            "The load-complete message and batch record count rejected rows as loaded."),
    "D09": ("API returns PHI",
            "GET /api/claims/{id} returns every stored field, including member name and date of birth."),
    "D10": ("Correlation id missing from logs",
            "Log lines no longer carry the correlation id, so one file's journey cannot be found in the logs."),
}
CODE_DEFECTS = {"D01", "D02", "D03", "D07", "D08", "D09", "D10"}

# Planted literal for D06. It only exists when D06 is on; clean mode generates a random key at deploy time.
HARDCODED_API_KEY = "k11-lab-hardcoded-api-key-azure-000001"

CLEAN_PARAMETERS = {
    "maxDeliveryCount": 3,                    # the agreed retry policy: 3 deliveries, then the dead-letter queue
    "lockDuration": "PT30S",                  # Service Bus peek-lock duration on the intake queue
    "functionTimeout": "00:00:10",            # host.json functionTimeout for the function app
    "maxAutoLockRenewalDuration": "00:05:00",  # the Functions host renews the message lock for up to this long
    "grantBroadAccess": False,                # D04 switch
    "apiKeyLiteral": "",                      # D06 switch: empty = API_KEY is a Key Vault reference
}


def parse(mode="clean", defects=None):
    from infra.defects import parse as aws_parse  # same rules: --mode clean|defects, --defects D01,D03
    return aws_parse(mode, defects)


def parameters(active):
    """Deployment parameters for main.bicep (and the local emulators) with the infrastructure defects applied."""
    p = dict(CLEAN_PARAMETERS)
    if "D04" in active:
        p["grantBroadAccess"] = True
    if "D05" in active:
        p.update(maxDeliveryCount=1, functionTimeout="00:01:00", maxAutoLockRenewalDuration="00:00:00")
    if "D06" in active:
        p["apiKeyLiteral"] = HARDCODED_API_KEY
    return p


def code_defects(active):
    return sorted(set(active) & CODE_DEFECTS)
