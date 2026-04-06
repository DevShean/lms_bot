import re
import time

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

from bot.ollama_client import OllamaClient


class QuizBot:
    def __init__(self, config: dict):
        self.config = config
        self.driver: webdriver.Chrome | None = None
        self.wait: WebDriverWait | None = None
        self.ollama = OllamaClient(
            config["ollama"]["base_url"],
            config["ollama"]["model"],
        )

    # ------------------------------------------------------------------
    # Browser management
    # ------------------------------------------------------------------

    def start(self):
        options = Options()
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--start-maximized")
        if self.config.get("browser", {}).get("headless"):
            options.add_argument("--headless=new")

        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=options)
        self.wait = WebDriverWait(self.driver, 10)

        quiz_url = self.config.get("quiz_url", "").strip()
        if quiz_url:
            print(f"[Bot] Opening: {quiz_url}")
            self.driver.get(quiz_url)

    def close(self):
        if self.driver:
            self.driver.quit()
            self.driver = None

    # ------------------------------------------------------------------
    # Question detection
    # ------------------------------------------------------------------

    def _try_selectors(self, selectors: list[str]) -> list:
        """Return all elements matched by the first selector that yields results."""
        for sel in selectors:
            try:
                elements = self.driver.find_elements(By.CSS_SELECTOR, sel)
                visible = [e for e in elements if e.is_displayed()]
                if visible:
                    return visible
            except Exception:
                continue
        return []

    def detect_question(self) -> str | None:
        selectors = self.config["selectors"]["question"]
        elements = self._try_selectors(selectors)
        for el in elements:
            text = el.text.strip()
            if len(text) > 10:
                return text

        # Fallback: scan for text near radio buttons
        return self._question_near_radios()

    def _question_near_radios(self) -> str | None:
        try:
            radios = self.driver.find_elements(
                By.CSS_SELECTOR, "input[type='radio'], input[type='checkbox']"
            )
            if not radios:
                return None

            ancestor = radios[0].find_element(
                By.XPATH,
                "./ancestor::*[self::div or self::section or self::article or self::fieldset][1]",
            )
            text_nodes = ancestor.find_elements(
                By.XPATH,
                ".//p | .//h2 | .//h3 | .//h4 | .//span[not(ancestor::label)]",
            )
            for node in text_nodes:
                t = node.text.strip()
                if len(t) > 15:
                    return t
        except Exception:
            pass
        return None

    # ------------------------------------------------------------------
    # Choice detection
    # ------------------------------------------------------------------

    def detect_choices(self) -> list[tuple]:
        """Return list of (WebElement, label_text) for all answer choices."""
        choices = []
        try:
            radios = self.driver.find_elements(
                By.CSS_SELECTOR, "input[type='radio'], input[type='checkbox']"
            )
            for radio in radios:
                if not radio.is_displayed():
                    continue
                label = self._get_label(radio)
                if label:
                    choices.append((radio, label))
        except Exception:
            pass

        # Fallback: try label-based selector list from config
        if not choices:
            choices = self._choices_from_label_selectors()

        return choices

    def _get_label(self, input_el) -> str | None:
        # Strategy 1: <label for="id">
        try:
            input_id = input_el.get_attribute("id")
            if input_id:
                label = self.driver.find_element(
                    By.CSS_SELECTOR, f"label[for='{input_id}']"
                )
                t = label.text.strip()
                if t:
                    return t
        except Exception:
            pass

        # Strategy 2: ancestor <label>
        try:
            label = input_el.find_element(By.XPATH, "./ancestor::label[1]")
            t = label.text.strip()
            if t:
                return t
        except Exception:
            pass

        # Strategy 3: following sibling label or span
        try:
            sibling = input_el.find_element(
                By.XPATH,
                "following-sibling::label[1] | following-sibling::span[1]",
            )
            t = sibling.text.strip()
            if t:
                return t
        except Exception:
            pass

        # Strategy 4: parent element text (minus nested inputs)
        try:
            parent = input_el.find_element(By.XPATH, "..")
            t = parent.text.strip()
            if t and len(t) < 300:
                return t
        except Exception:
            pass

        return None

    def _choices_from_label_selectors(self) -> list[tuple]:
        """Used when radio buttons themselves are hidden (CSS-styled radios)."""
        selectors = self.config["selectors"].get("answer_label", [])
        choices = []
        for sel in selectors:
            try:
                labels = self.driver.find_elements(By.CSS_SELECTOR, sel)
                visible = [l for l in labels if l.is_displayed() and l.text.strip()]
                if visible:
                    return [(lbl, lbl.text.strip()) for lbl in visible]
            except Exception:
                continue
        return choices

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------

    def click_element(self, element):
        try:
            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
            time.sleep(0.3)
            element.click()
        except Exception:
            self.driver.execute_script("arguments[0].click();", element)

    def click_next(self) -> bool:
        selectors = self.config["selectors"]["next_button"]
        for sel in selectors:
            try:
                btn = self.driver.find_element(By.CSS_SELECTOR, sel)
                if btn.is_displayed() and btn.is_enabled():
                    self.click_element(btn)
                    return True
            except Exception:
                continue

        # Fallback: search by visible text
        for keyword in ["next", "continue", "submit", "proceed", "save"]:
            xpath = (
                f"//button[contains(translate(normalize-space(.),"
                f"'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'{keyword}')] | "
                f"//input[@type='submit' and contains(translate(@value,"
                f"'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'{keyword}')] | "
                f"//a[contains(translate(normalize-space(.),"
                f"'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'{keyword}')]"
            )
            try:
                btns = self.driver.find_elements(By.XPATH, xpath)
                for btn in btns:
                    if btn.is_displayed() and btn.is_enabled():
                        self.click_element(btn)
                        return True
            except Exception:
                continue

        return False

    # ------------------------------------------------------------------
    # AI response parsing
    # ------------------------------------------------------------------

    def _parse_answer_index(self, response: str, num_choices: int) -> int | None:
        # Match a digit 1-9
        digits = re.findall(r"\b([1-9])\b", response)
        if digits:
            idx = int(digits[0]) - 1
            if 0 <= idx < num_choices:
                return idx

        # Match a letter A-E
        letters = re.findall(r"\b([A-Ea-e])\b", response)
        if letters:
            idx = ord(letters[0].upper()) - ord("A")
            if 0 <= idx < num_choices:
                return idx

        return None

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self):
        delay = float(self.config.get("delay_between_questions", 2.0))
        question_count = 0
        prev_question_text = None

        while True:
            time.sleep(delay)

            question = self.detect_question()
            if not question:
                print("\n[Bot] No question detected — quiz may be complete or page changed.")
                break

            # Guard against re-answering the same question after a failed Next click
            if question == prev_question_text:
                print("[Bot] Same question still showing. Retrying Next button...")
                if not self.click_next():
                    print("[Bot] Could not click Next. Stopping.")
                    break
                continue

            choices = self.detect_choices()
            if not choices:
                print(f"[Bot] No answer choices found for: {question[:80]}...")
                print("[Bot] Skipping — trying Next anyway.")
                self.click_next()
                continue

            question_count += 1
            print(f"\n{'='*60}")
            print(f"[Question {question_count}] {question}")
            print("[Choices]:")
            for i, (_, label) in enumerate(choices):
                print(f"  {i + 1}. {label}")

            choice_texts = [label for _, label in choices]
            print("[Bot] Asking Ollama...")
            ai_response = self.ollama.answer_question(question, choice_texts)
            print(f"[AI] {ai_response}")

            idx = self._parse_answer_index(ai_response, len(choices))
            if idx is None:
                print("[Bot] Could not parse answer — skipping this question.")
                self.click_next()
                continue

            selected_label = choices[idx][1]
            print(f"[Bot] Selecting #{idx + 1}: {selected_label}")
            self.click_element(choices[idx][0])
            time.sleep(0.5)

            prev_question_text = question
            clicked = self.click_next()
            if not clicked:
                print("[Bot] Could not find Next/Submit button. Stopping.")
                break
            print("[Bot] Clicked Next.")

        print(f"\n[Bot] Finished. Answered {question_count} question(s).")
