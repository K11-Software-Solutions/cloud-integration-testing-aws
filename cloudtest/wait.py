"""Waiting for an eventually consistent system, without fixed sleeps.

    item = wait_until(lambda: table.get({"batch_id": b}) , timeout=90, what="batch record")

Polls the probe until it returns something truthy, backing off from `interval` up to `max_interval`.
On timeout it raises WaitTimeout with what it was waiting for and the last value it saw, which is far more
useful in a failed CI run than "assert False" after time.sleep(30).
"""
import time


class WaitTimeout(AssertionError):
    pass


def wait_until(probe, timeout=60.0, interval=0.5, max_interval=5.0, what="condition"):
    deadline = time.monotonic() + timeout
    last, error = None, None
    while True:
        try:
            last = probe()
            error = None
            if last:
                return last
        except Exception as e:  # e.g. a resource that does not exist yet
            error = e
        if time.monotonic() >= deadline:
            detail = "last error: %r" % error if error else "last value: %r" % (last,)
            raise WaitTimeout("Timed out after %.0f s waiting for %s (%s)" % (timeout, what, detail))
        time.sleep(min(interval, max(0.0, deadline - time.monotonic())))
        interval = min(interval * 1.5, max_interval)


def eventually(assertion, timeout=30.0, interval=0.5, what="assertion"):
    """Retry a block of asserts until it passes (for checks that settle a little after an event)."""
    def probe():
        assertion()
        return True
    try:
        return wait_until(probe, timeout, interval, what=what)
    except WaitTimeout:
        assertion()  # run once more so pytest shows the real assertion error
        raise
