import json
from unittest.mock import MagicMock, patch
import pytest
import requests

from app.services.llm_extractor import (
    call_ollama_json,
    extract_and_validate_kernel_sentences,
    extract_kernel_sentences,
    extract_kernel_sentences_fallback,
)


def test_call_ollama_json_parses_string_response():
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "response": json.dumps(
            {
                "kernel_sentences": [
                    "El agricultor riega los tomates.",
                    "El agricultor evalúa la temperatura.",
                ]
            }
        )
    }
    mock_resp.raise_for_status.return_value = None

    with patch("app.services.llm_extractor.requests.post", return_value=mock_resp) as mock_post:
        result = call_ollama_json("Texto de prueba", model="qwen2.5")
        assert "kernel_sentences" in result
        assert len(result["kernel_sentences"]) == 2
        called_payload = mock_post.call_args.kwargs["json"]
        assert called_payload["model"] == "qwen2.5"
        assert called_payload["format"] == "json"
        assert called_payload["stream"] is False


def test_extract_kernel_sentences_with_mocked_ollama():
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "response": json.dumps(
            {
                "kernel_sentences": [
                    "El cliente abre una cuenta.",
                    "Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
                ]
            }
        )
    }
    mock_resp.raise_for_status.return_value = None

    with patch("app.services.llm_extractor.requests.post", return_value=mock_resp):
        ks_list = extract_kernel_sentences(
            "El cliente abre una cuenta y retira dinero si tiene saldo positivo.",
            model="llama3.1",
        )
        assert ks_list == [
            "El cliente abre una cuenta.",
            "Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente.",
        ]


def test_extract_kernel_sentences_fallback_on_connection_error():
    with patch(
        "app.services.llm_extractor.requests.post",
        side_effect=requests.ConnectionError("Ollama offline"),
    ):
        ks_list = extract_kernel_sentences(
            "El agricultor riega los tomates y evalúa la temperatura.",
            use_fallback_on_error=True,
        )
        assert "El agricultor riega los tomates." in ks_list
        assert "El agricultor evalúa la temperatura." in ks_list


def test_extract_kernel_sentences_raises_when_fallback_disabled():
    with patch(
        "app.services.llm_extractor.requests.post",
        side_effect=requests.ConnectionError("Ollama offline"),
    ):
        with pytest.raises(requests.ConnectionError):
            extract_kernel_sentences(
                "El agricultor riega los tomates.",
                use_fallback_on_error=False,
            )


def test_extract_and_validate_kernel_sentences_pipeline():
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "response": json.dumps(
            {
                "kernel_sentences": [
                    "El agricultor riega los tomates.",
                    "La cuenta es abierta.",
                ]
            }
        )
    }
    mock_resp.raise_for_status.return_value = None

    with patch("app.services.llm_extractor.requests.post", return_value=mock_resp):
        results = extract_and_validate_kernel_sentences("Texto mixto.")
        assert len(results) == 2
        assert results[0]["sentence_text"] == "El agricultor riega los tomates."
        assert results[0]["is_valid_nlp"] is True
        assert results[0]["nlp_errors"] == []

        assert results[1]["sentence_text"] == "La cuenta es abierta."
        assert results[1]["is_valid_nlp"] is False
        assert "passive_voice" in results[1]["nlp_errors"]


def test_extract_kernel_sentences_fallback_conditional_normalization():
    raw = "El cliente abre una cuenta y el banco provee el dinero si la cuenta tiene un saldo positivo."
    ks = extract_kernel_sentences_fallback(raw)
    assert len(ks) == 2
    assert ks[0] == "El cliente abre una cuenta."
    assert ks[1].startswith("Si la cuenta tiene un saldo positivo entonces ")

