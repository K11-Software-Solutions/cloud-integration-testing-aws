"""RBAC least privilege as STATIC CHECKS on the compiled template (infra/azure/main.json) and its parameters.

Read this label carefully: these tests check what the template GRANTS. They do not prove that Azure DENIES anything.
None of the emulators enforce Azure RBAC (they accept their development keys), so enforcement can only be tested in a
real subscription; see tutorial azure/08 and the NOT RUN outline in azure/10.
"""
import pytest

from conftest import arm_resources

pytestmark = pytest.mark.offline

ROLE_NAMES = {
    "2a2b9908-6ea1-4ae2-8e65-a410df84e7d1": "Storage Blob Data Reader",
    "ba92f5b4-2d11-453d-a403-e96b0029c9fe": "Storage Blob Data Contributor",
    "4f6d3b9b-027b-4f4c-9142-0e5a2a2247e0": "Azure Service Bus Data Receiver",
    "69a216fc-b8fb-44d8-bc22-1f3c2cd27a39": "Azure Service Bus Data Sender",
    "4633458b-17de-408a-b874-0445c86b69e6": "Key Vault Secrets User",
}
BROAD_ROLES = {
    "8e3af657-a8ff-443c-a75c-2fe8c4bcb635": "Owner",
    "b24988ac-6180-42a0-ab88-20f7382dd24c": "Contributor",
    "18d7d88d-d35e-4fb5-a5c3-7773c20a72d9": "User Access Administrator",
}


def _role_id(assignment, arm):
    """The role definition GUID. In the compiled template it sits in variables('roles') and is looked up by name."""
    expr = assignment["properties"]["roleDefinitionId"]
    roles = arm["variables"]["roles"]
    for name, guid in roles.items():
        if "roles').%s)" % name in expr.replace("variables('roles')", "roles')"):
            return guid
    return expr


def _deployed(resource, parameters):
    cond = resource.get("condition")
    if cond is None:
        return True
    name = cond.strip("[]").replace("parameters('", "").replace("')", "")
    return bool(parameters[name])


def _assignments(arm, parameters):
    return [r for r in arm_resources(arm, "Microsoft.Authorization/roleAssignments") if _deployed(r, parameters)]


def test_no_owner_contributor_or_user_access_admin(arm, parameters):
    broad = [BROAD_ROLES[_role_id(a, arm)] for a in _assignments(arm, parameters) if _role_id(a, arm) in BROAD_ROLES]
    assert not broad, "broad management-plane role(s) granted: %s" % broad


def test_only_data_plane_roles_from_the_allow_list(arm, parameters):
    unknown = [_role_id(a, arm) for a in _assignments(arm, parameters) if _role_id(a, arm) not in ROLE_NAMES]
    assert not unknown, "roles outside the allow list: %s" % unknown


def test_every_role_assignment_is_scoped_to_one_resource(arm, parameters):
    """No `scope` in a role assignment means the whole resource group."""
    unscoped = [a["name"] for a in _assignments(arm, parameters) if not a.get("scope")]
    assert not unscoped, "role assignment(s) at resource-group scope: %s" % unscoped


def test_cosmos_data_access_is_scoped_to_the_one_database(arm):
    ra, = arm_resources(arm, "Microsoft.DocumentDB/databaseAccounts/sqlRoleAssignments")
    assert "/dbs/" in ra["properties"]["scope"]
    assert "variables('cosmosDataContributor')" in ra["properties"]["roleDefinitionId"]
    assert arm["variables"]["cosmosDataContributor"] == "00000000-0000-0000-0000-000000000002"  # built-in Data Contributor


def test_local_keys_are_switched_off_everywhere(arm):
    storage, = arm_resources(arm, "Microsoft.Storage/storageAccounts")
    bus, = arm_resources(arm, "Microsoft.ServiceBus/namespaces")
    cosmos, = arm_resources(arm, "Microsoft.DocumentDB/databaseAccounts")
    assert storage["properties"]["allowSharedKeyAccess"] is False
    assert storage["properties"]["allowBlobPublicAccess"] is False
    assert bus["properties"]["disableLocalAuth"] is True
    assert cosmos["properties"]["disableLocalAuth"] is True


def test_function_app_uses_a_managed_identity_and_https_only(arm):
    site, = arm_resources(arm, "Microsoft.Web/sites")
    assert site["identity"]["type"] == "SystemAssigned"
    assert site["properties"]["httpsOnly"] is True
