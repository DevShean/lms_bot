import json
import sys

from bot.ollama_client import OllamaClient
from bot.quiz_bot import QuizBot

CONFIG_FILE = "config.json"


def load_config() -> dict:
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"[Error] {CONFIG_FILE} not found. Run from the lms_bot directory.")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"[Error] Invalid JSON in {CONFIG_FILE}: {e}")
        sys.exit(1)


def check_ollama(config: dict):
    client = OllamaClient(config["ollama"]["base_url"], config["ollama"]["model"])
    print(f"[Setup] Checking Ollama at {config['ollama']['base_url']} ...")
    try:
        models = client.list_models()
    except Exception:
        print(
            "\n[Error] Ollama is not reachable.\n"
            "  1. Install Ollama: https://ollama.com/download\n"
            "  2. Start it:       ollama serve\n"
            f"  3. Pull the model: ollama pull {config['ollama']['model']}\n"
        )
        sys.exit(1)

    model = config["ollama"]["model"]
    if not any(model in m for m in models):
        print(
            f"\n[Warning] Model '{model}' may not be pulled yet.\n"
            f"  Run: ollama pull {model}\n"
            "  (Continuing anyway — Ollama will auto-pull on first use if configured.)\n"
        )
    else:
        print(f"[Setup] Model '{model}' is ready.")


def main():
    print("=" * 60)
    print("  LMS Quiz Bot  —  powered by Ollama")
    print("=" * 60)

    config = load_config()
    check_ollama(config)

    bot = QuizBot(config)
    print("\n[Setup] Launching Chrome browser...")
    bot.start()

    print(
        "\n[Ready] Chrome is open.\n"
        "        1. Log in to your LMS account in the browser\n"
        "        2. Navigate to your quiz and open the first question\n"
        "        3. Come back here and press ENTER\n"
    )
    input("  >>> Press ENTER when you are on the first question <<<\n")

    try:
        bot.run()
    except ConnectionError as e:
        print(f"\n[Error] {e}")
    except KeyboardInterrupt:
        print("\n[Bot] Interrupted by user.")
    finally:
        input("\nPress ENTER to close the browser...")
        bot.close()


if __name__ == "__main__":
    main()
