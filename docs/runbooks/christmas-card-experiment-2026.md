---
verified: 2026-12-18
review_after: 2026-12-31
topics:
  - oam
  - christmas-card
  - stripe-payment-links
  - fulfillment
  - deployment-and-rollback
references:
  - app/christmas-card/page.tsx
  - app/christmas-card/checkout/route.ts
  - app/christmas-card/thanks/page.tsx
  - lib/christmas-card.ts
  - scripts/personalize_christmas_card.py
  - scripts/create-stripe-payment-link.sh
  - scripts/close-christmas-card-sales.sh
---

# OAM Christmas 2026 Card Experiment Runbook

Bounded seasonal monetization experiment for Orion Ascend Media (`www.orionaimedia.com/christmas-card`). Closes Thursday, December 24, 2026 at 12:00 PM PT (20:00 UTC). No automatic continuation.

---

## 1. Pre-Launch Checklist (Completed & Verified Live 2026-12-16)

Configured on `acct_1UIz7aJkJR6ftNd6` (Orion Apex Capital LLC, switcher org `Composio`; do **not** use Bluevine account `acct_1TK5P52KyBDV5EfY` which blocks Payment Links):

1. **Merchant Identity & Billing Alignment (Verified Live):**
   - Public business name: `Orion Apex Capital`
   - Statement descriptor: `ORION APEX CAPITAL`
   - Public support address: updated to `46 Shopping Plaza, Chagrin Falls, OH 44022 US` in `Settings -> Business -> Business details -> Public details`.
   - Stripe public support email: `dan.mercede@orionapexcapital.com` (OAM site/delivery support: `hello@orionaimedia.com`; both domains verified with live Google Workspace MX, SPF, DKIM, and DMARC).
   - `/christmas-card` and `/christmas-card/thanks` explicitly disclose `Orion Apex Capital LLC` and statement descriptor `ORION APEX CAPITAL`.
2. **Payment Notifications & Customer Receipts (Verified Enabled Live):**
   - **Merchant order alerts (ON):** `acct_1UIz7aJkJR6ftNd6 -> Settings -> Communication preferences -> Transactions and Balances -> Payment receipts -> Successful payment receipt` -> Email checked.
   - **Customer receipt emails (ON across OAC):** `acct_1UIz7aJkJR6ftNd6 -> Settings -> Business -> Customer emails -> Payments` -> **Successful payments** and **Refunds** enabled.
3. **Live `$9.99` Payment Link on `acct_1UIz7aJkJR6ftNd6` (Created & Verified Live):**
   - Live Payment Link ID: `plink_1UnYWkJkJR6ftNd6vVLORqtj`
   - Live Payment Link URL: `https://buy.stripe.com/bJecN64r76HE6GQ7H7gw004`
   - Immediate payment methods verified (cards / wallets; `scripts/create-stripe-payment-link.sh` also explicitly restricts new links to `payment_method_types[]=card`).
   - Sandbox reference link: `plink_1UnXZIJkJR6ftNd6cDDqCbXX` (`https://buy.stripe.com/test_9B6cN6aPv0jg2qAaTjgw000`).

---

## 2. Production Deployment Procedure

1. Set the Vercel **Production** environment variable on project `oam-web` (DONE):
   ```bash
   vercel env add STRIPE_CHRISTMAS_CARD_PAYMENT_LINK production
   # Value: https://buy.stripe.com/bJecN64r76HE6GQ7H7gw004
   ```
   Confirm it starts with `https://buy.stripe.com/` and does **not** start with `https://buy.stripe.com/test_`.
2. Push branch `codex/christmas-card-experiment-20261216`, confirm GitHub Actions `npm test` and Python unit tests are green, and **squash-merge** PR #16 to `main` (auto-deploys `www.orionaimedia.com` with clean single-commit history containing only fictional sample assets).
3. **Post-Deploy Live Verification (`prove-deploy-is-live`):**
   - `curl -sS https://www.orionaimedia.com/christmas-card?src=launch_smoke` returns `200`, contains `Send a little Christmas magic.` and `Create your Christmas card`, and does **not** contain `TEST MODE PREVIEW`.
   - `curl -sSI https://www.orionaimedia.com/christmas-card/checkout?src=launch_smoke` returns `302` to `https://buy.stripe.com/bJecN64r76HE6GQ7H7gw004?client_reference_id=xmas2026_launch_smoke`.
   - `curl -sSI https://www.orionaimedia.com/christmas-card/jingle-bells-sample.mp4` returns `200` (`video/mp4`, `accept-ranges: bytes`).
   - Confirm `https://www.orionaimedia.com/` front door and `/privacy` remain unchanged (`200`).

---

## 3. Manual Order Reconciliation & Customer Delivery

### Reconciliation (Check Morning + Evening + On Every Payment Alert)
- **Dashboard UI:** `acct_1UIz7aJkJR6ftNd6 -> Checkout -> Payment links -> <live link> -> Payments and analytics -> Recent payments`. Click each payment to read customer email, `Recipient name(s)`, `From`, `Short personal message`, exact payment settlement timestamp, and `client_reference_id` (`xmas2026_<src>`).
- **Paginated CLI check (follows `starting_after` across ALL pages until `has_more` is false):**
  ```bash
  bash scripts/close-christmas-card-sales.sh --payment-link <LIVE_PLINK_ID> --list-only --live-confirmed
  ```
- Reconcile every `payment_status: paid` session into `/home/orion/work/oam-christmas-card-experiment/EXPERIMENT-PACK.md` Section 4 ledger (order ID, source, fulfillment seconds, Drive `file_id` + `permission_id`, delivery timestamp, gross/net USD).

### Rendering & Private Delivery (~3 Minutes Total per Order)
1. Save the buyer's Stripe custom fields to a private JSON file (never paste untrusted buyer text into double-quoted Bash arguments) and render BOTH the **1080p60 HD master** (~42 MB, `h264 High L4.2`, `yuv420p`, `AAC-LC 44.1kHz`, `+faststart`) and the **mobile forwarding MP4** (~4.4 MB, 540x960 @ 30fps, fits Gmail 25 MB & WhatsApp 16 MB limits):
   ```bash
   ORDER_ID="ord-20261217-001"
   ORDER_JSON="/home/orion/work/oam-christmas-card-experiment/orders/${ORDER_ID}.json"
   # Write ORDER_JSON using a JSON serializer or single-quoted heredoc (never double-quoted Bash args)
   cat <<'EOF' > "$ORDER_JSON"
   {
     "recipient": "Maya & Theo!",
     "sender": "With love, Aunt Clara & Sam ❤️",
     "message": "May your home glow with warmth, music, and Christmas wonder."
   }
   EOF
   python3 scripts/personalize_christmas_card.py \
     --from-json "$ORDER_JSON" \
     --output "/home/orion/work/oam-christmas-card-experiment/orders/${ORDER_ID}-hd1080p60.mp4" \
     --web-output "/home/orion/work/oam-christmas-card-experiment/orders/${ORDER_ID}-mobile.mp4" \
     --poster-output "/home/orion/work/oam-christmas-card-experiment/orders/${ORDER_ID}-qa.png"
   ```
2. Visually check `${ORDER_ID}-qa.png` for spelling, line wrap, tree-star clearance, and heart rendering.
   - **Unsupported glyph exception SOP:** `personalize_christmas_card.py` fails closed if a buyer submits a non-Latin script or rare extended-Latin glyph absent from Cormorant Garamond (for example `Ɛ` in `Ɛsi`). Do **not** guess, substitute silently, or drop characters: email the buyer from `hello@orionaimedia.com` within 12 hours offering either a confirmed Latin spelling to render or an immediate 100% Stripe refund.
3. Upload `${ORDER_ID}-hd1080p60.mp4` into Google Drive folder `OAM-Christmas-Card-2026-Orders` via `gdrive mutate upload`:
   - **Google-account buyer:** share privately (`gdrive mutate share <FILE_ID> --email <BUYER_EMAIL> --role reader --notify=false`).
   - **Non-Google buyer (iCloud, Yahoo, Outlook):** share via unlisted link (`gdrive mutate share <FILE_ID> --type anyone --role reader --allow-file-discovery=false`, disclosed before checkout as an unlisted link accessible to anyone holding the URL until revoked on January 31, 2027). Direct download link: `https://drive.google.com/uc?export=download&id=<FILE_ID>`; browser view link: `https://drive.google.com/file/d/<FILE_ID>/view`.
   - Record `<FILE_ID>` and `<PERMISSION_ID>` from `gdrive readonly permissions <FILE_ID> --json` in the order ledger.
4. Send delivery email from Gmail Web selecting the verified `hello@orionaimedia.com` Send-As alias (live DKIM/SPF verified) containing:
   - The private HD download link (stating link remains active through **January 31, 2027**).
   - `${ORDER_ID}-mobile.mp4` (4.3 MB) attached directly so the buyer can save to Photos and text/AirDrop/WhatsApp immediately.
   - Free typo re-render & support line (`hello@orionaimedia.com`).
5. **Link Expiration / Revocation (2027-01-31):**
   - Personal Gmail Drive does not enforce native `expirationTime` timers, and moving a file to Trash does **not** revoke shared access until permanent deletion (~30 days later). On **2027-01-31**, explicitly revoke every non-owner permission via `gdrive mutate remove-permission <FILE_ID> <PERMISSION_ID>` for every order in the ledger, confirm `gdrive readonly permissions <FILE_ID>` shows owner-only, and verify an unauthenticated `curl -sI "https://drive.google.com/uc?export=download&id=<FILE_ID>"` redirects to Google sign-in / fails closed (no file download). Only after permission revocation is verified may the file optionally be trashed.

---

## 4. Operational Ownership, Christmas Eve Coverage & Cutoff Procedure

> **Stripe access check (added 2026-12-18; read-only, do it the day before).** `scripts/close-christmas-card-sales.sh` and every `stripe ...` command below use whatever key the CLI resolves: an exported `STRIPE_API_KEY` wins over the stored profile. On 2026-12-18 the stored profile on astraeus-01 pointed at a different account whose live key expired 2026-10-26. Do not print the config (it shows stored keys). The check makes no changes:
> 1. In the shell you will use, `unset STRIPE_API_KEY` unless you set it on purpose for `acct_1UIz7aJkJR6ftNd6`, then run `stripe payment_links retrieve plink_1UnYWkJkJR6ftNd6vVLORqtj --live` and confirm `"id": "plink_1UnYWkJkJR6ftNd6vVLORqtj"` and `"livemode": true`. A successful read proves read access only.
> 2. If it fails, the CLI is out for this procedure. Confirm the fallback instead: Dan (or a session he names) signed in to the Dashboard on `acct_1UIz7aJkJR6ftNd6` for deactivation, and a live API connection to that account (for example the Stripe connector) that can list Checkout Sessions by `payment_link`, for listing and expiring sessions.
> 3. Make no write until the scheduled cutoff or an authorized rollback.
>
> **At cutoff or rollback, in this order.** Use the CLI only if the check passed; any CLI error switches you to the fallback at once.
> 1. Deactivate the link (Dashboard `More options -> Deactivate`, or `POST /v1/payment_links/plink_1UnYWkJkJR6ftNd6vVLORqtj` with `active=false`), then read it back and confirm `"active": false`. During a rollback, start the web checkout stop (step 2 of section 5) right away; do not wait for session cleanup.
> 2. List `status=open` sessions for the link (`GET /v1/checkout/sessions?payment_link=plink_1UnYWkJkJR6ftNd6vVLORqtj&status=open`, follow `starting_after` while `has_more`; one `status` value per request) and expire each unpaid one at the time this section prescribes (`POST /v1/checkout/sessions/<id>/expire`).
> 3. After every expiry pass, list `status=complete` sessions (paginated) and reconcile any new payment right away, even while open sessions remain.
> 4. List `status=open` again and retry expiry for any still open, including after a timeout or unclear error. If one stays open after a retry, tell Dan at once and keep repeating steps 2 to 4. The Stripe shutdown is complete only when a full paginated scan returns zero open sessions.


### Assigned Responsibilities (Confirm Before Live Launch)

| Responsibility | Primary Owner | Backup / Safeguard | Timing |
|---|---|---|---|
| Daily order fulfillment & customer support (`hello@orionaimedia.com`) | Dan (with OAM operator session running `personalize_christmas_card.py` in ~45s/order) | Dec 19-20 Astraeus hardware maint fallback: render on `hermes-01` or within 12-hr SLA post-reboot (never touches Atlas soak) | Dec 17-24, 2026 (within 12 hrs of purchase) |
| Christmas Eve fulfillment coverage (Dec 24) | Dan (confirmed morning sweeps at 8:00 AM PT, 10:30 AM PT, 12:00 PM PT; final delivery by 4:00 PM PT) | Immediate full Stripe refund + apology email if capacity exceeded | Thu Dec 24, 2026, 8:00 AM - 4:00 PM PT |
| Direct Stripe Payment Link deactivation (`active=false`) + late-session check | **Dan (primary)** via Stripe Dashboard `More options -> Deactivate` (or authorizes OAM session to run `scripts/close-christmas-card-sales.sh`) | Automatic web cutoff on `/christmas-card` and `/checkout` at `2026-12-24T20:00:00Z` | Thu Dec 24, 2026 at 12:00 PM PT (20:00 UTC) |
| Private HD Drive link revocation (expiration cleanup) | **OAM operator session (with Dan Q1 closeout sign-off)** using logged `file_id` / `permission_id` rows in `EXPERIMENT-PACK.md` Section 4 | Verify owner-only permissions via `gdrive readonly permissions <FILE_ID>` | Sun Jan 31, 2027 |

### December 24 Noon PT Cutoff Steps

At **Thursday, December 24, 2026 at 12:00 PM PT (20:00 UTC)**:

1. **Web layer (automatic):** `/christmas-card` and `/christmas-card/checkout` automatically close at `ORDER_CUTOFF_UTC_MS = 2026-12-24T20:00:00Z`.
2. **Stripe layer (required so bookmarked or direct `buy.stripe.com` links cannot accept orders):**
   - Deactivate the live Payment Link directly in Stripe Dashboard (`Checkout -> Payment links -> plink_1UnYWkJkJR6ftNd6vVLORqtj -> More options (...) -> Deactivate`), **or** run:
     ```bash
     bash scripts/close-christmas-card-sales.sh --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj --live-confirmed
     ```
   - Verify direct visit to `https://buy.stripe.com/bJecN64r76HE6GQ7H7gw004` shows Stripe's inactive/unavailable screen.
3. **Outstanding in-flight sessions, expiry race re-check & delayed/processing payments:**
   - Stripe Payment Link deactivation blocks *new* checkout sessions immediately, but a buyer who opened checkout at 11:55 AM PT may still submit payment on that open session for up to 24 hours unless expired.
   - `bash scripts/close-christmas-card-sales.sh` paginates ALL pages of `status: open` and `status: complete` sessions with `payment_intent` timestamps.
   - For any `status: open` session still unpaid at 12:15 PM PT: attempt expiry (`stripe checkout sessions expire <cs_live_...> --live`).
   - **Mandatory post-expiry re-fetch:** Immediately after expiry attempts (especially if any expire call errors because the buyer completed payment in the window between list and expire), re-run:
     ```bash
     bash scripts/close-christmas-card-sales.sh --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj --list-only --live-confirmed
     ```
     and reconcile every newly `status: complete` session so no racing payment is missed.
   - **Delayed / processing payments:** Even with immediate payment methods enabled, check for any session with `status: complete` and `payment_status: unpaid` (or `payment_intent_status: processing`). Dan tracks any such session until it reaches a terminal `paid` or `failed` state in Stripe Dashboard (`Payments`), fulfilling or issuing a 100% refund upon settlement.
   - For any paid session near the noon PT cutoff, check the exact charge settlement timestamp in Stripe Dashboard (`Payments`) before deciding: fulfill paid orders completed between **12:00 PM - 12:30 PM PT** before **4:00 PM PT** if capacity permits; issue an immediate **100% refund** in Stripe Dashboard (`Transactions -> Payment -> Refund`) and email the buyer from `hello@orionaimedia.com` for any late payment after feasible Christmas Eve fulfillment (after 12:30 PM PT).

---

## 5. Rollback Procedure (Fast Shutdown < 2 Minutes)

> **Stripe access check (added 2026-12-18; read-only, do it the day before).** `scripts/close-christmas-card-sales.sh` and every `stripe ...` command below use whatever key the CLI resolves: an exported `STRIPE_API_KEY` wins over the stored profile. On 2026-12-18 the stored profile on astraeus-01 pointed at a different account whose live key expired 2026-10-26. Do not print the config (it shows stored keys). The check makes no changes:
> 1. In the shell you will use, `unset STRIPE_API_KEY` unless you set it on purpose for `acct_1UIz7aJkJR6ftNd6`, then run `stripe payment_links retrieve plink_1UnYWkJkJR6ftNd6vVLORqtj --live` and confirm `"id": "plink_1UnYWkJkJR6ftNd6vVLORqtj"` and `"livemode": true`. A successful read proves read access only.
> 2. If it fails, the CLI is out for this procedure. Confirm the fallback instead: Dan (or a session he names) signed in to the Dashboard on `acct_1UIz7aJkJR6ftNd6` for deactivation, and a live API connection to that account (for example the Stripe connector) that can list Checkout Sessions by `payment_link`, for listing and expiring sessions.
> 3. Make no write until the scheduled cutoff or an authorized rollback.
>
> **At cutoff or rollback, in this order.** Use the CLI only if the check passed; any CLI error switches you to the fallback at once.
> 1. Deactivate the link (Dashboard `More options -> Deactivate`, or `POST /v1/payment_links/plink_1UnYWkJkJR6ftNd6vVLORqtj` with `active=false`), then read it back and confirm `"active": false`. During a rollback, start the web checkout stop (step 2 of section 5) right away; do not wait for session cleanup.
> 2. List `status=open` sessions for the link (`GET /v1/checkout/sessions?payment_link=plink_1UnYWkJkJR6ftNd6vVLORqtj&status=open`, follow `starting_after` while `has_more`; one `status` value per request) and expire each unpaid one at the time this section prescribes (`POST /v1/checkout/sessions/<id>/expire`).
> 3. After every expiry pass, list `status=complete` sessions (paginated) and reconcile any new payment right away, even while open sessions remain.
> 4. List `status=open` again and retry expiry for any still open, including after a timeout or unclear error. If one stays open after a retry, tell Dan at once and keep repeating steps 2 to 4. The Stripe shutdown is complete only when a full paginated scan returns zero open sessions.


If a defect, pricing error, or fulfillment overload occurs at any point:

1. **Immediate payment stop (<15 seconds):** Deactivate the live Stripe Payment Link (`More options -> Deactivate` or `stripe payment_links update plink_1UnYWkJkJR6ftNd6vVLORqtj --live -d active=false`).
1a. **Expire open sessions & re-fetch (<2 minutes):** Paginate all sessions with `bash scripts/close-christmas-card-sales.sh --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj --list-only --live-confirmed`, expire every unpaid `status: open` session (`stripe checkout sessions expire <cs_live_...> --live`), **re-run `--list-only` after expiry** to catch any racing completions, and track any `status: complete` + `payment_status: unpaid` sessions to terminal state before closing rollback.
2. **Immediate web checkout stop (<30 seconds):** Remove `STRIPE_CHRISTMAS_CARD_PAYMENT_LINK` from Vercel `oam-web` Production (`vercel env rm STRIPE_CHRISTMAS_CARD_PAYMENT_LINK production`) and redeploy, which switches `/christmas-card` cleanly to fail-closed `"Opening Soon"` / unavailable state.
3. **Full code rollback (<2 minutes):** Revert the experiment commit on `main`:
   - For a squash-merged PR commit: `git revert <squash_sha> && git push origin main`
   - For a two-parent merge commit: `git revert -m 1 <merge_sha> && git push origin main`
   Verify `https://www.orionaimedia.com/christmas-card` returns `404` while `/` and `/privacy` remain `200`.
4. **Customer safety:** Fulfill or issue a 100% Stripe refund for every paid session returned by step 1a.
