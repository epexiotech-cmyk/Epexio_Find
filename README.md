# Epexio Find: Local Business B2B Lead Engine & Mini-CRM

A locally hosted, 100% offline Lead Qualification Engine & Mini-CRM built in Python with Streamlit. Designed specifically for Indian local business outreach with zero third-party API dependencies, ₹0 running cost, Dual-Track Lead Scoring, Native Windows WhatsApp integration, and background hardware guardrails for smooth multitasking.

---

## ⚡ Quick Launch (One-Line Command)

Activate the virtual environment and launch the local Streamlit dashboard:

```powershell
.\.venv\Scripts\streamlit.exe run app.py
```
*(The dashboard opens automatically in your browser at `http://localhost:8501`)*

---

## 🎯 1. Dual-Track Lead Funnels & Scoring

Every prospect is classified into one of two distinct funnels:

| Funnel Track | Review Range | Target Business Profile | Value Pitch Strategy | Scoring Weights |
| :--- | :--- | :--- | :--- | :--- |
| **🚀 Fresh Launch (Day-0)** | 0 to 5 reviews | Newly registered businesses with zero/low reviews seeking early traction. | *"Establish digital presence, get indexed on Google, and start generating customer calls before competitors take the local market."* | Mobile (+25), Address (+10), Day-0 ultra-fresh $\le$ 2 reviews (+15), No website (+10). Score: **70–100** |
| **⭐ Authority Upgrade** | 15+ reviews, rating $\ge$ 4.2★ | Established local businesses with proven reputations losing direct inquiries. | *"Monetize your existing 4.8★ reputation, stop losing direct inquiries to competitors, and automate customer booking/inquiries."* | Mobile (+25), Rating $\ge$ 4.7★ (+15), Review volume $\ge$ 50 (+15), Address (+10). Score: **80–100** |

All leads maintain their respective service offerings:
- `WEB_DEV`: Custom modern business website with high-intent Google Search SEO.
- `ECOMM_APP`: Direct WhatsApp digital catalog / B2B ordering mobile app.
- `DIGITAL_MKTG`: Monthly social poster retainers, reels, and local Meta ad funnels.

---

## 🤖 2. 100% Offline Local AI Outreach Generator (`ai_generator.py`)

- **Strictly ₹0 & 100% Offline:** No third-party APIs (no OpenAI, no Groq, no Anthropic). No Ollama dependency.
- **In-Engine GGUF Support:** Built-in loader for quantized models (e.g. `Qwen2.5-0.5B-Instruct-GGUF` ~395MB) using `huggingface_hub.hf_hub_download` with auto-resuming downloads into `./models/`.
- **Immediate Algorithmic Synthesis Fallback:** Zero-wait deterministic generator active immediately while models download.
- **Outreach Constraints:**
  - Length: Strictly under 45 words.
  - Natural, peer-to-peer conversational tone (no corporate jargon or agency buzzwords).
  - Concludes with a low-friction question (e.g. *"Open to seeing a 30-sec preview?"*).

---

## 💬 3. Native Windows WhatsApp Desktop & Asset Staging

- **No Headless Bots or Paid Meta APIs:** Keeps your WhatsApp account completely safe from automated bans.
- **1-Click Copy:** Copies the personalized message directly to the Windows clipboard via `pyperclip`.
- **Native Windows URI Scheme:** Triggers `whatsapp://send?phone=91{clean_mobile}` to launch the native Windows WhatsApp desktop app with the contact chat open.
- **1-Click Collateral Staging:** The **`📁 Asset Samples`** button launches the local portfolio folder (`./assets/pitch_samples/web_samples`, `app_samples`, or `creative_samples`) via `os.startfile()` so you can drag-and-drop sample designs directly into WhatsApp.

---

## 📊 4. Mini-CRM & Safety Discipline

- **SQLite Database (`epexio_leads.db`):** Tracks lead score, lead funnel track (`FRESH` vs `AUTHORITY`), status (`Pending`, `Contacted`, `Interested`, `Follow-up`, `Not Interested`, `Invalid Number`), notes, and contacted timestamp.
- **Daily Outbound Quota Meter:** Visual counter tracking `Today's Contacted: X / 30` to keep daily outbound volume disciplined and safe from spam triggers.
- **Real-Time CRM Table:** Filter by status, funnel, service track, or text search, with inline notes updates.
- **Data Export:** Instant CSV export filtered by status or campaign track.

---

## 🎮 5. ASUS TUF Background Priority Guardrail

- **Zero-Stutter Multitasking:** All background crawlers and AI inference workers run at `psutil.BELOW_NORMAL_PRIORITY_CLASS` (using Windows API `0x00004000`), allowing you to game or work in the foreground without frame drops or lag.
- **Resource Constraints:** Playwright Chromium instances are constrained to a single worker with minimal memory flags (`--disable-dev-shm-usage`, `--renderer-process-limit=1`, `--js-flags=--max-old-space-size=256`).
- **CPU Thread Limiting:** AI inference is locked to `n_threads=4` to leave CPU cores free.

---

## 🧪 6. Automated Unit Tests

Run the full automated test suite anytime with:

```powershell
.\.venv\Scripts\python.exe -m unittest test_engine.py
```
*(All 6 test suites verify phone sanitizing, dual-track scoring, CRM lifecycles, AI synthesis constraints, and process priority guardrails).*
