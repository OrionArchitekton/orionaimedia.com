#!/usr/bin/env bash
# Closes Christmas 2026 card orders at the Stripe Payment Link layer and paginates
# ALL checkout sessions (following starting_after until has_more is false) for
# complete reconciliation, open-session expiry, and late-payment refund decisions.
#
# Run at 2026-12-24 12:00 PM PT (20:00 UTC) against the active Payment Link ID.
# Pass --list-only to reconcile sessions without deactivating the Payment Link.
#
# Safety:
#   - Defaults to Stripe TEST MODE.
#   - Requires explicit --live-confirmed flag to pass --live.

set -euo pipefail

PLINK_ID=""
EXTRA_FLAGS=()
MODE="test"
LIST_ONLY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --payment-link)
      PLINK_ID="$2"
      shift 2
      ;;
    --list-only)
      LIST_ONLY=1
      shift
      ;;
    --live-confirmed)
      MODE="live"
      EXTRA_FLAGS+=(--live)
      shift
      ;;
    *)
      echo "Unknown argument: $1" >&2
      echo "Usage: $0 --payment-link plink_... [--list-only] [--live-confirmed]" >&2
      exit 2
      ;;
  esac
done

if [[ -z "$PLINK_ID" || ! "$PLINK_ID" =~ ^plink_ ]]; then
  echo "Error: valid --payment-link plink_... ID is required." >&2
  exit 2
fi

# Guard against STRIPE_API_KEY env var overriding requested test vs live mode
if [[ -n "${STRIPE_API_KEY:-}" ]]; then
  if [[ "$MODE" == "test" && ! "$STRIPE_API_KEY" =~ ^(sk|rk)_test_ ]]; then
    echo "Error: STRIPE_API_KEY conflicts with TEST mode. Unset STRIPE_API_KEY or pass --live-confirmed." >&2
    exit 2
  fi
  if [[ "$MODE" == "live" && ! "$STRIPE_API_KEY" =~ ^(sk|rk)_live_ ]]; then
    echo "Error: STRIPE_API_KEY conflicts with LIVE mode. Unset STRIPE_API_KEY or use a live key." >&2
    exit 2
  fi
fi

# Verify Payment Link exists in the exact requested livemode before any mutation
LINK_CHECK_JSON=$(stripe payment_links retrieve "$PLINK_ID" "${EXTRA_FLAGS[@]}")
printf '%s' "$LINK_CHECK_JSON" | python3 -c '
import sys, json
expected_live = (sys.argv[1] == "live")
d = json.load(sys.stdin)
actual_live = bool(d.get("livemode"))
link_id = d.get("id")
if actual_live != expected_live:
    sys.stderr.write(f"Error: Stripe returned livemode={actual_live} for {link_id}, expected {expected_live}.\n")
    sys.exit(2)
print("Verified Payment Link:", link_id, "active:", d.get("active"), "livemode:", actual_live)
' "$MODE"

if [[ "$LIST_ONLY" -eq 0 ]]; then
  echo "1) Deactivating Stripe Payment Link $PLINK_ID in ${MODE^^} mode..."
  stripe payment_links update "$PLINK_ID" "${EXTRA_FLAGS[@]}" -d "active=false" \
    | python3 -c 'import sys,json; d=json.load(sys.stdin); print("id:", d["id"], "active:", d["active"], "livemode:", d["livemode"])'
else
  echo "1) Skipping deactivation (--list-only reconciliation mode in ${MODE^^} mode)."
fi

echo "2) Paginating ALL checkout sessions for $PLINK_ID (expanding payment_intent for payment timestamps)..."
STARTING_AFTER=""
TOTAL_SESSIONS=0
PAGE=0

while true; do
  PAGE=$((PAGE + 1))
  LIST_ARGS=(
    checkout sessions list
    "${EXTRA_FLAGS[@]}"
    -d "payment_link=$PLINK_ID"
    -d "limit=100"
    -d "expand[]=data.payment_intent"
  )
  if [[ -n "$STARTING_AFTER" ]]; then
    LIST_ARGS+=(-d "starting_after=$STARTING_AFTER")
  fi

  PAGE_JSON=$(stripe "${LIST_ARGS[@]}")
  PARSED=$(printf '%s' "$PAGE_JSON" | python3 -c '
import sys, json, datetime
expected_live = (sys.argv[1] == "live")
payload = json.load(sys.stdin)
data = payload.get("data", [])
for s in data:
    sid = s.get("id")
    if bool(s.get("livemode")) != expected_live:
        sys.stderr.write(f"Error: session {sid} livemode mismatch.\n")
        sys.exit(2)
    def iso(ts):
        if ts is None:
            return None
        return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).isoformat()
    pi = s.get("payment_intent")
    pi_id = pi.get("id") if isinstance(pi, dict) else pi
    pi_created = iso(pi.get("created")) if isinstance(pi, dict) else None
    pi_status = pi.get("status") if isinstance(pi, dict) else None
    fields = {f["key"]: (f.get("text") or {}).get("value", "") for f in s.get("custom_fields", [])}
    print("RECORD:" + json.dumps({
        "session_id": s["id"],
        "session_created_utc": iso(s.get("created")),
        "session_expires_utc": iso(s.get("expires_at")),
        "status": s.get("status"),
        "payment_status": s.get("payment_status"),
        "payment_intent_id": pi_id,
        "payment_intent_status": pi_status,
        "payment_intent_created_utc": pi_created,
        "amount_total_cents": s.get("amount_total"),
        "client_reference_id": s.get("client_reference_id"),
        "email": (s.get("customer_details") or {}).get("email"),
        "custom_fields": fields,
    }))
cursor = data[-1]["id"] if (payload.get("has_more") and data) else ""
print("CURSOR:" + cursor)
' "$MODE")

  CURSOR=""
  while IFS= read -r line; do
    case "$line" in
      RECORD:*)
        printf '%s\n' "${line#RECORD:}"
        TOTAL_SESSIONS=$((TOTAL_SESSIONS + 1))
        ;;
      CURSOR:*)
        CURSOR="${line#CURSOR:}"
        ;;
    esac
  done <<< "$PARSED"

  if [[ -z "$CURSOR" ]]; then
    break
  fi
  STARTING_AFTER="$CURSOR"
done

echo "Reconciliation complete: $TOTAL_SESSIONS session(s) across $PAGE page(s)."
echo "Note: Expire any status=open sessions, then re-run --list-only to catch sessions that completed during expiry, and track any status=complete + payment_status=unpaid sessions until terminal settlement."
