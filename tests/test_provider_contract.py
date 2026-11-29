"""Run inside the derived image with --network none; responses are mocked."""

import json
import unittest
from unittest.mock import patch

import httpx
import requests
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI
import httpx2 as sdk_httpx
from pydantic import BaseModel

from auto_ontology.utils.llm_invoke import _build_client
from nemo_retriever.models.inference.main_text_embed import _http_embed_openai_compat


class Answer(BaseModel):
    """Small structured response for the wire-contract check."""
    answer: str


class ProviderContractTest(unittest.TestCase):
    def test_nim_discovery_and_structured_chat(self):
        model = "nvidia/nemotron-3.5-lightning-30b-a3b"
        captured = []

        def send(_session, request, **kwargs):
            if request.method == "GET":
                body = {"object": "list", "data": [{"id": model, "object": "model", "owned_by": "nvidia"}]}
            else:
                captured.append(json.loads(request.body))
                body = {"id": "offline-nim", "model": model, "object": "chat.completion",
                        "choices": [{"index": 0, "message": {"role": "assistant", "content": '{"answer":"ok"}'}, "finish_reason": "stop"}]}
            response = requests.Response()
            response.status_code = 200
            response.url = request.url
            response._content = json.dumps(body).encode()
            return response

        with patch.object(requests.Session, "send", send):
            client = _build_client(model=model, api_key="fake-offline-key",
                                   base_url="https://integrate.api.nvidia.com/v1",
                                   temperature=0, max_tokens=1024)
            self.assertEqual(type(client).__name__, "ChatNVIDIA")
            result = client.with_structured_output(Answer).invoke([HumanMessage(content="offline check")])
        self.assertEqual(result.answer, "ok")
        self.assertEqual(captured[0]["model"], model)
        self.assertTrue("response_format" in captured[0] or "nvext" in captured[0])

    def test_gpt_uses_bare_model_id_and_structured_chat(self):
        client = _build_client(model="gpt-5.4-mini", api_key="fake-offline-key",
                               base_url="https://api.openai.com/v1", temperature=0,
                               max_tokens=1024)
        self.assertIsInstance(client, ChatOpenAI)
        captured = []

        def send(_client, request, **kwargs):
            captured.append(json.loads(request.content))
            return sdk_httpx.Response(200, request=request, json={
                "id": "offline-contract", "object": "chat.completion", "created": 0,
                "model": "gpt-5.4-mini",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": '{"answer":"ok"}'}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            })

        with patch.object(type(client.root_client._client), "send", send):
            result = client.with_structured_output(Answer, method="json_schema").invoke([HumanMessage(content="offline check")])
        self.assertEqual(result.answer, "ok")
        self.assertEqual(captured[0]["model"], "gpt-5.4-mini")
        self.assertEqual(captured[0]["response_format"]["type"], "json_schema")
        self.assertNotIn("temperature", captured[0])
        self.assertEqual(captured[0]["max_completion_tokens"], 1024)

    def test_embedding_payloads_keep_each_providers_contract(self):
        for provider, endpoint, model in [
            ("openai", "https://api.openai.com/v1", "text-embedding-3-small"),
            ("nim", "https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3.5-embed-1b"),
        ]:
            for input_type in ("passage", "query"):
                captured = []

                def send(_client, request, **kwargs):
                    captured.append(json.loads(request.content))
                    return httpx.Response(200, request=request, json={"data": [{"index": 0, "embedding": [0.1, 0.2, 0.3]}]})

                with self.subTest(provider=provider, input_type=input_type), patch.object(httpx.Client, "send", send):
                    result = _http_embed_openai_compat(
                        ["sample"], api_key="fake-offline-key", endpoint_url=endpoint,
                        model_name=model, encoding_format="float", input_type=input_type,
                        truncate="END", modalities=["text"], max_retries=0,
                    )
                    self.assertEqual(result, [[0.1, 0.2, 0.3]])
                    self.assertEqual(captured[0]["model"], model)
                    if provider == "openai":
                        self.assertEqual(set(captured[0]), {"model", "input", "encoding_format"})
                    else:
                        self.assertEqual(captured[0]["input_type"], input_type)
                        self.assertEqual(captured[0]["truncate"], "END")


if __name__ == "__main__":
    unittest.main()
