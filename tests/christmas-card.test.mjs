import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import {
    ORDER_CUTOFF_UTC_MS,
    buildStripeCheckoutRedirect,
    isOrderWindowClosed,
    parseStripePaymentLink,
    sanitizeTrafficSource
} from '../lib/christmas-card.ts';

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

test('sanitizeTrafficSource enforces fixed allowlist and maps arbitrary handles/PII to direct', () => {
    assert.equal(sanitizeTrafficSource(undefined), 'direct');
    assert.equal(sanitizeTrafficSource(''), 'direct');
    assert.equal(sanitizeTrafficSource('IG'), 'ig');
    assert.equal(sanitizeTrafficSource('ig_story'), 'ig_story');
    assert.equal(sanitizeTrafficSource('YT'), 'yt');
    assert.equal(sanitizeTrafficSource('tiktok'), 'tiktok');
    assert.equal(sanitizeTrafficSource('@personal_handle'), 'direct');
    assert.equal(sanitizeTrafficSource('tiktok?foo=bar&x=<script>'), 'direct');
    assert.equal(sanitizeTrafficSource('a'.repeat(40)), 'direct');
});

test('parseStripePaymentLink enforces https://buy.stripe.com fail-closed', () => {
    assert.equal(parseStripePaymentLink(undefined), null);
    assert.equal(parseStripePaymentLink('https://evil.example/test_123'), null);
    assert.equal(parseStripePaymentLink('http://buy.stripe.com/test_abc123'), null);
    assert.equal(parseStripePaymentLink('javascript:alert(1)'), null);

    const testCfg = parseStripePaymentLink('https://buy.stripe.com/test_abc12345');
    assert.deepEqual(testCfg, {
        url: 'https://buy.stripe.com/test_abc12345',
        isTestMode: true
    });

    const liveCfg = parseStripePaymentLink('https://buy.stripe.com/liveABC12345');
    assert.deepEqual(liveCfg, {
        url: 'https://buy.stripe.com/liveABC12345',
        isTestMode: false
    });
});

test('buildStripeCheckoutRedirect appends allowlisted client_reference_id', () => {
    const out = buildStripeCheckoutRedirect('https://buy.stripe.com/test_abc12345', 'IG');
    assert.equal(out, 'https://buy.stripe.com/test_abc12345?client_reference_id=xmas2026_ig');
    const fallback = buildStripeCheckoutRedirect('https://buy.stripe.com/test_abc12345', 'unknown_handle');
    assert.equal(fallback, 'https://buy.stripe.com/test_abc12345?client_reference_id=xmas2026_direct');
    assert.throws(() => buildStripeCheckoutRedirect('https://not-stripe.example/pay', 'ig'));
});

test('order window closes at Dec 24 2026 noon PT', () => {
    assert.equal(isOrderWindowClosed(ORDER_CUTOFF_UTC_MS - 1000), false);
    assert.equal(isOrderWindowClosed(ORDER_CUTOFF_UTC_MS), true);
});

test('christmas-card self-hosted media assets exist and page avoids forms/trackers/long-dashes/private names', async () => {
    for (const rel of [
        'public/christmas-card/jingle-bells-sample.mp4',
        'public/christmas-card/video-poster.jpg',
        'public/christmas-card/maya-theo-keepsake.jpg',
        'public/christmas-card/og-christmas-card.png'
    ]) {
        assert(existsSync(path.join(REPO_ROOT, rel)), `missing asset: ${rel}`);
    }
    assert(!existsSync(path.join(REPO_ROOT, 'public/christmas-card/niko-kyrie-keepsake.jpg')), 'private family sample must not remain in public/');

    for (const srcFile of [
        'app/christmas-card/page.tsx',
        'app/christmas-card/thanks/page.tsx',
        'app/christmas-card/checkout/route.ts',
        'components/SampleFilmPlayer.tsx',
        'lib/christmas-card.ts'
    ]) {
        const text = await readFile(path.join(REPO_ROOT, srcFile), 'utf8');
        assert(!/[\u2013\u2014\u2015]/.test(text), `${srcFile} contains a long dash`);
        assert(!text.includes('<form'), `${srcFile} must not include a <form> element`);
        assert(!text.includes('<input'), `${srcFile} must not include an <input> element`);
        assert(!text.includes('From $'), `${srcFile} contains retired copy "From $"`);
        assert(!/Niko|Kyrie/i.test(text), `${srcFile} must use fictional sample names`);
        assert(!/ready to send in minutes/i.test(text), `${srcFile} must not conflict with 12-hour delivery SLA`);
    }
});
