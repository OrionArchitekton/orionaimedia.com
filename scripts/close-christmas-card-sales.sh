#!/usr/bin/env bash
# Closes Christmas 2026 card sales at the Stripe layer: deactivates the card's
# Payment Link and expires its open Checkout Sessions, then reads both back.
#
# This is the third path for the 2026-12-24 20:00 UTC close. The Stripe
# connector is the primary path and Dan's Stripe app is the backup (see
# docs/runbooks/christmas-card-experiment-2026.md, sections 4 and 5).
#
# Usage:
#   scripts/close-christmas-card-sales.sh \
#     --account acct_1UIz7aJkJR6ftNd6 \
#     --payment-link plink_1UnYWkJkJR6ftNd6vVLORqtj \
#     [--apply] [--deactivate-only] | [--preflight]
#
#   (no --apply)       dry run: verify, list every session, print the plan
#   --apply            deactivate the link, expire open sessions, read back
#   --deactivate-only  with or without --apply: leave open sessions alone
#                      (the cutoff deactivates at 12:00 PT and expires at 12:15)
#   --preflight        alone: prove the key can expire Checkout Sessions by
#                      asking Stripe to expire a made-up session id (nothing
#                      can change). Passes only for a secret key; a restricted
#                      key cannot be proven this way and fails closed (exit 3).
#
# Safety (fails closed on every check):
#   - Acts only on account acct_1UIz7aJkJR6ftNd6 and Payment Link
#     plink_1UnYWkJkJR6ftNd6vVLORqtj. Both flags are required and must match.
#   - Never uses the Stripe CLI or its stored profile. The only key source is
#     the OAM_CARD_STRIPE_KEY environment variable (a live secret or restricted
#     key). The key goes to curl on stdin, never on a command line, and is
#     never printed.
#   - Before anything else it asks Stripe which account the key belongs to
#     (GET /v1/account) and stops unless the answer is acct_1UIz7aJkJR6ftNd6.
#   - Dry run by default: prints what it would change and makes no writes.
#     Writes only with --apply, then reads everything back. --preflight sends
#     one expire request for a made-up session id, which cannot change anything.
#
# Exit codes: 0 done (or dry run printed); 2 refused before any request;
# 3 a Stripe read or check failed (nothing written unless an APPLY line was
# printed): switch to the connector or Dan's Stripe app and tell Dan;
# 4 a read back after a write failed. Link still active: switch the same way.
# Sessions still open: run --apply again (the connector and the app cannot
# expire a session); if one stays open after the retry, tell Dan.

# Tracing (bash -x) would print the key when it is expanded; keep it off.
set +x
set -euo pipefail

readonly EXPECTED_ACCOUNT="acct_1UIz7aJkJR6ftNd6"
readonly EXPECTED_LINK="plink_1UnYWkJkJR6ftNd6vVLORqtj"
readonly PROBE_SESSION="cs_live_preflight0"

usage() {
  echo "Usage: $0 --account $EXPECTED_ACCOUNT --payment-link $EXPECTED_LINK [--apply] [--deactivate-only] | [--preflight]" >&2
}

refuse() {
  echo "REFUSED: $*" >&2
  exit 2
}

ACCOUNT=""
PLINK_ID=""
APPLY=0
DEACTIVATE_ONLY=0
PREFLIGHT=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --account)
      [[ $# -ge 2 ]] || { usage; refuse "--account needs a value."; }
      ACCOUNT="$2"
      shift 2
      ;;
    --payment-link)
      [[ $# -ge 2 ]] || { usage; refuse "--payment-link needs a value."; }
      PLINK_ID="$2"
      shift 2
      ;;
    --apply)
      APPLY=1
      shift
      ;;
    --deactivate-only)
      DEACTIVATE_ONLY=1
      shift
      ;;
    --preflight)
      PREFLIGHT=1
      shift
      ;;
    *)
      usage
      refuse "unknown argument. The value given is not shown."
      ;;
  esac
done

if [[ "$ACCOUNT" != "$EXPECTED_ACCOUNT" ]]; then
  refuse "--account must be $EXPECTED_ACCOUNT. The value given is not shown."
fi
if [[ "$PLINK_ID" != "$EXPECTED_LINK" ]]; then
  refuse "--payment-link must be $EXPECTED_LINK. The value given is not shown."
fi
if [[ "$PREFLIGHT" == "1" && ( "$APPLY" == "1" || "$DEACTIVATE_ONLY" == "1" ) ]]; then
  refuse "--preflight runs alone; it cannot be combined with --apply or --deactivate-only."
fi

# The one key source. STRIPE_API_KEY and the Stripe CLI profile are ignored on
# purpose: on astraeus-01 the CLI profile points at a different account.
if [[ -z "${OAM_CARD_STRIPE_KEY:-}" ]]; then
  refuse "set OAM_CARD_STRIPE_KEY to a live key for $EXPECTED_ACCOUNT (read it with 'read -rs'; never paste it into a command). STRIPE_API_KEY and the Stripe CLI profile are not used."
fi
if [[ ! "$OAM_CARD_STRIPE_KEY" =~ ^(sk|rk)_live_[A-Za-z0-9]+$ ]]; then
  refuse "OAM_CARD_STRIPE_KEY is not a live secret (sk_live_) or restricted (rk_live_) key. Value not shown."
fi
# Keep the key in a shell variable only, so curl, python3 and mktemp do not
# inherit it in their environments. printf is a builtin, so the key reaches
# curl through the pipe on stdin and nowhere else.
# unset first drops any inherited export of the same name; set +a stops
# allexport from re-exporting it.
set +a
unset _CARD_CLOSE_KEY
_CARD_CLOSE_KEY="$OAM_CARD_STRIPE_KEY"
unset OAM_CARD_STRIPE_KEY

RESP_BODY="$(mktemp)"
trap 'rm -f "$RESP_BODY"' EXIT
HTTP_STATUS=""

# stripe_request METHOD PATH [FORM_DATA]
# Calls https://api.stripe.com with the key passed to curl on stdin (--config -),
# so it never appears in a process list. Sets HTTP_STATUS; the body is in RESP_BODY.
stripe_request() {
  local method="$1" path="$2" data="${3:-}"
  # -q must come first: it stops curl from reading ~/.curlrc.
  local args=(-q -sS --proto '=https' --max-time 30 -X "$method" -o "$RESP_BODY" -w '%{http_code}' --config -)
  if [[ -n "$data" ]]; then
    args+=(-d "$data")
  fi
  args+=("https://api.stripe.com${path}")
  : > "$RESP_BODY"
  HTTP_STATUS="$(printf 'header = "Authorization: Bearer %s"\n' "$_CARD_CLOSE_KEY" | curl "${args[@]}")" || HTTP_STATUS="000"
}

# Prints a one-line summary of a failed response. Any key-like token in
# Stripe's message is redacted before printing.
describe_error() {
  python3 - "$RESP_BODY" "$HTTP_STATUS" <<'PY'
import json, re, sys
path, status = sys.argv[1], sys.argv[2]
try:
    with open(path) as fh:
        err = (json.load(fh) or {}).get("error") or {}
except Exception:
    err = {}
msg = re.sub(r"\b([a-z]{2})_(live|test)_[A-Za-z0-9*]*", r"\1_\2_<redacted>", str(err.get("message", "")))
print(f"HTTP {status} {err.get('type', 'no_error_body')}/{err.get('code', '-')}: {msg[:300]}")
PY
}

# error_code: prints error.code of the last response ("" if none).
error_code() {
  python3 - "$RESP_BODY" <<'PY'
import json, sys
try:
    with open(sys.argv[1]) as fh:
        print(((json.load(fh) or {}).get("error") or {}).get("code") or "")
except Exception:
    print("")
PY
}

# json_get FIELD: prints a top-level field of the last response ("" if absent
# or unreadable). Booleans print as true/false.
json_get() {
  python3 - "$RESP_BODY" "$1" <<'PY'
import json, sys
try:
    with open(sys.argv[1]) as fh:
        value = json.load(fh).get(sys.argv[2])
except Exception:
    value = None
if isinstance(value, bool):
    print("true" if value else "false")
elif value is not None:
    print(value)
PY
}

# 1. Which account does this key belong to? Nothing else runs until Stripe says
#    acct_1UIz7aJkJR6ftNd6.
stripe_request GET /v1/account
if [[ "$HTTP_STATUS" != "200" ]]; then
  echo "STOPPED: could not confirm which account OAM_CARD_STRIPE_KEY belongs to ($(describe_error)). No changes made." >&2
  exit 3
fi
KEY_ACCOUNT="$(json_get id)"
if [[ "$KEY_ACCOUNT" != "$EXPECTED_ACCOUNT" ]]; then
  [[ "$KEY_ACCOUNT" =~ ^acct_[A-Za-z0-9]+$ ]] || KEY_ACCOUNT="<unrecognized>"
  echo "STOPPED: OAM_CARD_STRIPE_KEY belongs to account $KEY_ACCOUNT, not $EXPECTED_ACCOUNT. No changes made." >&2
  exit 3
fi
echo "Account check: Stripe says the key belongs to $EXPECTED_ACCOUNT."

# read_link [LABEL]: GET the card link and stop unless it is that link, in live
# mode. Sets LINK_ACTIVE to true or false.
LINK_ACTIVE=""
read_link() {
  local label="${1:-Payment link:}"
  stripe_request GET "/v1/payment_links/$EXPECTED_LINK"
  if [[ "$HTTP_STATUS" != "200" ]]; then
    echo "STOPPED: could not read $EXPECTED_LINK on $EXPECTED_ACCOUNT ($(describe_error))." >&2
    exit 3
  fi
  local link_id livemode
  link_id="$(json_get id)"
  livemode="$(json_get livemode)"
  LINK_ACTIVE="$(json_get active)"
  if [[ "$link_id" != "$EXPECTED_LINK" || "$livemode" != "true" || ! "$LINK_ACTIVE" =~ ^(true|false)$ ]]; then
    echo "STOPPED: Stripe did not return $EXPECTED_LINK with livemode=true and a true/false active flag." >&2
    exit 3
  fi
  echo "$label $EXPECTED_LINK active=$LINK_ACTIVE livemode=$livemode"
}

# require_link_inactive LABEL: read the link back after a write; exit 4 if it
# is still active.
require_link_inactive() {
  read_link "$1"
  if [[ "$LINK_ACTIVE" != "false" ]]; then
    echo "STOPPED: $EXPECTED_LINK is still active. Deactivate it now through the Stripe connector or Dan's Stripe app, and tell Dan." >&2
    exit 4
  fi
}

# scan_sessions STATUS PRINT_RECORDS
# Lists the link's Checkout Sessions (all statuses when STATUS is empty),
# following starting_after until has_more is false. Sets OPEN_IDS, COMPLETE_IDS,
# UNPAID_COMPLETE_IDS and SCAN_TOTAL. With PRINT_RECORDS=1 prints one JSON
# record per session for reconciliation.
OPEN_IDS=()
COMPLETE_IDS=()
UNPAID_COMPLETE_IDS=()
SCAN_TOTAL=0
scan_sessions() {
  local status_filter="$1" print_records="$2"
  local after="" page=0 parsed line cursor query
  OPEN_IDS=()
  COMPLETE_IDS=()
  UNPAID_COMPLETE_IDS=()
  SCAN_TOTAL=0
  while true; do
    page=$((page + 1))
    if (( page > 200 )); then
      echo "STOPPED: session listing ran past 200 pages." >&2
      exit 3
    fi
    query="payment_link=$EXPECTED_LINK&limit=100&expand%5B%5D=data.payment_intent"
    if [[ -n "$status_filter" ]]; then
      query+="&status=$status_filter"
    fi
    if [[ -n "$after" ]]; then
      query+="&starting_after=$after"
    fi
    stripe_request GET "/v1/checkout/sessions?$query"
    if [[ "$HTTP_STATUS" != "200" ]]; then
      echo "STOPPED: could not list Checkout Sessions for $EXPECTED_LINK ($(describe_error))." >&2
      exit 3
    fi
    parsed="$(python3 - "$RESP_BODY" "$EXPECTED_LINK" <<'PY'
import datetime, json, re, sys
path, link = sys.argv[1], sys.argv[2]
with open(path) as fh:
    payload = json.load(fh)
data = payload.get("data")
if not isinstance(data, list):
    sys.exit("session list has no data array")

def iso(ts):
    if ts is None:
        return None
    return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).isoformat()

for s in data:
    sid = s.get("id")
    if not isinstance(sid, str) or not re.fullmatch(r"cs_live_[A-Za-z0-9]+", sid):
        sys.exit("session with an unexpected id")
    if s.get("livemode") is not True or s.get("payment_link") != link:
        sys.exit(f"session {sid} is not a live session of {link}")
    if s.get("status") not in ("open", "complete", "expired"):
        sys.exit(f"session {sid} has an unknown status; check it by hand")
    pi = s.get("payment_intent")
    fields = {f.get("key"): (f.get("text") or {}).get("value", "") for f in s.get("custom_fields") or []}
    print("RECORD:" + json.dumps({
        "session_id": sid,
        "session_created_utc": iso(s.get("created")),
        "session_expires_utc": iso(s.get("expires_at")),
        "status": s.get("status"),
        "payment_status": s.get("payment_status"),
        "payment_intent_id": pi.get("id") if isinstance(pi, dict) else pi,
        "payment_intent_status": pi.get("status") if isinstance(pi, dict) else None,
        "payment_intent_created_utc": iso(pi.get("created")) if isinstance(pi, dict) else None,
        "amount_total_cents": s.get("amount_total"),
        "client_reference_id": s.get("client_reference_id"),
        "email": (s.get("customer_details") or {}).get("email"),
        "custom_fields": fields,
    }))
    if s.get("status") == "open":
        print("OPEN:" + sid)
    if s.get("status") == "complete":
        print("COMPLETE:" + sid)
        if s.get("payment_status") != "paid":
            print("UNPAID:" + sid)
has_more = payload.get("has_more")
if not isinstance(has_more, bool):
    sys.exit("session list has no has_more flag")
if has_more and not data:
    sys.exit("session list says has_more but returned no rows")
print("CURSOR:" + (data[-1]["id"] if has_more else ""))
PY
    )" || {
      echo "STOPPED: unexpected Checkout Session data from Stripe." >&2
      exit 3
    }
    cursor=""
    while IFS= read -r line; do
      case "$line" in
        RECORD:*)
          SCAN_TOTAL=$((SCAN_TOTAL + 1))
          if [[ "$print_records" == "1" ]]; then
            printf '%s\n' "${line#RECORD:}"
          fi
          ;;
        OPEN:*) OPEN_IDS+=("${line#OPEN:}") ;;
        COMPLETE:*) COMPLETE_IDS+=("${line#COMPLETE:}") ;;
        UNPAID:*) UNPAID_COMPLETE_IDS+=("${line#UNPAID:}") ;;
        CURSOR:*) cursor="${line#CURSOR:}" ;;
      esac
    done <<< "$parsed"
    if [[ -z "$cursor" ]]; then
      break
    fi
    if [[ "$cursor" == "$after" ]]; then
      echo "STOPPED: session listing did not advance past $cursor." >&2
      exit 3
    fi
    after="$cursor"
  done
}

# 2. The card link must exist on this account in live mode.
read_link

if [[ "$PREFLIGHT" == "1" ]]; then
  # Expiry permission probe. It asks Stripe to expire a made-up session id that
  # is far shorter than any real one, so no real session can match and nothing
  # changes. 404 resource_missing means the request reached the expire
  # endpoint on this account. For a secret key (every permission) that is
  # proof. For a restricted key it is not: Stripe does not document whether
  # the permission check runs before the lookup, so it fails closed.
  echo "PREFLIGHT: POST /v1/checkout/sessions/$PROBE_SESSION/expire (made-up id; no real session can match)"
  stripe_request POST "/v1/checkout/sessions/$PROBE_SESSION/expire"
  if [[ "$HTTP_STATUS" == "404" && "$(error_code)" == "resource_missing" ]]; then
    if [[ "$_CARD_CLOSE_KEY" == sk_live_* ]]; then
      echo "PREFLIGHT PASS: this secret key can expire Checkout Sessions on $EXPECTED_ACCOUNT. Nothing was changed."
      exit 0
    fi
    echo "PREFLIGHT NOT PROVEN: Stripe answered 404 resource_missing, but for a restricted key that does not prove Checkout Sessions write permission without touching a real session. Use a secret key for this preflight, or treat expiry through this key as unproven and tell Dan. Nothing was changed." >&2
    exit 3
  fi
  echo "PREFLIGHT FAIL: this key cannot be shown to expire Checkout Sessions ($(describe_error)). Do not rely on it for expiry; tell Dan. Nothing was changed." >&2
  exit 3
fi

if [[ "$APPLY" != "1" ]]; then
  # 3. Dry run: every session on the link, for reconciliation, then the plan.
  echo "Checkout Sessions on $EXPECTED_LINK (one JSON record each):"
  scan_sessions "" 1
  echo "Sessions: $SCAN_TOTAL total, ${#OPEN_IDS[@]} open, ${#COMPLETE_IDS[@]} complete (${#UNPAID_COMPLETE_IDS[@]} complete but not paid yet)."
  echo "Plan:"
  if [[ "$LINK_ACTIVE" == "true" ]]; then
    echo "  WOULD deactivate payment link $EXPECTED_LINK (active true -> false)"
  else
    echo "  payment link $EXPECTED_LINK is already inactive: no change"
  fi
  if [[ "$DEACTIVATE_ONLY" == "1" ]]; then
    echo "  ${#OPEN_IDS[@]} open sessions left open (--deactivate-only); expire them in a later run without it"
  else
    for sid in "${OPEN_IDS[@]}"; do
      echo "  WOULD expire open session $sid"
    done
    if (( ${#OPEN_IDS[@]} == 0 )); then
      echo "  no open sessions to expire"
    fi
  fi
  echo "DRY RUN: no changes made. Re-run with --apply to make the changes above."
  exit 0
fi

# 3. Apply. Deactivate before any session scan: a failing scan must not leave
#    the link active, and once it is inactive no new session can start, so the
#    open-session list below is final.
if [[ "$LINK_ACTIVE" == "true" ]]; then
  echo "APPLY: deactivating payment link $EXPECTED_LINK"
  stripe_request POST "/v1/payment_links/$EXPECTED_LINK" "active=false"
  if [[ "$HTTP_STATUS" != "200" ]]; then
    echo "ERROR: deactivation request failed ($(describe_error)). Reading the link back." >&2
  fi
else
  echo "APPLY: payment link $EXPECTED_LINK is already inactive: no change"
fi
require_link_inactive "Read back: payment link"

# 4. Open sessions, listed after deactivation.
scan_sessions open 0
if [[ "$DEACTIVATE_ONLY" == "1" ]]; then
  echo "Read back: ${#OPEN_IDS[@]} open sessions left open (--deactivate-only). Run again without --deactivate-only to expire them."
  echo "Done: $EXPECTED_LINK is inactive."
  exit 0
fi
for sid in "${OPEN_IDS[@]}"; do
  echo "APPLY: expiring open session $sid"
  stripe_request POST "/v1/checkout/sessions/$sid/expire"
  if [[ "$HTTP_STATUS" == "200" ]]; then
    echo "  $sid status=$(json_get status)"
  else
    echo "WARNING: could not expire $sid ($(describe_error)). The read back below decides." >&2
  fi
done

# 5. Read back. Sessions first, so the refreshed records (including any buyer
#    who paid during the expiry pass) are printed even if the final link read
#    then fails; then the link; then the open-session gate.
echo "Checkout Sessions on $EXPECTED_LINK after the changes (one JSON record each; reconcile from these):"
scan_sessions "" 1
echo "Read back: ${#OPEN_IDS[@]} open sessions remain."
STILL_OPEN=("${OPEN_IDS[@]}")
echo "Reconcile ${#COMPLETE_IDS[@]} complete session(s) in the order ledger (${#UNPAID_COMPLETE_IDS[@]} not paid yet: track each to paid or failed)."
for sid in "${UNPAID_COMPLETE_IDS[@]}"; do
  echo "  not paid yet: $sid"
done
for sid in "${STILL_OPEN[@]}"; do
  echo "STILL OPEN: $sid" >&2
done
require_link_inactive "Final read back: payment link"
if (( ${#STILL_OPEN[@]} > 0 )); then
  echo "STOPPED: open sessions remain. Re-run with --apply; if one stays open after a retry, tell Dan now." >&2
  exit 4
fi
echo "Done: $EXPECTED_LINK is inactive and no open sessions remain."
