"""The small interfaces ("ports") the tests are written against.

Tests never call boto3 directly for the things they check. They talk to an ObjectStore, a MessageQueue, a
KeyValueTable, a LogSearch and a NotificationSink. cloudtest/aws/ implements these with boto3 and
cloudtest/azure/ with the Azure SDK (azure_tests/ uses them). cloudtest/gcp is still a sketch.

What carried over to Azure: the waits, the oracle and most assertions. What did not: event and message shapes,
settings checks, and IAM (RBAC on Azure), so azure_tests/ mirrors tests/ file by file instead of reusing it.
See docs/azure/00-what-changes-on-azure.md.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Protocol


@dataclass
class Message:
    id: str
    body: str
    attributes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LogEvent:
    timestamp_ms: int
    message: str
    source: str  # log group / log name


class ObjectStore(Protocol):
    def put(self, key: str, body: bytes, metadata: Optional[Dict[str, str]] = None) -> str: ...
    def get(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...


class MessageQueue(Protocol):
    def send(self, body: str) -> str: ...
    def receive(self, max_messages: int = 10, wait_seconds: int = 1) -> List[Message]: ...
    def delete(self, message: Message) -> None: ...
    def approximate_depth(self) -> Dict[str, int]: ...  # {"visible": n, "in_flight": n}


class KeyValueTable(Protocol):
    def get(self, key: Dict[str, str]) -> Optional[Dict[str, Any]]: ...
    def query_index(self, index: str, attribute: str, value: str) -> List[Dict[str, Any]]: ...


class LogSearch(Protocol):
    def search(self, text: str, sources: Iterable[str], since_ms: int = 0) -> List[LogEvent]: ...
    def all_events(self, sources: Iterable[str], since_ms: int = 0) -> List[LogEvent]: ...


class NotificationSink(Protocol):
    """A test-owned subscriber to a topic (on AWS: an SQS queue subscribed to the SNS topic)."""
    def messages(self) -> List[Dict[str, Any]]: ...
