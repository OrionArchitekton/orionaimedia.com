#!/usr/bin/env bash
# Closes Christmas 2026 card orders at the Stripe Payment Link layer and lists
# any completed or open checkout sessions for final reconciliation / late-order handling.
#
# Run at 2026-12-24 12:00 PM PT (20:00 UTC) against the active Payment Link ID
# (either via authed Stripe CLI or inside Stripe Dashboard Workbench Shell).
#
# Safety:
#   - Defaults to Stripe TEST MODE.
#   - Requires explicit --live-confirmed flag to pass --live.

set -euo pipefail

PLINK_ID=""
EXTRA_FLAGS=()
MODE="test"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --payment-link)
      PLINK_ID="$2"
      shift 2
      ;;
    --live-confirmed)
      MODE="live"
      EXTRA_FLAGS+=(--live)
      shift
      ;;
    *)
      echo "Unknown argument: $1" >&2
      echo "Usage: $0 --payment-link plink_... [--live-confirmed]" >&2
      exit 2
      ;;
  esac
done

if [[ -z "$PLINK_ID" || ! "$PLINK_ID" =~ ^plink_ ]]; then
  echo "Error: valid --payment-link plink_... ID is required." >&2
  exit 2
fi

echo "1) Deactivating Stripe Payment Link $PLINK_ID in ${MODE^^} mode..."
stripe payment_links update "$PLINK_ID" "${EXTRA_FLAGS[@]}" -d "active=false" \
  | python3 -c 'import sys,json; d=json.load(sys.stdin); print("id:", d["id"], "active:", d["active"], "livemode:", d["livemode"])'

echo "2) Listing checkout sessions for $PLINK_ID (reconcile paid + in-flight open sessions)..."
stripe checkout sessions list "${EXTRA_FLAGS[@]}" -d "payment_link=$PLINK_ID" -d "limit=100" \
  | python3 -c '
import sys, json, datetime
data = json.load(sys.stdin).get("data", [])
print(f"Total sessions returned: {len(data)}")
for s in data:
    ts = datetime.datetime.fromtimestamp(s["created"], tz=datetime.timezone.utc).isoformat()
    fields = {f["key"]: (f.get("text") or {}).get("value", "") for f in s.get("custom_fields", [])}
    print(json.dumps({
        "session_id": s["id"],
        "created_utc": ts,
        "status": s.get("status"),
        "payment_status": s.get("payment_status"),
        "amount_total_cents": s.get("amount_total"),
        "client_reference_id": s.get("client_reference_id"),
        "email": (s.get("customer_details") or {}).get("email"),
        "custom_fields": fields,
    }))
'
echo "Next: expire any lingering open sessions or fulfill/refund late paid sessions per runbook."
