import requests


class OllamaClient:
    def __init__(self, base_url: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.model = model

    def answer_question(self, question: str, choices: list[str]) -> str:
        choice_list = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(choices))
        prompt = (
            "You are taking a quiz. Read the question carefully and pick the correct answer.\n"
            "Reply ONLY with the number of the correct choice (e.g. 1, 2, 3). "
            "Do NOT include any explanation.\n\n"
            f"Question: {question}\n\n"
            f"Choices:\n{choice_list}\n\n"
            "Answer (number only):"
        )

        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0},
                },
                timeout=60,
            )
            response.raise_for_status()
            return response.json()["response"].strip()
        except requests.exceptions.ConnectionError:
            raise ConnectionError(
                f"Cannot connect to Ollama at {self.base_url}. "
                "Make sure Ollama is running: https://ollama.com"
            )
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                raise ValueError(
                    f"Model '{self.model}' not found in Ollama. "
                    f"Pull it first: ollama pull {self.model}"
                )
            raise

    def list_models(self) -> list[str]:
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            response.raise_for_status()
            return [m["name"] for m in response.json().get("models", [])]
        except Exception:
            return []
