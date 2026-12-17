#!/usr/bin/env bash
# Creates the $9.99 Personalized Jingle Bells Village Christmas Card product,
# price, and Stripe Payment Link via Stripe CLI (or Stripe Workbench Shell).
#
# Safety:
#   - Defaults to Stripe TEST MODE.
#   - Requires explicit --live-confirmed flag to pass --live to Stripe CLI.
#   - Never prints or logs secret API keys.

set -euo pipefail

MODE="test"
REDIRECT_URL=""
EXTRA_FLAGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --live-confirmed)
      MODE="live"
      EXTRA_FLAGS+=(--live)
      shift
      ;;
    --redirect-url)
      REDIRECT_URL="$2"
      shift 2
      ;;
    *)
      echo "Unknown argument: $1" >&2
      echo "Usage: $0 [--live-confirmed] [--redirect-url https://www.orionaimedia.com/christmas-card/thanks]" >&2
      exit 2
      ;;
  esac
done

echo "Creating product in Stripe ${MODE^^} mode..."
PROD_ID=$(stripe products create "${EXTRA_FLAGS[@]}" \
  -d "name=Personalized Jingle Bells Village Christmas Card (HD Video)" \
  -d "description=A 39-second 1080p60 animated musical Christmas keepsake customized with your recipient names, personal message, and sender signature. Delivered by email within 12 hours." \
  -d "metadata[experiment]=oam-christmas-card-2026" \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["id"])')

echo "Created product: $PROD_ID"

PRICE_ID=$(stripe prices create "${EXTRA_FLAGS[@]}" \
  -d "product=$PROD_ID" \
  -d "unit_amount=999" \
  -d "currency=usd" \
  -d "metadata[experiment]=oam-christmas-card-2026" \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["id"])')

echo "Created $9.99 USD one-time price: $PRICE_ID"

AFTER_ARGS=()
if [[ -n "$REDIRECT_URL" ]]; then
  AFTER_ARGS+=(
    -d "after_completion[type]=redirect"
    -d "after_completion[redirect][url]=$REDIRECT_URL"
  )
else
  AFTER_ARGS+=(
    -d "after_completion[type]=hosted_confirmation"
    -d "after_completion[hosted_confirmation][custom_message]=Thank you! Your personalized Jingle Bells Village HD Christmas card is in production and will arrive at your email within 12 hours (Dec 24 noon PT cutoff arrives by 4 PM PT). Support: hello@orionaimedia.com"
  )
fi

PL_JSON=$(stripe payment_links create "${EXTRA_FLAGS[@]}" \
  -d "line_items[0][price]=$PRICE_ID" \
  -d "line_items[0][quantity]=1" \
  -d "custom_fields[0][key]=recipient_names" \
  -d "custom_fields[0][label][type]=custom" \
  -d "custom_fields[0][label][custom]=Recipient name(s) (e.g. Niko and Kyrie)" \
  -d "custom_fields[0][type]=text" \
  -d "custom_fields[0][text][maximum_length]=60" \
  -d "custom_fields[0][optional]=false" \
  -d "custom_fields[1][key]=sender_names" \
  -d "custom_fields[1][label][type]=custom" \
  -d "custom_fields[1][label][custom]=From (e.g. With love, Uncle Dan and Eli)" \
  -d "custom_fields[1][type]=text" \
  -d "custom_fields[1][text][maximum_length]=60" \
  -d "custom_fields[1][optional]=false" \
  -d "custom_fields[2][key]=personal_message" \
  -d "custom_fields[2][label][type]=custom" \
  -d "custom_fields[2][label][custom]=Short personal message (optional)" \
  -d "custom_fields[2][type]=text" \
  -d "custom_fields[2][text][maximum_length]=140" \
  -d "custom_fields[2][optional]=true" \
  "${AFTER_ARGS[@]}" \
  -d "metadata[experiment]=oam-christmas-card-2026")

echo "$PL_JSON" | python3 -c 'import sys,json; d=json.load(sys.stdin); print("Payment Link ID:", d["id"]); print("Payment Link URL:", d["url"])'
