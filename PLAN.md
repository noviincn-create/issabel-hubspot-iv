# Issabel HubSpot IVR — Plan & Milestones

Smart voice-ordering IVR for Issabel 5.5 (Asterisk 18). The customer presses 1, speaks their order,
the order is analysed by `gpt-6-luna`, a Deal is created in HubSpot, a tracking code is read back to the customer
and the result is read back to the customer.

## Customer flow (kept deliberately simple)
1. Customer calls and presses **1**.
2. Prompt: "مشتری گرامی، لطفاً بعد از شنیدن صدای بوق، سفارش خود را توضیح دهید و در پایان کلید # را بزنید." (max 60 s)
3. Beep, record (ends on `#` or after 60 s).
4. "لطفاً منتظر بمانید" + hold music while processing.
5. STT (`gapgpt/whisper-1`) → analysis (`gpt-6-luna`, JSON output).
6. **Request unclear** → the customer hears only a short "request not clear, please explain again" prompt
   (one retry, then transfer to operator).
7. **Request clear** → HubSpot Deal created → tracking code generated → TTS:
   "سفارش شما با عنوان … در سیستم ثبت گردید. کد رهگیری شما: … تکرار می‌کنم: …" (code read digit by digit, twice)

## Architecture
Dialplan → Python AGI → { GapGPT STT, GapGPT LLM, HubSpot API (https://api2.novincn.ir, Cloudflare), GapGPT TTS } → playback

## Milestones
- [x] **M1** Repo skeleton, README, config template, flow docs
- [x] **M2** HubSpot client (create Deal via `POST /crm/objects/2026-09/0-3`), retry/timeout, tests
- [x] **M3** STT + LLM analysis (JSON: clear?, title, summary, items, amount), unclear-request handling, tests
- [x] **M4** TTS client + fixed prompts (8 kHz mono wav) + dynamic confirmation sentence
- [x] **M5** Tracking code (6 digits, stored on the Deal) read aloud digit by digit, twice — no SMS
- [x] **M6** AGI orchestration (menu, record, STT, analysis, Deal, read code) + Dialplan (`asterisk/extensions_custom.conf`)
- [x] **M7** Installer (`install.sh`, idempotent), `tools/list_pipelines.py`, end-to-end test, install guide + test-call checklist (`docs/INSTALL.md`)

## Runtime
Target: Python 3.6 (Issabel 5.5), standard library only.

## Security
- No API keys in code or git. Secrets live only in `/etc/issabel-hubspot-ivr/config.ini` (chmod 600).
- Rotate any key that was ever pasted in chat.
