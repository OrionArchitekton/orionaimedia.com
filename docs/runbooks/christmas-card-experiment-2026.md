---
verified: 2026-12-21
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
- **Paginated API check (follows `starting_after` across ALL pages until `has_more` is false):** list Checkout Sessions with `payment_link=plink_1UnYWkJkJR6ftNd6vVLORqtj` through the Stripe connector, or run the close script as a dry run (no `--apply`, so it writes nothing; key setup and paths in section 4):
  ```bash
  bash scripts/close-christmas-card-sales.sh --account acct_1UIz7aJkJR6ftNd6 --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj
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

### Stripe Access Paths (Updated 2026-12-21)

**Do not use the local Stripe CLI for this experiment.** On 2026-12-18 the stored Stripe CLI profile on astraeus-01 pointed at a different account whose live key expired 2026-10-26, so any `stripe ...` command (and the old version of `scripts/close-christmas-card-sales.sh`, which called the CLI) would act on the wrong account or fail. An exported `STRIPE_API_KEY` also overrides that profile. Do not print the CLI config (`stripe config --list` shows stored keys).

Every Stripe step in sections 4 and 5 runs on `acct_1UIz7aJkJR6ftNd6` against `plink_1UnYWkJkJR6ftNd6vVLORqtj`, through one of three paths, in this order:

1. **Stripe connector (primary).** The 2026-12-24 20:00 UTC close runs through the Stripe connector. Proven 2026-12-21: a metadata write (`close_test=2026-12-21`) on the live link went through on `acct_1UIz7aJkJR6ftNd6` and read back in a separate call (link still active, URL and $9.99 price unchanged). The connector can deactivate the link (`POST /v1/payment_links/plink_1UnYWkJkJR6ftNd6vVLORqtj`, `active=false`) and list sessions (`GET /v1/checkout/sessions?payment_link=plink_1UnYWkJkJR6ftNd6vVLORqtj&status=open`). It cannot expire sessions: it offers no such operation (checked 2026-12-21).
2. **Dan's Stripe app (backup).** Dan, signed in to `acct_1UIz7aJkJR6ftNd6` (not Bluevine `acct_1TK5P52KyBDV5EfY`), deactivates the link (`Payment links -> plink_1UnYWkJkJR6ftNd6vVLORqtj -> More options -> Deactivate`). Session expiry needs path 3.
3. **`scripts/close-christmas-card-sales.sh` (third path).** Never uses the Stripe CLI or `STRIPE_API_KEY`. It fails closed unless `--account acct_1UIz7aJkJR6ftNd6 --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj` are both given, reads its key only from `OAM_CARD_STRIPE_KEY`, and asks Stripe which account the key belongs to (`GET /v1/account`) before anything else. It is a dry run unless `--apply` is given, and after writing it reads the link and the open sessions back. The key is a live secret key, or a restricted key that can read the account and write Payment Links and Checkout Sessions, that Dan provides for this run; agents never create, store or print it.
   Dry run and expiry preflight (neither changes anything; safe at any time):
   ```bash
   read -rs OAM_CARD_STRIPE_KEY && export OAM_CARD_STRIPE_KEY   # paste the key; nothing is echoed
   bash scripts/close-christmas-card-sales.sh --account acct_1UIz7aJkJR6ftNd6 --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj
   bash scripts/close-christmas-card-sales.sh --account acct_1UIz7aJkJR6ftNd6 --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj --preflight
   unset OAM_CARD_STRIPE_KEY
   ```
   The write commands are not listed here on purpose. `--apply` writes at once with no confirmation, so each write command appears only in the step that says when to run it: `--apply --deactivate-only` at 12:00 PM PT (cutoff step 2), `--apply` at 12:15 PM PT (cutoff step 3), and in a rollback `--apply --deactivate-only` (section 5, step 1) then `--apply` (step 1a). Run each only at that time, with the key set the same way (`read -rs`, then `unset` after).

   Exit codes: `0` done; `2` refused before any request; `3` a Stripe read or check failed; `4` a read back after a write failed (link still active or sessions still open). On `3` before the link has read back inactive, or on `4` with the link still active, switch to path 1 or 2 at once and tell Dan. On `3` after the link has read back inactive, or on `4` with the link inactive and sessions still open, run `--apply` again (paths 1 and 2 cannot expire a session); if one stays open after the retry, tell Dan at once.

   **Which copy of the script.** Run path 3 only from a checkout of `main` that contains PR #19, and record its commit (`git rev-parse --short HEAD`) during the preflight. Do not use the older branch `codex/card-close-script-20261221` (PR #18): its script prints an unknown argument, which could be a key.

**Preflight (changes nothing; do it the day before).** Make no write until the scheduled cutoff or an authorized rollback.
1. Connector: read `plink_1UnYWkJkJR6ftNd6vVLORqtj` back and confirm `"livemode": true` and `"active": true`, then list `status=open` sessions for it. A successful read proves read access only; the 2026-12-21 metadata write is the write proof.
2. Dan's app: confirm it is signed in to `acct_1UIz7aJkJR6ftNd6` and shows the link.
3. Script (only if Dan provides a key): from a checkout of the reviewed branch (record its commit), the dry run prints `Account check: Stripe says the key belongs to acct_1UIz7aJkJR6ftNd6` and ends with `DRY RUN: no changes made`.
4. **Expiry capability (not yet proven on any path; the connector has none).** Result 2026-12-21: the Stripe connector offers no operation that expires a Checkout Session, so with the connector the rule is: list the open sessions, and refund anyone who pays after 12:30 PM PT. Dan accepted this for the 2026-12-24 close. Of the three paths only the script (path 3) has an expiry step, and it counts as proven only after `PREFLIGHT PASS`. Proving expiry on a real session would touch live data, so the script's preflight asks Stripe to expire a made-up session id, `cs_live_preflight0`. It is far shorter than any real session id, so no session can match and nothing changes.
   - Connector: not available, so there is nothing to probe on this path. Use the script preflight, or the fallback in the fail-closed rule.
   - Script: `--preflight` sends `POST /v1/checkout/sessions/cs_live_preflight0/expire`. With a secret key (`sk_live_`), which has every permission, `PREFLIGHT PASS` is proof. With a restricted key it exits `3` with `PREFLIGHT NOT PROVEN`, and on any other answer it exits `3` with `PREFLIGHT FAIL`.
   - **Fail-closed rule:** expiry counts as proven only by `PREFLIGHT PASS`. If nothing has passed by the end of 2026-12-23, tell Dan that day that no path is proven to expire open sessions at the cutoff, so he can provide a secret key for path 3 or accept the fallback: an open session stays payable until its own `expires_at` (up to 24 hours after it opened), and any payment that still arrives follows the 12:30 PM PT rule below (deliver up to 12:30, refund after it).

**At cutoff or rollback, in this order (any path).**
1. Deactivate the link, then read it back and confirm `"active": false`. During a rollback, start the web checkout stop (section 5, step 2) as soon as the deactivation call is sent: before the read back, before session cleanup, and before switching Stripe paths if one errors.
2. List `status=open` sessions for the link (`GET /v1/checkout/sessions?payment_link=plink_1UnYWkJkJR6ftNd6vVLORqtj&status=open`, follow `starting_after` while `has_more`; one `status` value per request) and expire each unpaid one at the time this section prescribes (`POST /v1/checkout/sessions/<id>/expire`).
3. After every expiry pass, list `status=complete` sessions (paginated) and reconcile any new payment right away, even while open sessions remain.
4. List `status=open` again and retry expiry for any still open, including after a timeout or unclear error. If one stays open after a retry, tell Dan at once and keep repeating steps 2 to 4. The Stripe shutdown is complete only when a full paginated scan returns zero open sessions. (`--apply` runs steps 2 to 4 once and exits `4` if any session is still open.) With the connector or Dan's app alone nothing can be expired: list the open sessions and record each `expires_at`. After the last one has passed, list `status=complete` sessions once more (all pages) and track every one with `payment_status: unpaid` to `paid` or `failed`. The shutdown is complete only after that scan, when every payment after 12:30 PM PT is refunded.

### Assigned Responsibilities (Confirm Before Live Launch)

| Responsibility | Primary Owner | Backup / Safeguard | Timing |
|---|---|---|---|
| Daily order fulfillment & customer support (`hello@orionaimedia.com`) | Dan (with OAM operator session running `personalize_christmas_card.py` in ~45s/order) | Dec 19-20 Astraeus hardware maint fallback: render on `hermes-01` or within 12-hr SLA post-reboot (never touches Atlas soak) | Dec 17-24, 2026 (within 12 hrs of purchase) |
| Christmas Eve fulfillment coverage (Dec 24) | Dan (confirmed morning sweeps at 8:00 AM PT, 10:30 AM PT, 12:00 PM PT; final delivery by 4:00 PM PT) | Immediate full Stripe refund + apology email if capacity exceeded | Thu Dec 24, 2026, 8:00 AM - 4:00 PM PT |
| Direct Stripe Payment Link deactivation (`active=false`) + late-session check | **OAM operator session via the Stripe connector (primary)**; Dan in his Stripe app is the backup; `scripts/close-christmas-card-sales.sh` with a Dan-provided key is the third path (see Stripe Access Paths above) | Automatic web cutoff on `/christmas-card` and `/checkout` at `2026-12-24T20:00:00Z` | Thu Dec 24, 2026 at 12:00 PM PT (20:00 UTC) |
| Private HD Drive link revocation (expiration cleanup) | **OAM operator session (with Dan Q1 closeout sign-off)** using logged `file_id` / `permission_id` rows in `EXPERIMENT-PACK.md` Section 4 | Verify owner-only permissions via `gdrive readonly permissions <FILE_ID>` | Sun Jan 31, 2027 |

### December 24 Noon PT Cutoff Steps

At **Thursday, December 24, 2026 at 12:00 PM PT (20:00 UTC)**:

1. **Web layer (automatic):** `/christmas-card` and `/christmas-card/checkout` automatically close at `ORDER_CUTOFF_UTC_MS = 2026-12-24T20:00:00Z`.
2. **Stripe layer (required so bookmarked or direct `buy.stripe.com` links cannot accept orders):**
   - Deactivate the live Payment Link through the Stripe connector (`POST /v1/payment_links/plink_1UnYWkJkJR6ftNd6vVLORqtj` with `active=false`) and read it back (`"active": false`). Backup: Dan in his Stripe app (`Checkout -> Payment links -> plink_1UnYWkJkJR6ftNd6vVLORqtj -> More options (...) -> Deactivate`). Third path:
     ```bash
     bash scripts/close-christmas-card-sales.sh --account acct_1UIz7aJkJR6ftNd6 --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj --apply --deactivate-only
     ```
   - Verify direct visit to `https://buy.stripe.com/bJecN64r76HE6GQ7H7gw004` shows Stripe's inactive/unavailable screen.
3. **Outstanding in-flight sessions, expiry race re-check & delayed/processing payments:**
   - Stripe Payment Link deactivation blocks *new* checkout sessions immediately, but a buyer who opened checkout at 11:55 AM PT may still submit payment on that open session for up to 24 hours unless expired.
   - List ALL pages of `status: open` and `status: complete` sessions for the link (connector, or the script's dry run, which also prints `payment_intent` timestamps).
   - For any `status: open` session still unpaid at 12:15 PM PT: the connector and Dan's app cannot expire it, so record its id prefix and `expires_at` and tell Dan. If it is paid later, the last rule of this list decides: up to 12:30 PM PT deliver if capacity permits, after that refund. Only the third path can expire it: `bash scripts/close-christmas-card-sales.sh --account acct_1UIz7aJkJR6ftNd6 --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj --apply` (expires every open session, then reads back).
   - **Mandatory post-expiry re-fetch (third path):** Immediately after expiry attempts (especially if any expire call errors because the buyer completed payment in the window between list and expire), list `status=open` and `status=complete` sessions again (paginated) and reconcile every newly `status: complete` session so no racing payment is missed. Follow steps 3 and 4 of "At cutoff or rollback" above until a full scan shows zero open sessions.
   - **Delayed / processing payments:** Even with immediate payment methods enabled, check for any session with `status: complete` and `payment_status: unpaid` (or `payment_intent_status: processing`). Dan tracks any such session until it reaches a terminal `paid` or `failed` state in Stripe Dashboard (`Payments`), fulfilling or issuing a 100% refund upon settlement.
   - For any paid session near the noon PT cutoff, check the exact charge settlement timestamp in Stripe Dashboard (`Payments`) before deciding: fulfill paid orders completed between **12:00 PM - 12:30 PM PT** before **4:00 PM PT** if capacity permits; issue an immediate **100% refund** in Stripe Dashboard (`Transactions -> Payment -> Refund`) and email the buyer from `hello@orionaimedia.com` for any late payment after feasible Christmas Eve fulfillment (after 12:30 PM PT).

---

## 5. Rollback Procedure (Fast Shutdown < 2 Minutes)

If a defect, pricing error, or fulfillment overload occurs at any point:

> **Stripe access (added 2026-12-18, updated 2026-12-21).** Do not use the local Stripe CLI: its stored profile on astraeus-01 points at a different account whose live key expired 2026-10-26. Use the paths and the order in section 4, "Stripe Access Paths": the Stripe connector first, Dan's Stripe app as backup, `scripts/close-christmas-card-sales.sh` third. Any error on one path switches you to the next at once.

> **Order (updated 2026-12-21).** The web checkout stop (step 2) needs no Stripe access, so it never waits for Stripe. With two people or sessions, run steps 1 and 2 at the same time. Alone: send the one deactivation call in step 1, then start step 2 at once, before the read back, before any session cleanup, and before switching Stripe paths if the first one errors. Then finish the read back and step 1a.

1. **Immediate payment stop (<15 seconds):** Send the deactivation through the Stripe connector (`POST /v1/payment_links/plink_1UnYWkJkJR6ftNd6vVLORqtj` with `active=false`) or in Dan's Stripe app (`More options -> Deactivate`), start step 2, then read the link back (`"active": false`). Third path, deactivation only. The script first checks the account and the link, then turns the link off, reads it back, and only then lists the open sessions. Start it in the background as shown and note the time. Start step 2 at once without waiting for the log, and watch the log in a second terminal WHILE step 2 runs (`tail -f ~/card-close.log`). The link is off only when it says `Read back: payment link plink_1UnYWkJkJR6ftNd6vVLORqtj active=false`; the script finishes by itself and ends with `Done: plink_1UnYWkJkJR6ftNd6vVLORqtj is inactive.` If the log shows `REFUSED`, `STOPPED` or `ERROR`, or has no such read back line 15 seconds after the script was started (counted from its start, not from the end of step 2), treat the link as still active and switch to the connector or Dan's app at once, also while step 2 is still running:
   ```bash
   bash scripts/close-christmas-card-sales.sh --account acct_1UIz7aJkJR6ftNd6 --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj --apply --deactivate-only > ~/card-close.log 2>&1 &
   ```
1a. **Expire open sessions & re-fetch (<2 minutes, after step 2 has started):** Through the connector, list `status=open` sessions for the link (paginated) and record each `expires_at`; it cannot expire them. With the third path, expire every unpaid one. Either way, **list `status=open` and `status=complete` again** to catch any racing completions, and track any `status: complete` + `payment_status: unpaid` sessions to terminal state before closing rollback. Third path (expires every open session, prints refreshed records, reads back; exit `4` means something is still open):
   ```bash
   bash scripts/close-christmas-card-sales.sh --account acct_1UIz7aJkJR6ftNd6 --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj --apply
   ```
2. **Immediate web checkout stop (<30 seconds; start it as soon as the step 1 deactivation call is sent):** Remove `STRIPE_CHRISTMAS_CARD_PAYMENT_LINK` from Vercel `oam-web` Production (`vercel env rm STRIPE_CHRISTMAS_CARD_PAYMENT_LINK production`) and redeploy, which switches `/christmas-card` cleanly to fail-closed `"Opening Soon"` / unavailable state.
3. **Full code rollback (<2 minutes):** Revert on `main`, newest first. The change that brought this version of the runbook and the close script (PR #19) edits files that the launch commit `801ee3f` (PR #16) added, so reverting `801ee3f` alone stops with conflicts before the push. This also removes this runbook and the script, so finish steps 1, 1a and 2 first and keep this page open:
   - Find the PR #19 commit on `main` (its title ends with `#19` or names it): `git log --oneline --first-parent -10`
   - PR #19 merged as one squash commit: `git revert --no-edit <pr19_squash_sha> && git revert --no-edit 801ee3f && git push origin main`
   - PR #19 merged as a two-parent merge commit: `git revert --no-edit -m 1 <pr19_merge_sha> && git revert --no-edit 801ee3f && git push origin main`
   - If a later commit touched the same files, revert that one first. On any conflict: `git revert --abort`; step 2 already keeps the sale closed, so tell Dan instead of forcing it.
   Verify `https://www.orionaimedia.com/christmas-card` returns `404` while `/` and `/privacy` remain `200`.
4. **Customer safety:** Fulfill or issue a 100% Stripe refund for every paid session returned by step 1a.
