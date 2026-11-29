# 04 · Data checks in Cosmos DB and the API

> **Goal:** check the data where it ends up, field by field, against an independent expected result, and know the Cosmos DB details that decide how you test.

## Compare with the generator, not with the code

`make_batch(20, 6, seed)` returns the rows **and** the expected outcome: which claims are valid, which are invalid and why. The tests compare Cosmos DB with that, field by field (`azure_tests/test_02_e2e_load.py`). If the validator had a bug in a rule, comparing Cosmos DB with "what the validator decided" would agree with the bug; comparing with the generator catches it.

## Cosmos DB facts that shape the tests

**Items are read by id and partition key.** The `claims` container is partitioned by `/claim_id` and each item's `id` is the claim id, so `read_item(claim_id, partition_key=claim_id)` is a cheap point read. `batches` is partitioned by `/batch_id`. `test_01_deployment.py` checks the partition keys on the deployed containers, because a wrong partition key is not something you can change later without moving all the data.

**Queries across partitions.** "All claims of batch X" is a query over every partition (`enable_cross_partition_query=True`). Fine for tests and for small volumes; on a large account it costs request units (RU) on every partition, which is a performance question for a real subscription (chapter 10).

**Every property is indexed by default.** There is no equivalent of a DynamoDB global secondary index to create; `query_index` in the adapter ignores the index name. The flip side: on a real account you would tune the indexing policy, and test that queries still work afterwards.

**No cross-partition batch write.** A transactional batch must share one partition key, and claims are partitioned by claim id, so the writer upserts claims one by one (`claims_azure/writer.py`). Upsert keyed by id means a retry replaces, never duplicates.

**JSON numbers are doubles.** Cosmos DB stores JSON. `0.1 + 0.2` is not `0.3` in a double, and money must not be rounded. The lab stores `paid_amount` as a decimal **string** and sums with Python's `Decimal`. `test_money_is_stored_as_an_exact_string_not_a_float` checks it.

**System properties.** Every item comes back with `_rid`, `_etag`, `_ts` and friends. The API must not pass them through; it returns an allow list of fields.

## The API

`claims_api` is an HTTP-triggered function with `auth_level=ANONYMOUS`; it checks the `x-api-key` header itself with a constant-time compare (`hmac.compare_digest`). The Functions host serves it under `/api`. The tests in `test_03_api.py` check:

- a claim comes back with the values the generator expected, as JSON;
- only public fields come back (no member name, no date of birth: data minimisation);
- no key or a wrong key is 401; an unknown claim and a rejected claim are 404;
- `GET /api/batches/{id}` agrees with a count of the claims container.

On Azure you might put API Management in front of the function for keys, quotas and throttling. That is a separate product and was left out to keep the lab small; the tests would then call the APIM URL with an APIM subscription key.

## Exercise

`test_claims_for_the_batch_equal_loaded_count` compares three numbers: the batch record's `loaded`, the number of items in Cosmos DB for the batch, and the generator's count of valid rows. Which planted defect makes the first one disagree with the other two?

<details><summary>Answer</summary>

D08 (wrong load-complete counts): the batch record and the topic message count rejected rows as loaded, while the claims container still holds only the valid ones. Reconciling across sources is what exposes it.

</details>

**Next:** [05 · Logs and tracing](05-logs-and-tracing.md)
