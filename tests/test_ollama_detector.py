import json
from urllib.request import Request

from pseudonym_lab.ollama_detector import OllamaDetector
from pseudonym_lab.synthetic import generate_corpus


def test_ollama_detector_uses_local_json_api(monkeypatch):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return json.dumps(
                {
                    "message": {
                        "content": json.dumps(
                            {"entities": [{"label": "PERSON", "text": "김가온"}]},
                            ensure_ascii=False,
                        )
                    }
                },
                ensure_ascii=False,
            ).encode("utf-8")

    def fake_urlopen(request: Request, timeout: float):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr("pseudonym_lab.ollama_detector.urlopen", fake_urlopen)
    document = generate_corpus(subjects=1, docs_per_subject=1)[0]
    detector = OllamaDetector("llama3.1:8b")
    spans = detector.detect(document)

    assert captured["url"].endswith("/api/chat")
    assert captured["payload"]["model"] == "llama3.1:8b"
    assert captured["payload"]["stream"] is False
    assert spans[0].text == "김가온"


def test_ollama_detector_supports_context_blind_prompt_mode(monkeypatch):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return json.dumps(
                {
                    "message": {
                        "content": json.dumps(
                            {"entities": []},
                            ensure_ascii=False,
                        )
                    }
                },
                ensure_ascii=False,
            ).encode("utf-8")

    def fake_urlopen(request: Request, timeout: float):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr("pseudonym_lab.ollama_detector.urlopen", fake_urlopen)
    document = generate_corpus(subjects=1, docs_per_subject=1)[0]
    detector = OllamaDetector(
        "llama3.1:8b",
        prompt_mode="blind",
        allowed_labels={"PERSON", "PHONE"},
    )
    detector.detect(document)
    content = captured["payload"]["messages"][1]["content"]
    assert "문맥상 준식별자는 무시" in content
    assert '"DATE"' not in content
