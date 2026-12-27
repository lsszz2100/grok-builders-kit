"""Client behaviour: request shape, retries, error mapping, structured output."""

from __future__ import annotations

import json
import pathlib
import sys
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent
for _path in (str(_ROOT.parent / "src"), str(_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from fakes import FakeResponse, FakeTransport, responses_payload  # noqa: E402

from grok_builders_kit import Grok
from grok_builders_kit.errors import (
    GrokAuthError,
    GrokBadRequest,
    GrokConfigError,
    GrokNetworkError,
    GrokParseError,
    GrokServerError,
    GrokTimeout,
)
from grok_builders_kit.schemas import CODE_REVIEW_SCHEMA


def make_client(outcomes=(), **kwargs):
    slept = []

    class RecordingTransport(FakeTransport):
        pass

    transport = RecordingTransport(outcomes)
    client = Grok(
        api_key="test-key",
        transport=transport,
        sleep=slept.append,
        base_backoff=0.01,
        **kwargs,
    )
    return client, transport, slept


class RequestShapeTests(unittest.TestCase):
    def setUp(self):
        self.client, self.transport, self.slept = make_client(
            [FakeResponse(200, responses_payload("ok"))]
        )

    def test_ask_posts_to_responses_with_system_and_user_input(self):
        self.client.ask("hi", system="be terse")
        call = self.transport.calls[0]
        self.assertEqual(call["url"], "https://api.grok.com/v1/responses")
        payload = call["payload"]
        self.assertEqual(payload["model"], "grok-4.7")
        self.assertEqual(
            payload["input"],
            [
                {"role": "system", "content": "be terse"},
                {"role": "user", "content": "hi"},
            ],
        )
        self.assertEqual(call["headers"]["Authorization"], "Bearer test-key")

    def test_store_defaults_to_false_and_can_be_enabled(self):
        self.transport.outcomes.append(FakeResponse(200, responses_payload("second")))
        self.client.ask("hi")
        self.assertIs(self.transport.calls[0]["payload"]["store"], False)
        self.client.ask("hi", store=True)
        self.assertIs(self.transport.calls[1]["payload"]["store"], True)

    def test_client_level_store_flag_is_used_as_default(self):
        client, transport, _ = make_client(
            [FakeResponse(200, responses_payload())], store=True
        )
        client.ask("hi")
        self.assertIs(transport.calls[0]["payload"]["store"], True)

    def test_history_is_replayed_in_order(self):
        self.client.ask(
            "and now?",
            history=[
                {"role": "user", "content": "first"},
                {"role": "assistant", "content": "answer"},
            ],
        )
        roles = [item["role"] for item in self.transport.calls[0]["payload"]["input"]]
        self.assertEqual(roles, ["user", "assistant", "user"])

    def test_decoding_options_are_passed_through(self):
        self.client.ask("hi", temperature=0.1, max_output_tokens=64)
        payload = self.transport.calls[0]["payload"]
        self.assertEqual(payload["temperature"], 0.1)
        self.assertEqual(payload["max_output_tokens"], 64)

    def test_web_and_x_search_become_server_side_tools(self):
        self.client.ask("news?", web_search={"allowed_domains": ["x.ai"]}, x_search=True)
        tools = self.transport.calls[0]["payload"]["tools"]
        self.assertEqual(
            tools,
            [{"type": "web_search", "allowed_domains": ["x.ai"]}, {"type": "x_search"}],
        )

    def test_preset_supplies_system_prompt_and_temperature(self):
        self.client.ask("review this", preset="code-review")
        payload = self.transport.calls[0]["payload"]
        self.assertIn("senior software engineer", payload["input"][0]["content"])
        self.assertEqual(payload["temperature"], 0.2)

    def test_explicit_system_overrides_preset(self):
        self.client.ask("x", preset="code-review", system="custom")
        self.assertEqual(self.transport.calls[0]["payload"]["input"][0]["content"], "custom")

    def test_unknown_preset_is_a_configuration_error(self):
        with self.assertRaises(GrokConfigError):
            self.client.ask("x", preset="nope")

    def test_dry_run_builds_identical_body(self):
        body = self.client.build_request("hi", web_search=True)
        self.client.ask("hi", web_search=True)
        self.assertEqual(body, self.transport.calls[0]["payload"])


class ResponseParsingTests(unittest.TestCase):
    def test_ask_extracts_text_model_usage_and_citations(self):
        client, _, _ = make_client(
            [
                FakeResponse(
                    200,
                    responses_payload(
                        "answer", citations=["https://x.ai/news", "https://x.ai/news", "https://docs.x.ai"]
                    ),
                )
            ]
        )
        response = client.ask("q")
        self.assertEqual(response.text, "answer")
        self.assertEqual(response.model, "grok-4.7")
        self.assertEqual(response.id, "resp_123")
        self.assertEqual(response.usage["total_tokens"], 46)
        self.assertEqual(response.citations, ["https://x.ai/news", "https://docs.x.ai"])
        self.assertTrue(response)

    def test_output_text_walks_message_content_when_top_level_missing(self):
        payload = responses_payload("walked")
        payload.pop("citations")
        client, _, _ = make_client(
            [
                FakeResponse(
                    200,
                    {
                        "output": [
                            {"type": "reasoning", "summary": []},
                            {
                                "type": "message",
                                "content": [
                                    {"type": "output_text", "text": "walked"},
                                    {"type": "output_text", "text": " text"},
                                ],
                            },
                        ]
                    },
                )
            ]
        )
        self.assertEqual(client.ask("q").text, "walked text")

    def test_empty_response_body_is_a_parse_error(self):
        client, _, _ = make_client([FakeResponse(200, None)])
        with self.assertRaises(GrokParseError):
            client.ask("q")

    def test_non_json_body_is_a_parse_error(self):
        client, _, _ = make_client([FakeResponse(200, b"<html>nope</html>")])
        with self.assertRaises(GrokParseError):
            client.ask("q")


class RetryTests(unittest.TestCase):
    def test_auth_error_is_not_retried(self):
        client, transport, slept = make_client(
            [FakeResponse(401, {"error": {"message": "bad key"}})]
        )
        with self.assertRaises(GrokAuthError) as ctx:
            client.ask("q")
        self.assertIn("bad key", str(ctx.exception))
        self.assertEqual(len(transport.calls), 1)
        self.assertEqual(slept, [])

    def test_bad_request_is_not_retried(self):
        client, transport, _ = make_client(
            [FakeResponse(400, {"error": {"message": "invalid model"}})]
        )
        with self.assertRaises(GrokBadRequest):
            client.ask("q")
        self.assertEqual(len(transport.calls), 1)

    def test_rate_limit_honours_retry_after_then_succeeds(self):
        client, transport, slept = make_client(
            [
                FakeResponse(429, {"error": {"message": "slow down"}}, {"Retry-After": "2"}),
                FakeResponse(200, responses_payload("finally")),
            ]
        )
        response = client.ask("q")
        self.assertEqual(response.text, "finally")
        self.assertEqual(len(transport.calls), 2)
        self.assertEqual(slept, [2.0])

    def test_server_error_is_retried_with_exponential_backoff(self):
        client, transport, slept = make_client(
            [
                FakeResponse(503, {"error": {"message": "down"}}),
                FakeResponse(503, {"error": {"message": "down"}}),
                FakeResponse(200, responses_payload("up")),
            ]
        )
        self.assertEqual(client.ask("q").text, "up")
        self.assertEqual(len(slept), 2)
        self.assertLessEqual(slept[0], 0.01 * 2 + 0.01)
        for value in slept:
            self.assertGreaterEqual(value, 0)

    def test_server_error_surfaces_after_retries_are_exhausted(self):
        client, transport, _ = make_client(
            [FakeResponse(500, {"error": {"message": "boom"}}) for _ in range(4)],
            max_retries=3,
        )
        with self.assertRaises(GrokServerError):
            client.ask("q")
        self.assertEqual(len(transport.calls), 4)

    def test_timeout_is_retried(self):
        client, transport, _ = make_client(
            [GrokTimeout("slow"), FakeResponse(200, responses_payload("ok"))]
        )
        self.assertEqual(client.ask("q").text, "ok")
        self.assertEqual(len(transport.calls), 2)

    def test_network_error_surfaces_after_retries(self):
        client, _, _ = make_client([GrokNetworkError("dns")] * 2, max_retries=1)
        with self.assertRaises(GrokNetworkError):
            client.ask("q")

    def test_retry_after_is_capped_by_max_backoff(self):
        client, _, slept = make_client(
            [
                FakeResponse(429, {"error": {"message": "wait"}}, {"Retry-After": "9999"}),
                FakeResponse(200, responses_payload()),
            ],
            max_backoff=5.0,
        )
        client.ask("q")
        self.assertEqual(slept, [5.0])


class StructuredOutputTests(unittest.TestCase):
    def test_structured_sends_json_schema_and_parses_result(self):
        body = {"verdict": "approve", "summary": "fine", "findings": []}
        client, transport, _ = make_client(
            [FakeResponse(200, responses_payload(json.dumps(body)))]
        )
        result = client.structured("review", CODE_REVIEW_SCHEMA, schema_name="code_review")
        self.assertEqual(result, body)
        fmt = transport.calls[0]["payload"]["text"]["format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertEqual(fmt["name"], "code_review")
        self.assertEqual(fmt["schema"], CODE_REVIEW_SCHEMA)

    def test_structured_accepts_a_schema_registry_name(self):
        client, transport, _ = make_client(
            [FakeResponse(200, responses_payload('{"verdict":"approve","summary":"ok","findings":[]}'))]
        )
        client.structured("review", "code-review")
        self.assertIn("text", transport.calls[0]["payload"])

    def test_structured_tolerates_markdown_fences(self):
        fenced = "```json\n{\"a\": 1}\n```"
        client, _, _ = make_client([FakeResponse(200, responses_payload(fenced))])
        self.assertEqual(client.structured("x", {"type": "object"}), {"a": 1})

    def test_structured_rejects_an_unknown_schema_name(self):
        client, transport, _ = make_client([])
        with self.assertRaises(GrokConfigError) as ctx:
            client.structured("x", "no-such-schema")
        self.assertIn("unknown schema", str(ctx.exception))
        self.assertEqual(transport.calls, [])

    def test_structured_rejects_non_json(self):
        client, _, _ = make_client([FakeResponse(200, responses_payload("not json at all"))])
        with self.assertRaises(GrokParseError):
            client.structured("x", {"type": "object"})

    def test_review_code_uses_the_review_schema(self):
        client, transport, _ = make_client(
            [
                FakeResponse(
                    200,
                    responses_payload('{"verdict":"request-changes","summary":"s","findings":[]}'),
                )
            ]
        )
        result = client.review_code("def f(): pass", language="python", focus="naming")
        self.assertEqual(result["verdict"], "request-changes")
        payload = transport.calls[0]["payload"]
        self.assertEqual(payload["text"]["format"]["name"], "code_review")
        prompt = payload["input"][-1]["content"]
        self.assertIn("Language: python", prompt)
        self.assertIn("Focus: naming", prompt)
        self.assertIn("def f(): pass", prompt)


class ConfigurationTests(unittest.TestCase):
    def test_missing_api_key_raises_before_any_request(self):
        transport = FakeTransport([FakeResponse(200, responses_payload())])
        client = Grok(api_key="", transport=transport)
        with self.assertRaises(GrokConfigError):
            client.ask("q")
        self.assertEqual(transport.calls, [])

    def test_base_url_trailing_slash_is_normalised(self):
        client, transport, _ = make_client([FakeResponse(200, responses_payload())])
        client.base_url = "https://example.test/v1/"
        client.ask("q")
        self.assertEqual(transport.calls[0]["url"], "https://example.test/v1/responses")

    def test_models_lists_ids(self):
        client, transport, _ = make_client(
            [FakeResponse(200, {"data": [{"id": "grok-4.7"}, {"id": "grok-4.6"}]})]
        )
        self.assertEqual([m["id"] for m in client.models()], ["grok-4.7", "grok-4.6"])
        self.assertEqual(transport.calls[0]["method"], "GET")

    def test_models_error_is_mapped(self):
        client, _, _ = make_client([FakeResponse(403, {"error": {"message": "no access"}})])
        with self.assertRaises(GrokAuthError):
            client.models()


class LegacyChatTests(unittest.TestCase):
    def test_chat_uses_chat_completions_shape(self):
        payload = {
            "id": "chat_1",
            "model": "grok-4.7",
            "choices": [{"message": {"role": "assistant", "content": "legacy"}}],
            "usage": {"total_tokens": 3},
        }
        client, transport, _ = make_client([FakeResponse(200, payload)])
        response = client.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(response.text, "legacy")
        self.assertEqual(transport.calls[0]["url"], "https://api.grok.com/v1/chat/completions")
        self.assertEqual(
            transport.calls[0]["payload"]["messages"], [{"role": "user", "content": "hi"}]
        )


if __name__ == "__main__":
    unittest.main()
