export type PaymentLinkConfig = {
    url: string;
    isTestMode: boolean;
};

export const CARD_PRICE_DISPLAY = '$9.99';
export const SUPPORT_EMAIL = 'hello@orionaimedia.com';
export const ORDER_CUTOFF_LABEL = 'Thursday, December 24, 2026 at 12:00 PM PT (3:00 PM ET)';
export const CHRISTMAS_EVE_DELIVERY_LABEL = '4:00 PM PT (7:00 PM ET) on December 24';
export const ORDER_CUTOFF_UTC_MS = Date.parse('2026-12-24T20:00:00Z');

const SOURCE_RE = /[^a-z0-9_-]/g;

/**
 * Normalize an organic source tag (for example ig, yt, tiktok, direct).
 * Keeps zero-PII alphanumeric tokens only so logs and Stripe client_reference_id stay clean.
 */
export function sanitizeTrafficSource(raw: string | string[] | null | undefined): string {
    const value = Array.isArray(raw) ? raw[0] : raw;
    if (!value || typeof value !== 'string') return 'direct';
    const cleaned = value.trim().toLowerCase().replace(SOURCE_RE, '').slice(0, 24);
    return cleaned || 'direct';
}

/**
 * Validate the configured Stripe Payment Link fail-closed.
 * Only https://buy.stripe.com/... links are accepted.
 */
export function parseStripePaymentLink(raw: string | undefined | null): PaymentLinkConfig | null {
    if (!raw) return null;
    const trimmed = raw.trim();
    if (!trimmed) return null;
    try {
        const parsed = new URL(trimmed);
        if (parsed.protocol !== 'https:' || parsed.hostname !== 'buy.stripe.com') {
            return null;
        }
        if (parsed.pathname.length < 4) {
            return null;
        }
        return {
            url: parsed.toString(),
            isTestMode: parsed.pathname.startsWith('/test_')
        };
    } catch {
        return null;
    }
}

export function isOrderWindowClosed(nowMs: number = Date.now()): boolean {
    return nowMs >= ORDER_CUTOFF_UTC_MS;
}

export function buildStripeCheckoutRedirect(baseUrl: string, source: string): string {
    const parsed = parseStripePaymentLink(baseUrl);
    if (!parsed) {
        throw new Error('Invalid Stripe Payment Link');
    }
    const target = new URL(parsed.url);
    const safeSource = sanitizeTrafficSource(source);
    target.searchParams.set('client_reference_id', `xmas2026_${safeSource}`);
    return target.toString();
}
