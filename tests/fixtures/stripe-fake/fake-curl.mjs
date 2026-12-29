// Test double for `curl` used by tests/close-christmas-card-sales.test.mjs.
// It never touches the network. It plays a tiny stateful Stripe API from a JSON
// state file (FAKE_STRIPE_STATE) and appends one JSON line per call to
// FAKE_STRIPE_LOG, so tests can assert exactly which requests were made.
//
// Supported curl flags (the subset the close script uses):
//   -X METHOD, -o FILE, -w '%{http_code}', --config - (read from stdin),
//   -d DATA, plus value-less flags which are ignored.
import { appendFileSync, readFileSync, writeFileSync } from 'node:fs';

const FLAGS_WITH_VALUE = new Set(['-X', '-o', '-w', '--config', '-d', '--proto', '--max-time', '-H']);

const argv = process.argv.slice(2);
let method = 'GET';
let url = '';
let outFile = '';
let writeOut = '';
let configFromStdin = false;
const data = [];

for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (FLAGS_WITH_VALUE.has(arg)) {
        const value = argv[i + 1];
        i += 1;
        if (arg === '-X') method = value;
        if (arg === '-o') outFile = value;
        if (arg === '-w') writeOut = value;
        if (arg === '--config' && value === '-') configFromStdin = true;
        if (arg === '-d') data.push(value);
    } else if (/^https?:\/\//.test(arg)) {
        url = arg;
    }
}

const stdinText = configFromStdin ? readFileSync(0, 'utf8') : '';
const authMatch = /^header = "Authorization: Bearer ([^"]*)"$/m.exec(stdinText);
const bearer = authMatch ? authMatch[1] : null;

const statePath = process.env.FAKE_STRIPE_STATE;
const state = JSON.parse(readFileSync(statePath, 'utf8'));

appendFileSync(
    process.env.FAKE_STRIPE_LOG,
    `${JSON.stringify({
        argv,
        method,
        url,
        data,
        bearer,
        // Names of environment variables that hold a live-key-shaped value.
        envKeyNames: Object.keys(process.env).filter((k) => /(sk|rk)_live_/.test(process.env[k] || ''))
    })}\n`
);

function stripeError(status, type, message, code) {
    return { status, body: { error: { type, message, ...(code ? { code } : {}) } } };
}

function route() {
    if (state.networkDown) {
        return null;
    }
    if (bearer === null || bearer !== state.validKey) {
        return stripeError(401, 'invalid_request_error', `Invalid API Key provided: ${bearer}`, 'api_key_expired');
    }
    const parsed = new URL(url);
    if (parsed.origin !== 'https://api.stripe.com') {
        return stripeError(404, 'invalid_request_error', 'wrong host');
    }
    const path = parsed.pathname;
    const params = parsed.searchParams;

    const forced = (state.forcedResponses || {})[`${method} ${path}`];
    if (forced) {
        return forced;
    }
    // failFrom: { 'METHOD /path': { from: N, response } } fails the Nth and later calls.
    const counts = (state.callCounts = state.callCounts || {});
    const key = `${method} ${path}`;
    counts[key] = (counts[key] || 0) + 1;
    const failFrom = (state.failFrom || {})[key];
    if (failFrom && counts[key] >= failFrom.from) {
        return failFrom.response;
    }

    if (method === 'GET' && path === '/v1/account') {
        return { status: 200, body: state.account };
    }

    const linkMatch = /^\/v1\/payment_links\/([^/]+)$/.exec(path);
    if (linkMatch) {
        if (linkMatch[1] !== state.link.id) {
            return stripeError(404, 'invalid_request_error', `No such payment_link: '${linkMatch[1]}'`, 'resource_missing');
        }
        if (method === 'POST') {
            if (data.includes('active=false') && !state.deactivateIsIgnored) {
                state.link.active = false;
            }
        }
        return { status: 200, body: state.link };
    }

    if (method === 'GET' && path === '/v1/checkout/sessions') {
        let rows = state.sessions.filter((s) => s.payment_link === params.get('payment_link'));
        if (params.get('status')) {
            rows = rows.filter((s) => s.status === params.get('status'));
        }
        const after = params.get('starting_after');
        if (after) {
            const idx = rows.findIndex((s) => s.id === after);
            rows = rows.slice(idx + 1);
        }
        const pageSize = state.pageSize || Number(params.get('limit') || 10);
        const page = rows.slice(0, pageSize);
        return {
            status: 200,
            body: { object: 'list', data: page, has_more: rows.length > page.length }
        };
    }

    const expireMatch = /^\/v1\/checkout\/sessions\/([^/]+)\/expire$/.exec(path);
    if (method === 'POST' && expireMatch) {
        const session = state.sessions.find((s) => s.id === expireMatch[1]);
        if (!session) {
            return stripeError(404, 'invalid_request_error', 'No such checkout.session', 'resource_missing');
        }
        if ((state.completeOnExpire || []).includes(session.id)) {
            // The buyer paid between the list and the expire call.
            session.status = 'complete';
            session.payment_status = 'paid';
        }
        if (session.status !== 'open') {
            return stripeError(400, 'invalid_request_error', `Session is ${session.status}, not open`);
        }
        if (!(state.stickyOpen || []).includes(session.id)) {
            session.status = 'expired';
        }
        return { status: 200, body: session };
    }

    return stripeError(404, 'invalid_request_error', `Unrecognized request URL (${method}: ${path})`);
}

const response = route();
writeFileSync(statePath, JSON.stringify(state));

if (response === null) {
    process.stderr.write('curl: (6) Could not resolve host: api.stripe.com\n');
    process.exit(6);
}

const bodyText = JSON.stringify(response.body);
if (outFile) {
    writeFileSync(outFile, bodyText);
} else {
    process.stdout.write(bodyText);
}
if (writeOut === '%{http_code}') {
    process.stdout.write(String(response.status));
}
