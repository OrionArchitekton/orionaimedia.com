// Tests for scripts/close-christmas-card-sales.sh. Nothing here calls Stripe:
// `curl` and `stripe` on PATH are fakes (tests/fixtures/stripe-fake), and the
// key below is a short placeholder, not a credential.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { chmodSync, existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SCRIPT = path.join(REPO_ROOT, 'scripts/close-christmas-card-sales.sh');
const FAKE_CURL = path.join(REPO_ROOT, 'tests/fixtures/stripe-fake/fake-curl.mjs');

const ACCOUNT = 'acct_1UIz7aJkJR6ftNd6';
const LINK = 'plink_1UnYWkJkJR6ftNd6vVLORqtj';
const FAKE_KEY = 'sk_live_FAKE';
const PINNED_ARGS = ['--account', ACCOUNT, '--payment-link', LINK];

function session(id, status, extra = {}) {
    return {
        id,
        object: 'checkout.session',
        livemode: true,
        payment_link: LINK,
        status,
        payment_status: status === 'complete' ? 'paid' : 'unpaid',
        amount_total: 999,
        created: 1766600000,
        expires_at: 1766686400,
        custom_fields: [],
        ...extra
    };
}

function baseState(overrides = {}) {
    return {
        validKey: FAKE_KEY,
        account: { id: ACCOUNT, object: 'account' },
        link: { id: LINK, object: 'payment_link', active: true, livemode: true },
        sessions: [],
        ...overrides
    };
}

// Runs the script with fake `curl` and `stripe` first on PATH.
function run(args, { state = baseState(), env = {}, key = FAKE_KEY, bashArgs = [] } = {}) {
    const dir = mkdtempSync(path.join(tmpdir(), 'card-close-test-'));
    const bin = path.join(dir, 'bin');
    spawnSync('mkdir', ['-p', bin]);
    writeFileSync(path.join(bin, 'curl'), `#!/bin/sh\nexec node "${FAKE_CURL}" "$@"\n`);
    writeFileSync(path.join(bin, 'stripe'), `#!/bin/sh\necho "$@" >> "${dir}/stripe-cli.log"\nexit 0\n`);
    chmodSync(path.join(bin, 'curl'), 0o755);
    chmodSync(path.join(bin, 'stripe'), 0o755);
    const statePath = path.join(dir, 'state.json');
    const logPath = path.join(dir, 'calls.jsonl');
    writeFileSync(statePath, JSON.stringify(state));
    writeFileSync(logPath, '');

    const childEnv = {
        PATH: `${bin}:${process.env.PATH}`,
        HOME: dir,
        FAKE_STRIPE_STATE: statePath,
        FAKE_STRIPE_LOG: logPath,
        ...env
    };
    if (key !== null) {
        childEnv.OAM_CARD_STRIPE_KEY = key;
    }
    const result = spawnSync('bash', [...bashArgs, SCRIPT, ...args], { env: childEnv, encoding: 'utf8' });
    const calls = readFileSync(logPath, 'utf8')
        .split('\n')
        .filter(Boolean)
        .map((line) => JSON.parse(line));
    const stripeCliCalls = existsSync(path.join(dir, 'stripe-cli.log'))
        ? readFileSync(path.join(dir, 'stripe-cli.log'), 'utf8')
        : '';
    const finalState = JSON.parse(readFileSync(statePath, 'utf8'));
    rmSync(dir, { recursive: true, force: true });
    return {
        code: result.status,
        stdout: result.stdout,
        stderr: result.stderr,
        output: `${result.stdout}${result.stderr}`,
        calls,
        writes: calls.filter((c) => c.method === 'POST'),
        stripeCliCalls,
        finalState
    };
}

test('refuses before any request when --account is missing or is not the card account', () => {
    for (const args of [
        ['--payment-link', LINK],
        ['--account', 'acct_1TK5P52KyBDV5EfY', '--payment-link', LINK],
        ['--account', '', '--payment-link', LINK]
    ]) {
        const r = run(args);
        assert.equal(r.code, 2, `expected refusal for ${JSON.stringify(args)}:\n${r.output}`);
        assert.match(r.stderr, /acct_1UIz7aJkJR6ftNd6/);
        assert.equal(r.calls.length, 0);
        assert.equal(r.stripeCliCalls, '');
    }
});

test('refuses before any request when --payment-link is missing or is not the card link', () => {
    for (const args of [
        ['--account', ACCOUNT],
        ['--account', ACCOUNT, '--payment-link', 'plink_1UnXZIJkJR6ftNd6cDDqCbXX'],
        ['--account', ACCOUNT, '--payment-link', `${LINK}x`]
    ]) {
        const r = run(args);
        assert.equal(r.code, 2, `expected refusal for ${JSON.stringify(args)}:\n${r.output}`);
        assert.match(r.stderr, /plink_1UnYWkJkJR6ftNd6vVLORqtj/);
        assert.equal(r.calls.length, 0);
    }
});

test('refuses without an explicit OAM_CARD_STRIPE_KEY and never falls back to STRIPE_API_KEY or the CLI profile', () => {
    const r = run(PINNED_ARGS, { key: null, env: { STRIPE_API_KEY: 'sk_live_OTHER' } });
    assert.equal(r.code, 2, r.output);
    assert.match(r.stderr, /OAM_CARD_STRIPE_KEY/);
    assert.equal(r.calls.length, 0);
    assert.equal(r.stripeCliCalls, '');
    assert(!r.output.includes('sk_live_OTHER'));
});

test('refuses a key that is not a live secret or restricted key, without echoing it', () => {
    for (const key of ['', 'sk_test_FAKE', 'pk_live_FAKE', 'sk_live_', 'sk_live_FA"KE', 'sk_live_FAKE\nheader = "x: y"']) {
        const r = run(PINNED_ARGS, { key });
        assert.equal(r.code, 2, `expected refusal for key shape ${JSON.stringify(key)}:\n${r.output}`);
        assert.equal(r.calls.length, 0);
        if (key.length > 8) {
            assert(!r.output.includes(key), 'key value must not be printed');
        }
    }
});

test('asks Stripe which account the key belongs to first, sending the key on stdin only', () => {
    const r = run(PINNED_ARGS);
    assert(r.calls.length >= 1, r.output);
    assert.equal(r.calls[0].method, 'GET');
    assert.equal(r.calls[0].url, 'https://api.stripe.com/v1/account');
    for (const call of r.calls) {
        assert.equal(call.bearer, FAKE_KEY, 'key must reach curl via --config on stdin');
        assert(!call.argv.some((a) => a.includes(FAKE_KEY)), 'key must never be on a command line');
    }
    assert(!r.output.includes(FAKE_KEY), 'key must never be printed');
    assert.match(r.stdout, /acct_1UIz7aJkJR6ftNd6/);
});

test('stops with no writes when the key belongs to a different account', () => {
    const r = run(PINNED_ARGS.concat('--apply'), {
        state: baseState({ account: { id: 'acct_1TK5P52KyBDV5EfY', object: 'account' } })
    });
    assert.equal(r.code, 3, r.output);
    assert.match(r.stderr, /acct_1TK5P52KyBDV5EfY/);
    assert.equal(r.calls.length, 1, 'nothing after the account check');
    assert.equal(r.writes.length, 0);
});

test('stops with no writes when the account check fails (expired key, network), without printing the key', () => {
    const expired = run(PINNED_ARGS.concat('--apply'), { state: baseState({ validKey: 'sk_live_NEWER' }) });
    assert.equal(expired.code, 3, expired.output);
    assert.match(expired.stderr, /HTTP 401/);
    assert.match(expired.stderr, /api_key_expired/);
    assert(!expired.output.includes(FAKE_KEY), 'Stripe error text echoing the key must be redacted');
    assert.equal(expired.writes.length, 0);

    const offline = run(PINNED_ARGS.concat('--apply'), { state: baseState({ networkDown: true }) });
    assert.equal(offline.code, 3, offline.output);
    assert.equal(offline.writes.length, 0);
});

test('stops with no writes unless the card link reads back on that account in live mode', () => {
    const missing = run(PINNED_ARGS.concat('--apply'), {
        state: baseState({ link: { id: 'plink_other', object: 'payment_link', active: true, livemode: true } })
    });
    assert.equal(missing.code, 3, missing.output);
    assert.match(missing.stderr, /HTTP 404/);
    assert.equal(missing.writes.length, 0);

    const testMode = run(PINNED_ARGS.concat('--apply'), {
        state: baseState({ link: { id: LINK, object: 'payment_link', active: true, livemode: false } })
    });
    assert.equal(testMode.code, 3, testMode.output);
    assert.match(testMode.stderr, /livemode/);
    assert.equal(testMode.writes.length, 0);

    const ok = run(PINNED_ARGS);
    assert.equal(ok.calls[1].url, `https://api.stripe.com/v1/payment_links/${LINK}`);
    assert.match(ok.stdout, /plink_1UnYWkJkJR6ftNd6vVLORqtj active=true livemode=true/);
});

function busyState(overrides = {}) {
    return baseState({
        pageSize: 2,
        sessions: [
            session('cs_live_o1', 'open'),
            session('cs_live_c1', 'complete', { customer_details: { email: 'buyer@example.com' } }),
            session('cs_live_o2', 'open'),
            session('cs_live_e1', 'expired'),
            session('cs_live_o3', 'open')
        ],
        ...overrides
    });
}

test('dry run by default: pages through every session, prints the plan, and writes nothing', () => {
    const r = run(PINNED_ARGS, { state: busyState() });
    assert.equal(r.code, 0, r.output);
    assert.equal(r.writes.length, 0);
    const listCalls = r.calls.filter((c) => c.url.startsWith('https://api.stripe.com/v1/checkout/sessions?'));
    assert(listCalls.length >= 3, 'pagination must follow starting_after across pages');
    for (const id of ['cs_live_o1', 'cs_live_c1', 'cs_live_o2', 'cs_live_e1', 'cs_live_o3']) {
        assert(r.stdout.includes(`"session_id": "${id}"`), `missing record for ${id}`);
    }
    assert.match(r.stdout, /WOULD deactivate payment link plink_1UnYWkJkJR6ftNd6vVLORqtj \(active true -> false\)/);
    for (const id of ['cs_live_o1', 'cs_live_o2', 'cs_live_o3']) {
        assert.match(r.stdout, new RegExp(`WOULD expire open session ${id}`));
    }
    assert(!/WOULD expire open session cs_live_(c1|e1)/.test(r.stdout));
    assert.match(r.stdout, /DRY RUN: no changes made/);
    assert.equal(r.finalState.link.active, true);
});

test('--apply deactivates the link first, expires every open session, then reads both back', () => {
    const r = run(PINNED_ARGS.concat('--apply'), { state: busyState() });
    assert.equal(r.code, 0, r.output);
    assert.deepEqual(
        r.writes.map((c) => [c.url, c.data]),
        [
            [`https://api.stripe.com/v1/payment_links/${LINK}`, ['active=false']],
            ['https://api.stripe.com/v1/checkout/sessions/cs_live_o1/expire', []],
            ['https://api.stripe.com/v1/checkout/sessions/cs_live_o2/expire', []],
            ['https://api.stripe.com/v1/checkout/sessions/cs_live_o3/expire', []]
        ]
    );
    const lastWrite = r.calls.lastIndexOf(r.writes.at(-1));
    const after = r.calls.slice(lastWrite + 1);
    assert(after.some((c) => c.method === 'GET' && c.url === `https://api.stripe.com/v1/payment_links/${LINK}`), 'link read back after writes');
    assert(
        after.some((c) => c.method === 'GET' && c.url.startsWith('https://api.stripe.com/v1/checkout/sessions?')),
        'sessions re-listed after writes'
    );
    assert.match(r.stdout, /Read back: payment link plink_1UnYWkJkJR6ftNd6vVLORqtj active=false/);
    assert.match(r.stdout, /Read back: 0 open sessions remain/);
    assert.match(r.stdout, /Reconcile 1 complete session/);
    assert.equal(r.finalState.link.active, false);
    assert(r.finalState.sessions.every((s) => s.status !== 'open'));
});

test('--apply stops before expiring anything when the link does not read back inactive', () => {
    const r = run(PINNED_ARGS.concat('--apply'), { state: busyState({ deactivateIsIgnored: true }) });
    assert.equal(r.code, 4, r.output);
    assert.match(r.stderr, /still active/);
    assert.equal(r.writes.length, 1, 'only the deactivation attempt, no expiry');
});

test('--apply fails loudly when a session stays open after expiry, naming it', () => {
    const r = run(PINNED_ARGS.concat('--apply'), { state: busyState({ stickyOpen: ['cs_live_o2'] }) });
    assert.equal(r.code, 4, r.output);
    assert.match(r.stderr, /STILL OPEN: cs_live_o2/);
    assert.match(r.stderr, /tell Dan/);
    assert.match(r.stdout, /Read back: 1 open sessions remain/);
});

test('--apply treats a buyer who paid between list and expire as a sale to reconcile, not a failure', () => {
    const r = run(PINNED_ARGS.concat('--apply'), { state: busyState({ completeOnExpire: ['cs_live_o1'] }) });
    assert.equal(r.code, 0, r.output);
    assert.match(r.stderr, /could not expire cs_live_o1 \(HTTP 400/);
    assert.match(r.stdout, /Read back: 0 open sessions remain/);
    assert.match(r.stdout, /Reconcile 2 complete session/);
});

test('--deactivate-only deactivates and reads back but leaves open sessions for the later expiry pass', () => {
    const r = run(PINNED_ARGS.concat('--apply', '--deactivate-only'), { state: busyState() });
    assert.equal(r.code, 0, r.output);
    assert.deepEqual(r.writes.map((c) => c.url), [`https://api.stripe.com/v1/payment_links/${LINK}`]);
    assert.match(r.stdout, /Read back: payment link plink_1UnYWkJkJR6ftNd6vVLORqtj active=false/);
    assert.match(r.stdout, /3 open sessions left open \(--deactivate-only\)/);
    assert.equal(r.finalState.sessions.filter((s) => s.status === 'open').length, 3);

    const dry = run(PINNED_ARGS.concat('--deactivate-only'), { state: busyState() });
    assert.equal(dry.writes.length, 0);
    assert(!/WOULD expire/.test(dry.stdout), dry.stdout);
});

test('a re-run on an already inactive link skips the deactivation write (idempotent)', () => {
    const state = busyState();
    state.link.active = false;
    const r = run(PINNED_ARGS.concat('--apply'), { state });
    assert.equal(r.code, 0, r.output);
    assert.match(r.stdout, /already inactive: no change/);
    assert(r.writes.every((c) => c.url.endsWith('/expire')), JSON.stringify(r.writes.map((c) => c.url)));
    assert.equal(r.writes.length, 3);
});

test('the retired --live-confirmed / --list-only invocation is refused before any request', () => {
    const r = run(['--payment-link', LINK, '--list-only', '--live-confirmed']);
    assert.equal(r.code, 2, r.output);
    assert.equal(r.calls.length, 0);
    assert.equal(r.stripeCliCalls, '');
});

test('a full --apply run never calls the Stripe CLI and never puts the key on a command line or in output', () => {
    const r = run(PINNED_ARGS.concat('--apply'), {
        state: busyState(),
        env: { STRIPE_API_KEY: 'sk_live_OTHER' }
    });
    assert.equal(r.code, 0, r.output);
    assert.equal(r.stripeCliCalls, '');
    assert(r.calls.length > 5);
    for (const call of r.calls) {
        assert.equal(call.bearer, FAKE_KEY);
        assert(!call.argv.join(' ').includes('sk_live_'), 'no key on any curl command line');
    }
    assert(!r.output.includes(FAKE_KEY) && !r.output.includes('sk_live_OTHER'));
});

test('close script and its test files contain no long dashes', async () => {
    const { readFile } = await import('node:fs/promises');
    for (const rel of [
        'scripts/close-christmas-card-sales.sh',
        'tests/close-christmas-card-sales.test.mjs',
        'tests/fixtures/stripe-fake/fake-curl.mjs'
    ]) {
        const text = await readFile(path.join(REPO_ROOT, rel), 'utf8');
        assert(!/[\u2013\u2014\u2015]/.test(text), `${rel} contains a long dash`);
    }
});

test('curl ignores any ~/.curlrc (-q comes first) so local config cannot redirect the key', () => {
    const r = run(PINNED_ARGS);
    assert(r.calls.length > 0);
    for (const call of r.calls) {
        assert.equal(call.argv[0], '-q');
    }
});

test('a key pasted into --account or --payment-link by mistake is not echoed back', () => {
    for (const args of [
        ['--account', 'sk_live_PASTED', '--payment-link', LINK],
        ['--account', ACCOUNT, '--payment-link', 'sk_live_PASTED']
    ]) {
        const r = run(args);
        assert.equal(r.code, 2);
        assert(!r.output.includes('sk_live_PASTED'), r.output);
    }
});

test('a key passed as an extra or unknown argument is refused before any request and never printed', () => {
    for (const extra of [['sk_live_PASTED'], ['--api-key=sk_live_PASTED'], ['--apply', '--deactivate-only', 'sk_live_PASTED']]) {
        const r = run(PINNED_ARGS.concat(extra));
        assert.equal(r.code, 2, r.output);
        assert.equal(r.calls.length, 0);
        assert.match(r.output, /unknown argument/);
        assert(!r.output.includes('sk_live_PASTED'), r.output);
    }
});

test('a session page that claims more rows but gives no cursor, or omits has_more, stops the scan (exit 3)', () => {
    for (const body of [
        { object: 'list', data: [], has_more: true },
        { object: 'list', data: [session('cs_live_o1', 'open')] }
    ]) {
        const r = run(PINNED_ARGS, {
            state: busyState({ forcedResponses: { 'GET /v1/checkout/sessions': { status: 200, body } } })
        });
        assert.equal(r.code, 3, `expected exit 3 for ${JSON.stringify(body)}:\n${r.output}`);
        assert.match(r.stderr, /STOPPED/);
    }
});

test('running under bash -x (tracing) still never prints the key', () => {
    const r = run(PINNED_ARGS.concat('--apply'), { state: busyState(), bashArgs: ['-x'] });
    assert.equal(r.code, 0, r.output.slice(-2000));
    assert(!r.output.includes(FAKE_KEY), 'xtrace must be off before the key is touched');
});

test('--apply deactivates before any session scan, so a failing session list cannot leave the link active', () => {
    const listDown = {
        'GET /v1/checkout/sessions': { status: 503, body: { error: { type: 'api_error', message: 'unavailable' } } }
    };
    for (const extra of [['--apply', '--deactivate-only'], ['--apply']]) {
        const r = run(PINNED_ARGS.concat(extra), { state: busyState({ forcedResponses: listDown }) });
        assert.equal(r.code, 3, r.output);
        assert.equal(r.finalState.link.active, false, `link must be inactive after ${extra.join(' ')}`);
    }

    const ok = run(PINNED_ARGS.concat('--apply'), { state: busyState() });
    const firstList = ok.calls.findIndex((c) => c.url.startsWith('https://api.stripe.com/v1/checkout/sessions?'));
    const deactivate = ok.calls.findIndex((c) => c.method === 'POST' && c.url.endsWith(`/payment_links/${LINK}`));
    assert(deactivate >= 0 && deactivate < firstList, 'deactivation must come before the expiry snapshot');
});

test('after expiry, --apply prints refreshed records so a racing payment shows as paid for reconciliation', () => {
    const r = run(PINNED_ARGS.concat('--apply'), { state: busyState({ completeOnExpire: ['cs_live_o1'] }) });
    assert.equal(r.code, 0, r.output);
    const tail = r.stdout.slice(r.stdout.indexOf('after the changes'));
    const record = tail
        .split('\n')
        .filter((line) => line.startsWith('{'))
        .map((line) => JSON.parse(line))
        .find((rec) => rec.session_id === 'cs_live_o1');
    assert(record, `no refreshed record for cs_live_o1 after the changes:\n${tail}`);
    assert.equal(record.status, 'complete');
    assert.equal(record.payment_status, 'paid');
});

test('a session with a missing or unknown status stops the scan (exit 3) instead of being left uncounted', () => {
    for (const status of [null, undefined, 'mystery']) {
        const state = busyState();
        state.sessions[2].status = status;
        if (status === undefined) delete state.sessions[2].status;
        const r = run(PINNED_ARGS, { state });
        assert.equal(r.code, 3, `expected exit 3 for status ${String(status)}:\n${r.output}`);
        assert.match(r.stderr, /STOPPED/);
    }
});

test('the key is not exported to child processes (curl sees it only on stdin)', () => {
    // Pre-exported variables with likely internal names must not carry the key either.
    for (const env of [{}, { STRIPE_KEY: 'preexisting' }, { _CARD_CLOSE_KEY: 'preexisting' }]) {
        const r = run(PINNED_ARGS.concat('--apply'), { state: busyState(), env });
        assert.equal(r.code, 0, r.output);
        for (const call of r.calls) {
            assert.deepEqual(call.envKeyNames, [], `child env carries the key: ${call.envKeyNames}`);
        }
    }
});

test('if the final link read fails, --apply still prints refreshed session records before exiting', () => {
    const r = run(PINNED_ARGS.concat('--apply'), {
        state: busyState({
            completeOnExpire: ['cs_live_o1'],
            // Link reads: 1 initial, 2 after deactivation, 3 final. The 3rd fails.
            failFrom: {
                [`GET /v1/payment_links/${LINK}`]: {
                    from: 3,
                    response: { status: 503, body: { error: { type: 'api_error', message: 'unavailable' } } }
                }
            }
        })
    });
    assert.notEqual(r.code, 0, r.output);
    const record = r.stdout
        .split('\n')
        .filter((line) => line.startsWith('{'))
        .map((line) => JSON.parse(line))
        .filter((rec) => rec.session_id === 'cs_live_o1')
        .at(-1);
    assert(record, r.output);
    assert.equal(record.status, 'complete');
    assert.equal(record.payment_status, 'paid');
    assert.match(r.stderr, /HTTP 503/);
});

const PROBE_URL = 'https://api.stripe.com/v1/checkout/sessions/cs_live_preflight0/expire';

test('--preflight proves a secret key can expire sessions using a made-up session id, changing nothing', () => {
    const r = run(PINNED_ARGS.concat('--preflight'), { state: busyState() });
    assert.equal(r.code, 0, r.output);
    assert.deepEqual(r.writes.map((c) => c.url), [PROBE_URL], 'the probe is the only POST');
    assert.match(r.stdout, /PREFLIGHT PASS/);
    assert.equal(r.finalState.link.active, true);
    assert.equal(r.finalState.sessions.filter((s) => s.status === 'open').length, 3);
});

test('--preflight fails closed (exit 3) on a permission error, an odd answer, or a restricted key it cannot prove', () => {
    const denied = run(PINNED_ARGS.concat('--preflight'), {
        state: busyState({
            forcedResponses: {
                'POST /v1/checkout/sessions/cs_live_preflight0/expire': {
                    status: 403,
                    body: { error: { type: 'invalid_request_error', code: 'permission_error', message: 'The provided key sk_live_FAKE does not have the required permissions' } }
                }
            }
        })
    });
    assert.equal(denied.code, 3, denied.output);
    assert.match(denied.stderr, /PREFLIGHT FAIL/);
    assert(!denied.output.includes(FAKE_KEY));

    const odd = run(PINNED_ARGS.concat('--preflight'), {
        state: busyState({
            forcedResponses: { 'POST /v1/checkout/sessions/cs_live_preflight0/expire': { status: 200, body: { id: 'cs_live_preflight0' } } }
        })
    });
    assert.equal(odd.code, 3, odd.output);
    assert.match(odd.stderr, /PREFLIGHT FAIL/);

    const restricted = run(PINNED_ARGS.concat('--preflight'), {
        key: 'rk_live_FAKE',
        state: busyState({ validKey: 'rk_live_FAKE' })
    });
    assert.equal(restricted.code, 3, restricted.output);
    assert.match(restricted.stderr, /PREFLIGHT NOT PROVEN/);
    for (const r of [denied, odd, restricted]) {
        assert.deepEqual(r.writes.map((c) => c.url), [PROBE_URL]);
    }
});

test('--preflight cannot be combined with --apply or --deactivate-only', () => {
    for (const extra of [['--preflight', '--apply'], ['--apply', '--preflight'], ['--preflight', '--deactivate-only']]) {
        const r = run(PINNED_ARGS.concat(extra), { state: busyState() });
        assert.equal(r.code, 2, r.output);
        assert.equal(r.calls.length, 0);
    }
});
