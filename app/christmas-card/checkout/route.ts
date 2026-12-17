import { NextRequest, NextResponse } from 'next/server';
import {
    buildStripeCheckoutRedirect,
    isOrderWindowClosed,
    parseStripePaymentLink,
    sanitizeTrafficSource
} from '@/lib/christmas-card';

export const dynamic = 'force-dynamic';

export async function GET(request: NextRequest) {
    const src = sanitizeTrafficSource(
        request.nextUrl.searchParams.get('src') ?? request.nextUrl.searchParams.get('utm_source')
    );

    if (isOrderWindowClosed()) {
        console.info(
            JSON.stringify({
                event: 'christmas_card_checkout_blocked_cutoff',
                src,
                ts: new Date().toISOString()
            })
        );
        return NextResponse.redirect(new URL('/christmas-card?status=closed', request.url), { status: 302 });
    }

    const config = parseStripePaymentLink(process.env.STRIPE_CHRISTMAS_CARD_PAYMENT_LINK);
    if (!config) {
        console.warn(
            JSON.stringify({
                event: 'christmas_card_checkout_unconfigured',
                src,
                ts: new Date().toISOString()
            })
        );
        return NextResponse.redirect(new URL('/christmas-card?status=unavailable', request.url), { status: 302 });
    }

    const destination = buildStripeCheckoutRedirect(config.url, src);

    // Minimal, zero-cookie, zero-PII checkout click log for Vercel runtime logs.
    console.info(
        JSON.stringify({
            event: 'christmas_card_checkout_click',
            src,
            mode: config.isTestMode ? 'test' : 'live',
            ts: new Date().toISOString()
        })
    );

    return NextResponse.redirect(destination, {
        status: 302,
        headers: {
            'Cache-Control': 'no-store'
        }
    });
}
