# TestIT: AI-Powered ISTQB Software Testing Tool

Requirements → AI-generated ISTQB test cases → validation → structured, executable steps → Playwright execution on any website → failure review → ISTQB/Bugzilla-style bug reports → HTML/PDF reports. Everything is stored in SQLite and driven from a Streamlit interface.

## 1. Architecture

```
generator/   Ollama client, prompts, JSON schema, validator (coverage, duplicate IDs, references), generation with retry
execution/   actions.py (structured step format) · translator.py (test case -> actions) · profile.py (site profile)
             locators.py · runner.py (Playwright) · cli.py/service.py (runs in a subprocess)
bugs/        service.py (failure review, drafts, duplicate detection, status) · bugzilla.py (optional API)
reports/     html_report.py · pdf_report.py
storage/     db.py (SQLite)
interface/   Streamlit app (9 sections) · theme.py = TestIT look & feel (CSS, hover effects)
media/       logo.jfif (TestIT logo; replace it with your own file of the same name)
branding.py  app name, colours, logo loading (used by the app and the reports)
tests/       pytest suite
demo_site/   small SauceDemo-like website for safe end-to-end testing
samples/     demo/SauceDemo site profiles + sample test cases
requirements/requirements.json   sample requirements
```

### How a test goes from text to browser
1. The LLM writes natural-language steps (`"Click the Login button."`).
2. The **translator** maps them to structured actions: `navigate, click, fill, select, assert_visible, assert_not_visible, assert_text, assert_url, wait_for`. Targets look like `button=Login`, `field=username`, `link=About`, `css=#id`, `text=…`, `label=…`, `placeholder=…`, `testid=…`, `role=button[name=Save]`.
3. Each test gets a translation status:
   * **READY** – every step and the expected result were translated with concrete targets/values.
   * **REVIEW** – translated, but something is uncertain (unusual precondition, descriptive test data, LLM-assisted step, part of the expected result unverified). It only runs after you approve it.
   * **BLOCKED** – a step cannot be translated, or there is no verifiable assertion. It is **never executed and never reported as passed**; you can fix the steps by hand in the UI.
4. A **site profile** (JSON) teaches the translator your website's wording: element names, page URLs, and what "the products page is displayed" means (URL/text assertions). See `samples/demo_profile.json`.

### Result statuses
| Status | Meaning |
|---|---|
| PASS | all steps ran, all assertions held |
| FAIL | an assertion did not hold (application behaved differently) |
| ERROR | a step could not be performed (element missing/ambiguous, timeout, network/browser error) |
| BLOCKED | not executed (untranslatable, unapproved, destructive without authorisation, outside allowed domains) |

A FAIL/ERROR is only a **candidate bug**. On *Execution Results → Failure review* you confirm it (new bug report), link it to an existing bug, or dismiss it. Duplicate detection only *suggests* similar bugs; you decide.

### Safety
* Steps containing words like delete, pay, purchase, place order, register, sign up … are flagged destructive and **blocked unless you tick the authorisation box**.
* Navigation outside the target website's domain (plus `allowed_domains` in the profile) is blocked.
* Passwords/API keys live only in `.env`. Tests reference them as `{{env:SITE_PASSWORD}}`; they are masked (`***`) in logs and never written to the database.
* The UI treats ambiguous targets as errors instead of clicking "the first match".

## 2. Requirements
* Windows 10/11, **Python 3.10 or newer** (3.11/3.12 recommended)
* [Ollama](https://ollama.com/download) with the model `qwen3.5:9b`
* Internet access once, for pip and the Playwright browser download

## 3. Installation (Windows, `cmd`)
```bat
cd "C:\Users\hayth\OneDrive\Bureau\ISTQB PROJECT"
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m playwright install chromium
copy .env.example .env
```
(`setup.bat` does all of this.)

### Ollama
```bat
ollama pull qwen3.5:9b
ollama serve
```
(Ollama usually already runs in the background; if `ollama serve` says the port is in use, that is fine.) Check it:
```bat
python scripts\check_llm.py
```
To use another model/host edit `OLLAMA_MODEL` / `OLLAMA_HOST` in `.env`.

## 4. Start the application
```bat
.venv\Scripts\activate
streamlit run interface\app.py
```
(or double-click `run_app.bat`). The browser opens at http://localhost:8501.

## 5. Using it
1. **Requirements** – click *Load sample (SauceDemo login)*, or upload/paste your own JSON (`id`, `title`, `user_story`, `acceptance_criteria: [{id, description}]`) or use the form.
2. **Test Case Generation** – choose the requirement → *Generate test cases*. The validator reports invalid JSON/schema, duplicate IDs, unknown references and **uncovered acceptance criteria**; it retries once with that feedback. *Save test cases to project*.
   Without Ollama you can import `samples/sample_test_cases.json` on **Generated Test Cases**.
3. **Generated Test Cases** – filter, open, edit (re-validated on save), delete.
4. **Website Test Execution** – enter the URL, edit the site profile, choose browser/timeouts/screenshots, *Translate all test cases*, review notes, edit/approve steps, select tests, **Run tests**.
   *Try it risk-free:* `python scripts\serve_demo_site.py` then use `http://127.0.0.1:8765/index.html` with the default profile. For SauceDemo use `samples/saucedemo_profile.json` and `https://www.saucedemo.com/`.
5. **Execution Results** – counts, per-test details with screenshots, **Open Report** (opens the HTML in your browser), download HTML/PDF, and failure review → bug reports.
6. **Bug Reports** – search/filter, open, update status/severity/assignee/fixed-by, mark duplicates, export HTML/PDF, download screenshots, optional *Submit to Bugzilla*.
7. **Report History** – every report you opened or exported.

### Bugzilla (optional)
Fill `BUGZILLA_URL`, `BUGZILLA_API_KEY`, `BUGZILLA_PRODUCT`, `BUGZILLA_COMPONENT` in `.env`. The app works fully without it.

### Authentication
* Login forms: put values in `.env` (`SITE_USER`, `SITE_PASSWORD`) and use `{{env:SITE_USER}}` as test data.
* HTTP basic auth: enter the *names* of the environment variables on the execution page.
* Saved sessions: path to a Playwright storage-state file.

## 6. Run the tests
```bat
python -m pytest
```
Tests needing Ollama are skipped with an explicit `OLLAMA UNAVAILABLE` banner (never reported as passed). Browser tests need Playwright's browser (`python -m playwright install chromium`).

## 7. Troubleshooting
| Problem | Fix |
|---|---|
| `Cannot reach Ollama` | Start Ollama; check `OLLAMA_HOST`; `ollama list` |
| `model not installed` | `ollama pull qwen3.5:9b` |
| `Executable doesn't exist` | `python -m playwright install chromium` |
| Generation returns invalid JSON | Retry; try `OLLAMA_THINK=false`; smaller requirement; the validator tells you what was wrong |
| Every test BLOCKED | Add `urls`, `elements`, `pages` to the site profile, or edit the steps by hand |
| Test is ERROR "No element found" | The target does not exist on the page – fix the profile mapping / target |
| Test is ERROR "matches N elements" | Use a more specific target (`css=`, `id=`, `testid=`) |
| Corporate proxy / SSL errors | Set `HTTPS_PROXY` in the environment |
| Reset everything | Close the app, delete the `data` folder |

## 8. Known limitations
* The model cannot verify that generated tests are *semantically* faithful to the requirements; the validator checks structure, traceability and coverage. Review generated tests.
* Rule-based translation understands common phrasing (click/enter/select/navigate/verify). Unusual wording is BLOCKED or REVIEW by design.
* Visual/layout checks, file uploads/downloads, drag-and-drop, iframes and multi-tab flows are not supported by the action set.
