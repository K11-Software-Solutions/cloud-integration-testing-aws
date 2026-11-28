"""Google Cloud adapters: NOT IMPLEMENTED and NOT RUN. A sketch of how the same ports map to GCP client libraries.

Local emulators: Pub/Sub emulator and Firestore emulator (gcloud beta emulators ...); for Cloud Storage
there is no official emulator (fake-gcs-server is a community option). See tutorial 13.
"""


class GcsStore:  # ObjectStore -> google-cloud-storage: Bucket.blob(key).upload_from_string / download_as_bytes
    def __init__(self, *a, **kw):
        raise NotImplementedError("GCP adapter not implemented in this lab")


class PubSubSubscription:  # MessageQueue -> google-cloud-pubsub: PublisherClient.publish,
    # SubscriberClient.pull / acknowledge; dead-letter topic + max_delivery_attempts on the subscription
    def __init__(self, *a, **kw):
        raise NotImplementedError("GCP adapter not implemented in this lab")


class FirestoreTable:  # KeyValueTable -> google-cloud-firestore: collection.document(id).get(), where(...).stream()
    def __init__(self, *a, **kw):
        raise NotImplementedError("GCP adapter not implemented in this lab")


class CloudLoggingSearch:  # LogSearch -> google-cloud-logging: Client.list_entries(filter_='jsonPayload.correlation_id="..."')
    def __init__(self, *a, **kw):
        raise NotImplementedError("GCP adapter not implemented in this lab")
