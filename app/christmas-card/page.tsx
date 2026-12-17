import type { Metadata } from 'next';
import Link from 'next/link';
import SampleFilmPlayer from '@/components/SampleFilmPlayer';
import SiteFooter from '@/components/SiteFooter';
import {
    CARD_PRICE_DISPLAY,
    CHRISTMAS_EVE_DELIVERY_LABEL,
    ORDER_CUTOFF_LABEL,
    SUPPORT_EMAIL,
    isOrderWindowClosed,
    parseStripePaymentLink,
    sanitizeTrafficSource
} from '@/lib/christmas-card';

export const dynamic = 'force-dynamic';

const PAGE_TITLE = 'Send a Little Christmas Magic';
const PAGE_DESCRIPTION =
    'A miniature Christmas village comes to life to the sound of Jingle Bells, ending with a personal message from you to someone you love.';

export const metadata: Metadata = {
    title: PAGE_TITLE,
    description: PAGE_DESCRIPTION,
    alternates: { canonical: 'https://www.orionaimedia.com/christmas-card' },
    openGraph: {
        type: 'website',
        siteName: 'Orion Ascend Media',
        title: `${PAGE_TITLE} | Orion Ascend Media`,
        description: PAGE_DESCRIPTION,
        url: 'https://www.orionaimedia.com/christmas-card',
        images: [
            {
                url: '/christmas-card/og-christmas-card.png',
                width: 1200,
                height: 630,
                alt: 'Personalized Jingle Bells Village Christmas Card by Orion Ascend Media'
            }
        ]
    },
    twitter: {
        card: 'summary_large_image',
        title: `${PAGE_TITLE} | Orion Ascend Media`,
        description: PAGE_DESCRIPTION,
        images: ['/christmas-card/og-christmas-card.png']
    }
};

type PageProps = {
    searchParams?: Promise<{ src?: string | string[]; utm_source?: string | string[]; status?: string | string[] }>;
};

export default async function ChristmasCardPage({ searchParams }: PageProps) {
    const resolved = searchParams ? await searchParams : {};
    const src = sanitizeTrafficSource(resolved.src ?? resolved.utm_source);
    const statusParam = Array.isArray(resolved.status) ? resolved.status[0] : resolved.status;

    const paymentConfig = parseStripePaymentLink(process.env.STRIPE_CHRISTMAS_CARD_PAYMENT_LINK);
    const closed = isOrderWindowClosed() || statusParam === 'closed';
    const checkoutAvailable = !closed && paymentConfig !== null;
    const checkoutHref = `/christmas-card/checkout?src=${encodeURIComponent(src)}`;

    // Minimal, zero-cookie, zero-PII visit counter in Vercel hosting runtime logs.
    console.info(
        JSON.stringify({
            event: 'christmas_card_visit',
            src,
            mode: paymentConfig ? (paymentConfig.isTestMode ? 'test' : 'live') : 'unconfigured',
            ts: new Date().toISOString()
        })
    );

    return (
        <main className="sky min-h-screen px-4 pb-12 pt-5 sm:px-8 sm:pt-8">
            <header className="mx-auto flex max-w-5xl items-center justify-between gap-3 border-b border-gold/20 pb-3 sm:pb-4">
                <Link
                    href="/"
                    className="inline-flex min-h-[44px] items-center gap-2 text-xs uppercase tracking-[0.18em] text-gold hover:text-gold-light"
                >
                    <img src="/crest.svg" alt="" width={28} height={28} />
                    <span>Orion Ascend Media</span>
                </Link>
                <span className="shrink-0 rounded-full border border-gold/35 bg-[#09122B]/80 px-3 py-1 text-[11px] font-medium uppercase tracking-[0.16em] text-gold-light">
                    Christmas 2026
                </span>
            </header>

            {paymentConfig?.isTestMode && (
                <div
                    role="status"
                    className="mx-auto mt-3 max-w-5xl rounded-xl border border-gold/50 bg-[#09122B] px-3 py-2 text-center text-xs font-medium text-gold-light sm:mt-5 sm:px-4 sm:py-3"
                >
                    TEST MODE PREVIEW: Checkout uses Stripe Test Mode. No real charge will be made until live payments
                    are approved.
                </div>
            )}

            {statusParam === 'unavailable' && !closed && (
                <div
                    role="status"
                    className="mx-auto mt-4 max-w-5xl rounded-xl border border-gold/40 bg-[#09122B] px-4 py-3 text-center text-sm text-cream"
                >
                    Checkout is temporarily paused while we prepare the next release. Email{' '}
                    <a href={`mailto:${SUPPORT_EMAIL}`} className="text-gold-light underline underline-offset-4">
                        {SUPPORT_EMAIL}
                    </a>{' '}
                    if you would like one made.
                </div>
            )}

            {/* Hero: Mobile surfaces the film immediately under the headline; desktop uses asymmetric 2-col split */}
            <section className="mx-auto mt-5 grid max-w-5xl items-center gap-5 sm:mt-8 lg:grid-cols-[1.1fr_0.9fr] lg:gap-10">
                <div className="text-center lg:col-start-1 lg:row-start-1 lg:self-end lg:text-left">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.26em] text-gold">
                        Jingle Bells Village Edition
                    </p>
                    <h1 className="wordmark mt-2 font-serif text-3xl font-semibold leading-[1.08] sm:text-5xl lg:text-[54px]">
                        Send a little Christmas magic.
                    </h1>
                    <p className="mx-auto mt-3 max-w-xl text-sm leading-relaxed text-cream sm:mt-4 sm:text-base lg:mx-0">
                        A miniature Christmas village comes to life to the sound of Jingle Bells, ending with a personal
                        message from you to someone you love.
                    </p>
                </div>

                <div className="lg:col-start-2 lg:row-span-2 lg:row-start-1">
                    <SampleFilmPlayer
                        src="/christmas-card/jingle-bells-sample.mp4"
                        poster="/christmas-card/video-poster.jpg"
                    />
                </div>

                <div className="text-center lg:col-start-1 lg:row-start-2 lg:self-start lg:text-left">
                    <div className="flex flex-col items-center gap-3 sm:flex-row sm:justify-center lg:justify-start">
                        {checkoutAvailable ? (
                            <a
                                href={checkoutHref}
                                className="inline-flex min-h-[52px] w-full items-center justify-center rounded-full bg-gold-light px-7 text-base font-semibold text-midnight shadow-[0_12px_36px_rgba(253,215,139,0.22)] transition hover:bg-cream sm:w-auto"
                            >
                                Create your Christmas card · {CARD_PRICE_DISPLAY}
                            </a>
                        ) : (
                            <span className="inline-flex min-h-[52px] w-full items-center justify-center rounded-full border border-gold/35 bg-[#09122B] px-8 text-sm font-semibold text-gold-light sm:w-auto">
                                {closed ? 'Christmas 2026 Orders Closed' : 'Opening Soon'}
                            </span>
                        )}
                        <a
                            href="#keepsake-preview"
                            className="inline-flex min-h-[48px] items-center justify-center rounded-full border border-gold/35 px-6 text-sm font-medium text-cream hover:border-gold-light hover:text-gold-light"
                        >
                            See the ending card
                        </a>
                    </div>

                    <dl className="mt-6 grid grid-cols-3 gap-3 border-t border-gold/20 pt-4 text-left text-xs">
                        <div>
                            <dt className="uppercase tracking-[0.14em] text-gold">Format</dt>
                            <dd className="mt-1 font-medium text-cream">1080p60 HD + Mobile MP4</dd>
                        </div>
                        <div>
                            <dt className="uppercase tracking-[0.14em] text-gold">Delivery</dt>
                            <dd className="mt-1 font-medium text-cream">Email in 12 hrs</dd>
                        </div>
                        <div>
                            <dt className="uppercase tracking-[0.14em] text-gold">Order Cutoff</dt>
                            <dd className="mt-1 font-medium text-cream">Dec 24, Noon PT</dd>
                        </div>
                    </dl>
                    <p className="mt-3 text-xs leading-relaxed text-[#D2C9AF]">
                        Secure checkout via Stripe. Orion Ascend Media is a brand of Orion Apex Capital LLC; Stripe
                        Checkout and your card statement display{' '}
                        <strong className="text-cream">ORION APEX CAPITAL</strong>.
                    </p>
                </div>
            </section>

            {/* How It Works */}
            <section aria-labelledby="how-it-works-heading" className="mx-auto mt-14 max-w-5xl sm:mt-16">
                <div className="text-center">
                    <p className="text-xs font-semibold uppercase tracking-[0.28em] text-gold">Three Simple Steps</p>
                    <h2 id="how-it-works-heading" className="mt-2 font-serif text-3xl font-semibold text-gold-light sm:text-4xl">
                        How your keepsake is made
                    </h2>
                </div>

                <ol className="mt-8 grid gap-5 md:grid-cols-3">
                    <li className="portal rounded-2xl border border-gold/30 p-6">
                        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-gold">Step 1</p>
                        <h3 className="mt-2 font-serif text-2xl font-semibold text-gold-light">
                            Add your dedication at checkout
                        </h3>
                        <p className="mt-2 text-sm leading-relaxed text-[#D2C9AF]">
                            Enter the recipient name(s), your sender signature, and an optional short note directly on
                            Stripe Checkout. No account required.
                        </p>
                    </li>
                    <li className="portal rounded-2xl border border-gold/30 p-6">
                        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-gold">Step 2</p>
                        <h3 className="mt-2 font-serif text-2xl font-semibold text-gold-light">
                            We render your HD keepsake
                        </h3>
                        <p className="mt-2 text-sm leading-relaxed text-[#D2C9AF]">
                            Your message is typeset onto our gilded gold-on-midnight closing frame and mastered at full
                            1080p60 with our original physics-modeled chimes.
                        </p>
                    </li>
                    <li className="portal rounded-2xl border border-gold/30 p-6">
                        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-gold">Step 3</p>
                        <h3 className="mt-2 font-serif text-2xl font-semibold text-gold-light">
                            Delivered by email within 12 hours
                        </h3>
                        <p className="mt-2 text-sm leading-relaxed text-[#D2C9AF]">
                            You receive both a private 1080p60 HD download link and an attached mobile-ready MP4 ready
                            to drop straight into iMessage, WhatsApp, or AirDrop.
                        </p>
                    </li>
                </ol>
            </section>

            {/* Personalized Ending Card Showcase */}
            <section
                id="keepsake-preview"
                aria-labelledby="keepsake-preview-heading"
                className="mx-auto mt-14 grid max-w-5xl items-center gap-8 rounded-2xl border border-gold/30 bg-[#09122B]/85 p-6 sm:mt-16 sm:p-10 md:grid-cols-[0.82fr_1.18fr]"
            >
                <div className="mx-auto w-full max-w-[290px]">
                    <img
                        src="/christmas-card/maya-theo-keepsake.jpg"
                        alt="Example closing keepsake frame reading Merry Christmas, Maya and Theo, May your home glow with warmth, music, and Christmas wonder, With love, Aunt Clara and Sam"
                        width={720}
                        height={1280}
                        className="aspect-[9/16] w-full rounded-xl border border-gold/40 object-cover shadow-[0_20px_60px_rgba(5,10,31,0.75)]"
                    />
                </div>

                <div>
                    <p className="text-xs font-semibold uppercase tracking-[0.28em] text-gold">The Final Moment</p>
                    <h2 id="keepsake-preview-heading" className="mt-2 font-serif text-3xl font-semibold text-gold-light sm:text-4xl">
                        Custom calligraphy framed above the lit village tree
                    </h2>
                    <p className="mt-3 text-sm leading-relaxed text-cream">
                        After the final brass chime ignites the town square tree, the sky settles into deep midnight and
                        your personal dedication fades in cleanly above the glowing star.
                    </p>

                    <ul className="mt-5 space-y-2.5 text-sm text-[#D2C9AF]">
                        <li>
                            <strong className="text-cream">Recipient line:</strong> Up to 60 characters (for example,
                            &ldquo;Maya &amp; Theo!&rdquo; or &ldquo;Mom &amp; Dad&rdquo;)
                        </li>
                        <li>
                            <strong className="text-cream">Personal note (optional):</strong> Up to 140 characters,
                            elegantly centered and held on screen so it is easy to read
                        </li>
                        <li>
                            <strong className="text-cream">Sender signature:</strong> Up to 60 characters (supports a
                            delicate red heart glyph when you include &hearts;)
                        </li>
                        <li>
                            <strong className="text-cream">Supported characters:</strong> Standard English and common
                            Western European Latin letters (including accented letters like &eacute;, &ntilde;, &uuml;
                            and &hearts;). If a rare glyph is unsupported by our calligraphy font, we email you to
                            confirm spelling before rendering or refund 100%.
                        </li>
                        <li>
                            <strong className="text-cream">Original music &amp; art:</strong> 100% original procedural
                            3D village and synthesized public-domain Jingle Bells chimes
                        </li>
                    </ul>

                    {checkoutAvailable && (
                        <div className="mt-6">
                            <a
                                href={checkoutHref}
                                className="inline-flex min-h-[48px] items-center justify-center rounded-full bg-gold-light px-7 text-sm font-semibold text-midnight hover:bg-cream"
                            >
                                Create your Christmas card · {CARD_PRICE_DISPLAY}
                            </a>
                        </div>
                    )}
                </div>
            </section>

            {/* Delivery Cutoff, Guarantee & Support */}
            <section aria-labelledby="delivery-details-heading" className="mx-auto mt-14 max-w-5xl sm:mt-16">
                <div className="rounded-2xl border border-gold/25 bg-[#0B1633]/80 p-6 sm:p-8">
                    <h2 id="delivery-details-heading" className="font-serif text-3xl font-semibold text-gold-light">
                        Delivery, cutoff, and support
                    </h2>
                    <div className="mt-5 grid gap-6 text-sm leading-relaxed text-[#D2C9AF] md:grid-cols-2">
                        <div>
                            <h3 className="font-semibold text-cream">Fulfillment &amp; Christmas Eve cutoff</h3>
                            <p className="mt-1">
                                Every card is rendered individually to order and emailed within{' '}
                                <strong className="text-cream">12 hours</strong> with both an HD download link (private
                                to Google accounts, or an unlisted link accessible to anyone holding it for non-Google
                                emails, revoked January 31, 2027) and an attached mobile-ready MP4 for instant texting
                                or AirDrop. Orders close{' '}
                                <strong className="text-cream">{ORDER_CUTOFF_LABEL}</strong>; all orders placed before
                                cutoff are delivered by <strong className="text-cream">{CHRISTMAS_EVE_DELIVERY_LABEL}</strong>.
                            </p>
                        </div>
                        <div>
                            <h3 className="font-semibold text-cream">Billing identity, typo fix &amp; refund promise</h3>
                            <p className="mt-1">
                                Orion Ascend Media is operated by <strong className="text-cream">Orion Apex Capital LLC</strong>{' '}
                                (your statement reads <strong className="text-cream">ORION APEX CAPITAL</strong>). Need
                                a spelling tweak after checkout? Email{' '}
                                <a
                                    href={`mailto:${SUPPORT_EMAIL}?subject=Christmas%20Card%20Support`}
                                    className="text-gold-light underline underline-offset-4 hover:text-cream"
                                >
                                    {SUPPORT_EMAIL}
                                </a>{' '}
                                and we will re-render it free of charge. If you are not delighted or we miss our
                                delivery window, we refund 100%.
                            </p>
                        </div>
                        <div>
                            <h3 className="font-semibold text-cream">Privacy-first by default</h3>
                            <p className="mt-1">
                                This page sets zero tracking cookies and loads zero third-party scripts. Hosting runtime
                                logs record allowlisted campaign source tags to measure which channel led to a visit or
                                checkout click, and pass that campaign tag to Stripe Checkout. Stripe handles payment
                                and personalization details securely, and we use your email strictly to deliver your
                                video.
                            </p>
                        </div>
                        <div>
                            <h3 className="font-semibold text-cream">Questions or corporate inquiries</h3>
                            <p className="mt-1">
                                Looking for a branded team or client holiday keepsake? Write to{' '}
                                <a
                                    href={`mailto:${SUPPORT_EMAIL}?subject=Corporate%20Holiday%20Card%20Inquiry`}
                                    className="text-gold-light underline underline-offset-4 hover:text-cream"
                                >
                                    {SUPPORT_EMAIL}
                                </a>
                                .
                            </p>
                        </div>
                    </div>
                </div>
            </section>

            <SiteFooter />
        </main>
    );
}
