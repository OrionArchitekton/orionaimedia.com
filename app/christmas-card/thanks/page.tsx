import type { Metadata } from 'next';
import Link from 'next/link';
import SiteFooter from '@/components/SiteFooter';
import { CHRISTMAS_EVE_DELIVERY_LABEL, ORDER_CUTOFF_LABEL, SUPPORT_EMAIL } from '@/lib/christmas-card';

export const metadata: Metadata = {
    title: 'Your Christmas Card Is In Production',
    description: 'Order confirmation and delivery details for your personalized Jingle Bells Village HD Christmas card.',
    robots: { index: false, follow: false }
};

export default function ChristmasCardThanksPage() {
    return (
        <main className="sky min-h-screen px-4 pb-12 pt-10 sm:px-8">
            <header className="mx-auto max-w-2xl text-center">
                <Link
                    href="/christmas-card"
                    className="inline-flex min-h-[44px] items-center gap-2 text-xs uppercase tracking-[0.22em] text-gold hover:text-gold-light"
                >
                    <img src="/crest.svg" alt="" width={28} height={28} />
                    <span>Orion Ascend Media</span>
                </Link>
            </header>

            <section className="portal mx-auto mt-8 max-w-2xl rounded-b-2xl rounded-t-[56px] border border-gold/40 px-6 py-10 text-center sm:px-10">
                <p className="text-xs font-semibold uppercase tracking-[0.28em] text-gold">Order Confirmed</p>
                <h1 className="wordmark mt-3 font-serif text-4xl font-semibold sm:text-5xl">
                    Your keepsake film is in production.
                </h1>
                <p className="mx-auto mt-4 max-w-xl text-base leading-relaxed text-cream">
                    Thank you for ordering a personalized Jingle Bells Village Christmas card. We are rendering your
                    1080p60 HD keepsake using the names and message you entered at Stripe Checkout.
                </p>

                <div className="mt-8 space-y-4 rounded-xl border border-gold/25 bg-[#09122B]/90 p-5 text-left text-sm leading-relaxed text-cream">
                    <div>
                        <h2 className="font-serif text-xl font-semibold text-gold-light">What happens next</h2>
                        <ul className="mt-2 space-y-2 text-[#D2C9AF]">
                            <li>
                                <strong className="text-cream">1. Delivery within 12 hours:</strong> Your email will
                                include both a private 1080p60 HD download link (active through January 31, 2027) and an
                                attached mobile-ready MP4 for instant sharing.
                            </li>
                            <li>
                                <strong className="text-cream">2. Christmas Eve cutoff:</strong> Orders placed before{' '}
                                {ORDER_CUTOFF_LABEL} are delivered by {CHRISTMAS_EVE_DELIVERY_LABEL}.
                            </li>
                            <li>
                                <strong className="text-cream">3. Billing descriptor:</strong> Orion Ascend Media is a
                                brand of Orion Apex Capital LLC; your receipt and card statement will display{' '}
                                <strong className="text-cream">ORION APEX CAPITAL</strong>.
                            </li>
                        </ul>
                    </div>

                    <div className="border-t border-gold/20 pt-4">
                        <h2 className="font-serif text-xl font-semibold text-gold-light">
                            Spotted a typo or need help?
                        </h2>
                        <p className="mt-1 text-[#D2C9AF]">
                            Email{' '}
                            <a
                                href={`mailto:${SUPPORT_EMAIL}?subject=Christmas%20Card%20Order%20Help`}
                                className="text-gold-light underline underline-offset-4 hover:text-cream"
                            >
                                {SUPPORT_EMAIL}
                            </a>{' '}
                            with the email address used at checkout. We fix typos free of charge and offer a full refund
                            if you are not delighted or if delivery misses our cutoff promise.
                        </p>
                    </div>
                </div>

                <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                    <Link
                        href="/christmas-card"
                        className="inline-flex min-h-[48px] items-center justify-center rounded-full bg-gold-light px-6 text-sm font-semibold text-midnight hover:bg-cream"
                    >
                        Create another Christmas card
                    </Link>
                    <Link
                        href="/"
                        className="inline-flex min-h-[48px] items-center justify-center rounded-full border border-gold/35 px-6 text-sm text-cream hover:border-gold-light hover:text-gold-light"
                    >
                        Explore Orion Ascend Media
                    </Link>
                </div>
            </section>

            <SiteFooter />
        </main>
    );
}
