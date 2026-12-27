import json
from io import BytesIO
from types import SimpleNamespace
from unittest import TestCase

from tutor.protocol import Failure, encode, parse


def model(**kwargs):
    defaults = dict(
        name="tea-1",
        protocol="chat",
        stream=True,
        stream_usage=True,
        modern_limit=False,
        no_store=True,
        output=512,
    )
    return SimpleNamespace(**(defaults | kwargs))


MESSAGES = [{"role": "system", "content": "老师"}, {"role": "user", "content": "学生"}]


def sse(*events):
    data = b": heartbeat\r\n\r\n"
    for event in events:
        line = event if isinstance(event, str) else json.dumps(event, ensure_ascii=False)
        data += b"data: " + line.encode() + b"\r\n\r\n"
    return BytesIO(data)


def choice(text):
    return {"choices": [{"delta": {"content": text}}]}


class ProtocolTests(TestCase):
    def test_chat_payload(self):
        body = json.loads(encode(model(), MESSAGES))
        self.assertEqual(
            body,
            {
                "model": "tea-1",
                "messages": MESSAGES,
                "max_tokens": 512,
                "store": False,
                "stream": True,
                "stream_options": {"include_usage": True},
            },
        )
        body = json.loads(encode(model(modern_limit=True, no_store=False, stream=False), MESSAGES))
        self.assertEqual(body["max_completion_tokens"], 512)
        self.assertTrue({"store", "stream_options", "tools", "max_tokens"}.isdisjoint(body))

    def test_responses_payload(self):
        body = json.loads(encode(model(protocol="responses"), MESSAGES, limit=64))
        self.assertEqual(
            body,
            {
                "model": "tea-1",
                "instructions": "老师",
                "input": MESSAGES[1:],
                "max_output_tokens": 64,
                "stream": True,
                "store": False,
            },
        )

    def test_chat_stream_end_and_usage(self):
        events = sse(
            {"choices": [{"delta": {"reasoning_content": "secret"}}]},
            choice("先"),
            choice("算"),
            {"usage": {"total_tokens": 123}, "choices": []},
            "[DONE]",
        )
        self.assertEqual(list(parse(model(), events)), ["先", "算", 123])

    def test_chat_nonstream(self):
        data = {"choices": [{"message": {"content": "good"}}]}
        self.assertEqual(list(parse(model(stream=False), BytesIO(json.dumps(data).encode()))), ["good"])

    def test_responses_text_only(self):
        payload = {
            "output": [
                {"type": "reasoning", "content": [{"text": "internal"}]},
                {"type": "message", "content": [{"type": "output_text", "text": "想一想"}]},
            ],
            "usage": {"input_tokens": 3, "output_tokens": 7},
        }
        m = model(protocol="responses", stream=False)
        self.assertEqual(list(parse(m, BytesIO(json.dumps(payload).encode()))), ["想一想", 10])
        m.stream = True
        events = sse(
            {"type": "response.output_text.delta", "delta": "想一想"},
            {"type": "response.completed", "response": payload},
        )
        self.assertEqual(list(parse(m, events)), ["想一想", 10])

    def test_partial_stream_then_failure(self):
        iterator = parse(model(), sse(choice("中")))
        self.assertEqual(next(iterator), "中")
        with self.assertRaisesRegex(Failure, "中断"):
            next(iterator)
        with self.assertRaisesRegex(Failure, "额度"):
            list(
                parse(
                    model(protocol="responses"),
                    sse(
                        {
                            "type": "response.failed",
                            "response": {"error": {"code": "insufficient_quota"}},
                        }
                    ),
                )
            )

    def test_no_malformed_response_propagation(self):
        for bad in (b'{"error":{"message":"hidden"}}', b"[]", b"\xff", b"{}", b"["):
            with self.subTest(data=bad), self.assertRaises(Failure) as raised:
                list(parse(model(stream=False), BytesIO(bad)))
            self.assertNotIn("hidden", str(raised.exception))
        with self.assertRaises(Failure):
            list(parse(model(), sse("x" * 300_000)))
        self.assertEqual(
            list(
                parse(
                    model(),
                    sse(
                        choice("1"),
                        {"usage": {"total_tokens": -1}},
                        "[DONE]",
                    ),
                )
            ),
            ["1"],
        )
