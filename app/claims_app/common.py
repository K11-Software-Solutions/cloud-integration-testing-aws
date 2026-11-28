"""Shared helpers for the three Lambda functions: defect switches, AWS clients, structured logs.

Everything here runs the same on LocalStack and on real AWS. On LocalStack, the Lambda runtime sets
AWS_ENDPOINT_URL, and boto3 sends every call to LocalStack instead of AWS.
"""
import datetime as dt
import json
import os
import sys

import boto3
from botocore.config import Config


def active_defects():
    """Planted defects switched on for this deployment (lab only). Empty in clean mode."""
    return {d.strip().upper() for d in os.environ.get("DEFECTS", "").split(",") if d.strip()}


def defect(defect_id):
    return defect_id in active_defects()


def boto_config():
    """Retry settings for every client. Standard mode retries throttling and 5xx errors with backoff.

    total_max_attempts counts the first call too: 5 = first call + up to 4 retries.
    """
    if defect("D07"):
        # D07: retries switched off, so one throttled call fails the whole file.
        return Config(retries={"total_max_attempts": 1, "mode": "standard"}, connect_timeout=2, read_timeout=5)
    return Config(retries={"total_max_attempts": 5, "mode": "standard"}, connect_timeout=2, read_timeout=5)


_clients = {}


def client(name):
    """One client per service per container (created at cold start, reused by warm invocations)."""
    if name not in _clients:
        _clients[name] = boto3.client(name, config=boto_config())
    return _clients[name]


def utc_now():
    return dt.datetime.now(dt.timezone.utc)


class Log:
    """JSON log lines on stdout. CloudWatch Logs stores each line as one event.

    Every line carries the correlation id, so one search finds a file's whole journey.
    Never pass member names, dates of birth or whole claim rows to a log call (see tutorial 09).
    """

    def __init__(self, function, correlation_id=None, **context):
        self.function = function
        self.correlation_id = correlation_id
        self.context = context

    def bind(self, correlation_id=None, **context):
        return Log(self.function, correlation_id or self.correlation_id, **{**self.context, **context})

    def _emit(self, level, message, fields):
        line = {"ts": utc_now().isoformat(timespec="milliseconds"), "level": level, "function": self.function,
                "message": message}
        if self.correlation_id and not defect("D10"):  # D10: correlation id dropped from every log line
            line["correlation_id"] = self.correlation_id
        line.update(self.context)
        line.update(fields)
        sys.stdout.write(json.dumps(line, default=str) + "\n")
        sys.stdout.flush()

    def info(self, message, **fields):
        self._emit("INFO", message, fields)

    def warning(self, message, **fields):
        self._emit("WARNING", message, fields)

    def error(self, message, **fields):
        self._emit("ERROR", message, fields)
