from unittest.mock import Mock
import pytest
from postprocess import Cleanup, Runner, postprocess


def active():
    cleanup = Cleanup()
    r = cleanup.runner = Runner()
    r.messages = []
    r.ready.set()
    r.request = Mock()
    return cleanup


@pytest.mark.parametrize("reply,reason", [("", "stop"), ("partial", "length"),
                                          ("x" * 500, "stop"), (None, "stop")])
def test_invalid_response(reply, reason):
    c = active()
    c.runner.request.return_value = dict(choices=[dict(finish_reason=reason, message=dict(content=reply))])
    assert postprocess(" hello ", c) == " hello "


def test_unavailable_and_error():
    c = active()
    c.runner.request.side_effect = TimeoutError
    assert postprocess("hello", c) == "hello"
    c.runner.ready.clear()
    assert postprocess("hello", c) == "hello"
    c.runner.ready.set()
    raw = "a" * 6001
    assert postprocess(raw, c) == raw
    assert c.runner.request.call_count == 1


def test_long_and_disabled_during_request():
    c = active()
    raw = "hello there " * 70
    reply = dict(choices=[dict(finish_reason="stop", message=dict(content=raw.upper()))])
    c.runner.request.return_value = reply
    assert postprocess(raw, c) == raw.upper().strip()
    body = c.runner.request.call_args.args[1]
    assert body["max_tokens"] > 110
    assert body["messages"][-1]["content"] == f"<transcript>\n{raw}\n</transcript>"
    def disable(*args, **kwargs):
        c.runner.stopped.set()
        return reply
    c.runner.request.side_effect = disable
    assert postprocess(raw, c) == raw
