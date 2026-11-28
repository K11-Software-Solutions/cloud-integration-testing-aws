"""Smoke tests on the deployed stack: is everything wired the way the design says, before we push data
through it? Cheap, fast, and they turn "nothing happened" into a precise message."""
import json

from conftest import FUNCTIONS


def test_stack_has_every_output(stack):
    expected = {"InboundBucketName", "ReportsBucketName", "ClaimsTableName", "BatchesTableName", "IntakeQueueUrl",
                "IntakeDLQUrl", "RejectsQueueUrl", "LoadCompleteTopicArn", "ApiKeySecretArn", "ApiId", "ApiStage",
                "NightlySummaryRuleName"}
    assert expected <= set(stack["outputs"])


def test_functions_are_active_on_python_312(lab):
    lam = lab.session.client("lambda")
    for name in FUNCTIONS:
        cfg = lam.get_function_configuration(FunctionName=name)
        assert cfg["Runtime"] == "python3.12", name
        assert cfg.get("State", "Active") == "Active", name


def test_inbound_bucket_sends_csv_events_to_intake_queue(lab):
    cfg = lab.session.client("s3").get_bucket_notification_configuration(Bucket=lab.out["InboundBucketName"])
    queues = cfg.get("QueueConfigurations", [])
    assert len(queues) == 1
    q = queues[0]
    assert q["QueueArn"].endswith(":claims-lab-intake")
    rules = {r["Name"].lower(): r["Value"] for r in q["Filter"]["Key"]["FilterRules"]}
    assert rules == {"prefix": "inbound/", "suffix": ".csv"}


def test_validator_reads_the_intake_queue_one_message_at_a_time(lab):
    mappings = lab.session.client("lambda").list_event_source_mappings(FunctionName="claims-lab-validator")["EventSourceMappings"]
    assert len(mappings) == 1
    m = mappings[0]
    assert m["EventSourceArn"].endswith(":claims-lab-intake")
    assert m["BatchSize"] == 1
    assert m["State"] in ("Enabled", "Enabling")
    assert "ReportBatchItemFailures" in m.get("FunctionResponseTypes", [])


def test_tables_have_the_indexes_the_code_queries(lab):
    t = lab.session.client("dynamodb").describe_table(TableName=lab.out["ClaimsTableName"])["Table"]
    assert [k["AttributeName"] for k in t["KeySchema"]] == ["claim_id"]
    assert {i["IndexName"] for i in t.get("GlobalSecondaryIndexes", [])} == {"batch_id-index", "load_date-index"}


def test_api_key_secret_exists_and_is_json_with_api_key(lab):
    s = lab.session.client("secretsmanager").get_secret_value(SecretId=lab.out["ApiKeySecretArn"])
    assert len(json.loads(s["SecretString"])["api_key"]) >= 32
