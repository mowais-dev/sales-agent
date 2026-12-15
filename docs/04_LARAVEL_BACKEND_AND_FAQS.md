# 04 — Laravel Backend CMS, Database & Authoritative Catalog

- **Live Host:** `https://sales-agent.developers.ink`
- **Local Source Directory:** `laravel_app/`

---

## 1. API & Web Routes

### Edge-Agent API Routes (`laravel_app/routes/api.php` — prefixed `/api`)
| Endpoint | Controller | Description |
| :--- | :--- | :--- |
| `GET /api/bots/{bot_code}` | `ApiController@getBotConfig` | Fetches bot persona (`name`, `voice_persona`), campaign `script` (`company_name`, `greeting`, `pitch`, `system_prompt`, `tasks`), and merged `faqs` (`scripts.faqs` + non-duplicate rows from `knowledge_bases`). Automatically injects carrier-specific HQ address & `{flanker}` names and normalizes legacy `250GB`/`while brand preference` text. |
| `POST /api/bots/{bot_code}/heartbeat` | `ApiController@botHeartbeat` | Updates `status` (`online` / `on_call`), `last_heartbeat_at`, `current_call_uuid`, `live_lead_data`, `live_transcripts`. Clears live buffers when idle (`online`). |
| `GET /api/bots/{bot_code}/live` | `ApiController@getBotLiveState` | Live spectator JSON used by supervisor dashboard UI (bots with heartbeat > `20s` old report `offline`). |
| `POST /api/calls/transcript` | `ApiController@saveTranscript` | Archives `Call` + `CallTranscript` rows, increments bot call/lead counters, resets bot status to `online`, and runs `CallAuditService::auditCall($call)`. |
| `POST /api/callbacks` (also `POST /callbacks` without CSRF) | `ApiController@saveCallback` | Creates `Callback` record (`status='pending'`) and optionally posts rich MessageCard notification to `TEAMS_WEBHOOK_URL`. |
| `GET /api/callbacks/{callback}/transcript` | `CallbackController@transcript` | Retrieves full transcript linked via `call_id`, phone number, or 15-min timestamp window. |
| `POST /api/unanswered-questions` | `UnansweredQuestionController@storeApi` | Direct ingestion endpoint for unresolved customer questions. |
| `GET /api/agent/prompt`, `/api/prompt` | `ApiController@getPrompt` | Legacy single-campaign prompt fallback. |

### Web Control Room Routes (`laravel_app/routes/web.php`)
- **Auth Protected (`middleware('auth')`):**
  - `/` (`DashboardController@index`) — Live control room, KPI cards (total calls, leads, minutes, avg turns, avg latency), bot status grid, call search & transcript modal (`/calls/{call}`).
  - `/bots` (`BotController`) — Create/edit/delete bots with unique 6-digit `bot_code`.
  - `/scripts` (`ScriptController`) — Campaign scripts, tasks, and FAQ JSON editor.
  - `/callbacks` (`CallbackController`) — Callback CRM filterable by status (`pending`/`called`/`converted`/`cancelled`) & campaign, inline status/agent notes update, and CSV export (`/callbacks/export`).
  - `/unanswered-questions` (`UnansweredQuestionController`) — AI QA queue for gaps detected by `CallAuditService`, CSV export, batch audit, dismiss/reopen, and one-click **Convert to FAQ**.
- **Public Team Q&A Library (No Login Required):**
  - `/knowledge-base` (`KnowledgeBaseController`) — Open interface for team members (e.g., Abbas / Owais) to add, edit, search, and CSV-export Q&As. Rows added here automatically merge into `GET /api/bots/{bot_code}` (`ApiController.php` lines 71–102)!

---

## 2. Database Schema & Seeded Bots (`BotSystemSeeder.php`)

Key migrations:
- `2026_10_11_090503_create_ai_voice_system_tables.php` (`campaign_prompts`, `calls`, `call_transcripts`)
- `2026_10_11_205600_create_bots_and_scripts_tables.php` (`scripts`, `script_tasks`, `bots`, links `calls.bot_id` + `calls.lead_data`)
- `2026_10_15_201000_create_callbacks_table.php` (`callbacks`)
- `KnowledgeBase`, `UnansweredQuestion` tables (`audit_status`, `unanswered_count`, `audited_at` on `calls`)

### Seeded Bot Roster
| Bot Code | Agent | Campaign / Carrier | Voice Persona |
| :--- | :--- | :--- | :--- |
| **`720491`** | **Sarah** | **Rogers & Fido** | `cloned_sarah` *(Default)* |
| `842915` | Hina | Rogers & Fido | `cloned_hina` |
| `614205` | Warm Closer | Rogers & Fido | `cloned_female_warm` |
| `720492` | Sarah | Bell & Virgin | `cloned_sarah` |
| `842916` | Hina | Bell & Virgin | `cloned_hina` |
| `614206` | Warm Closer | Bell & Virgin | `cloned_female_warm` |
| `720493` | Sarah | Telus & Koodo | `cloned_sarah` |
| `842917` | Hina | Telus & Koodo | `cloned_hina` |
| `614207` | Warm Closer | Telus & Koodo | `cloned_female_warm` |

> **Critical DB Caveat (Discovered Dec 7, 2026):** Re-seeding `BotSystemSeeder` resets/syncs `scripts.faqs` (26 items), while separate team entries live in `knowledge_bases`. Also notice `BotSystemSeeder.php` still contains `250GB` in `campaign_prompts` / `pitch` text, while `call_instance_server.py` normalizes all `250 GB` -> `150 GB` and `2-3 business days` -> `3-4 working days` dynamically at call start (`build_system_prompt()`, lines 627–639) AND keeps Abbas's authoritative CSV rules hardcoded in the server prompt so they survive any DB reset.

---

## 3. Authoritative Offer, Device Models, Exact Colors & Pricing

Confirmed across client screenshots, Owais's spec updates, and Abbas's CSV (`Dec 7–9, 2026`):

### Plan & Pricing (`5G Plus Unlimited`)
- **Core Bundle:** `$50/month` total (`$30` phone financing + `$20` plan), **zero down payment** today, **`$0` activation fee**.
- **Rogers HQ Address (FAQ #11):** `333 Bloor Street East in Toronto, Ontario, M4W 1G9` *(pronounced `"M four W, one G nine"` by F5-TTS)*.
- **Included Plan Features:** **150 GB** 5G data across Canada, USA, North America, and Mexico (zero roaming fees), unlimited talk & text across North America, plus **1,000 international minutes** (India, China, UK, etc.).
- **Contract & Ownership:** `24` months (2 years). After 2 years the phone is 100% paid off and the monthly bill drops to `$20/month` (plan-only).
- **Storage Upgrades** *(only quote if specifically asked)*:
  - `256 GB` = `$30/mo` phone + `$20/mo` plan = **`$50/mo`** *(standard)*
  - `512 GB` = `$35/mo` phone + `$20/mo` plan = **`$55/mo`**
  - `1 TB` = `$40/mo` phone + `$20/mo` plan = **`$60/mo`**
- **Plan-Only Option** *(only if customer refuses a phone)*: **`$20/month`** for `5G Plus Unlimited` (no extra charges/hidden fees) → transfer directly to senior specialist.
- **Shipping & Delivery** *(only quote if asked)*: Free shipping, **`3 to 4 working days`** to doorstep; if unavailable, an authorized person (e.g., spouse) can sign or parcel goes to nearest courier for pickup.

### Official Device & Exact Color Catalog (Strict — Never Cross-Wire!)

| Brand | Exact Model | Official Colors ONLY | Strict Guardrail |
| :--- | :--- | :--- | :--- |
| **Apple** | **iPhone 18 Pro** | **Burgundy, Glacier, Silver, Black** | **NO** Cosmic Orange, Deep Blue, White, or Titanium |
| **Apple** | **iPhone 18 Pro Max** | **Burgundy, Glacier, Silver, Black** | **NO** Cosmic Orange, Deep Blue, White, or Titanium |
| **Apple** | **iPhone 17 Pro Max** | **Silver, Cosmic Orange, Deep Blue** | Only iPhone with Cosmic Orange or Deep Blue |
| **Samsung** | **Galaxy S26 Ultra** | **Cobalt Violet, Sky Blue, Black, White** | **NO** Titanium finishes on S26 Ultra |
| **Samsung** | **Galaxy S25 Ultra** | **Titanium Silver Blue, Titanium White Silver, Titanium Gray, Titanium Black** | Only Samsung with Titanium finishes |
| **Google** | **Pixel 11 Pro XL** | **Obsidian, Canyon, Olive, Fog** | Exact 4 colors only |
| **Google** | **Pixel 10 Pro XL** | **Moonstone, Jade, Porcelain, Obsidian** | Exact 4 colors only |

---

## 4. AI Call Audit Pipeline (`CallAuditService.php`)
- Triggered automatically when `POST /api/calls/transcript` saves a call (or manually from `/unanswered-questions`).
- Skips calls where the customer never spoke.
- Calls local vLLM (`VLLM_URL`) with a QA Auditor prompt asking for a JSON array of **genuinely unanswered** customer questions (explicitly ignoring objections, greetings, and device/color picks). Falls back to rule-based extraction if vLLM is unreachable.
- Deduplicates via `UnansweredQuestion::normalize()` and increments `asked_count` so supervisors see the highest-frequency FAQ gaps first.
