import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';
import { webcrypto } from 'node:crypto';
import ts from 'typescript';

const tick = () => new Promise(resolve => setImmediate(resolve));
const deferred = () => { let resolve; const promise = new Promise(done => { resolve = done; }); return { promise, resolve }; };
const json = (data, status = 200, headers = {}) => new Response(JSON.stringify(data), { status, headers });
const token = label => `header.${Buffer.from(JSON.stringify({ sub: 'account-a', label })).toString('base64url')}.signature`;
const source = path => ts.transpileModule(readFileSync(new URL('../src/' + path, import.meta.url), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
const scripts = Object.fromEntries(['lib/client.ts', 'modules/auth/api.ts', 'modules/auth/providers.ts', 'modules/profile/api.ts']
  .map(path => [path, source(path)]));

function browser(fetch) {
  const timers = new Map(), storage = new Map();
  let next = 0, lock = Promise.resolve(), current = token('original');
  const globals = { URL, Headers, Response, FormData, Blob, Error, Promise, AbortController, atob, crypto: webcrypto, fetch,
    localStorage: { getItem: key => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, value) },
    window: { location: { origin: 'https://nightflex.example' },
      setTimeout: (fn, ms) => { timers.set(++next, { fn, ms }); return next; }, clearTimeout: id => timers.delete(id) },
    navigator: { locks: { request(_name, _options, fn) { const result = lock.then(fn); lock = result.catch(() => {}); return result; } } },
  };
  const load = (path, require = () => { throw new Error('Unexpected import'); }) => {
    const exports = {}; vm.runInNewContext(scripts[path], { ...globals, exports, require }); return exports;
  };
  const client = load('lib/client.ts');
  client.setAuthClientHandlers({ getTokens: () => ({ accessToken: current }),
    onTokensRefreshed: result => { current = result.access_token; },
    onAuthenticationInvalid: () => { current = null; client.invalidateSessionRequests(); } });
  const providers = load('modules/auth/providers.ts');
  const auth = load('modules/auth/api.ts', name => name.endsWith('/providers') ? providers : client);
  const profile = load('modules/profile/api.ts', () => client);
  return { client, auth, profile, timers, expire() {
    const deadlines = [...timers.values()].filter(timer => timer.ms === 30000);
    assert.equal(deadlines.length, 1, 'one request deadline'); deadlines[0].fn();
  } };
}

test('real public and authenticated API paths preserve cooldowns and stable error codes', async () => {
  const page = browser(async () => json({ detail: 'Wait', code: 'rate_limited' }, 429, { 'Retry-After': '60' }));
  const calls = [() => page.auth.login({ username: 'tester', password: 'password' }),
    () => page.profile.startDeletion('password'), () => page.profile.confirmEmailChange({ challenge_token: 'x' }, '123456'),
    () => page.auth.startSecurityChallenge('deletion'), () => page.auth.confirmEmailEnrollment({ challenge_token: 'x' }, '123456')];
  for (const call of calls) await assert.rejects(call(), error =>
    error instanceof page.client.ApiError && error.status === 429 && error.retryAfter === 60 && error.code === 'rate_limited');
  assert.equal(page.timers.size, 0);
});

test('error decoding reads once and handles field errors, invalid bodies and bounded retry values', async () => {
  const page = browser(async () => {});
  for (const [header, expected] of [['60', 60], ['99999', 3600], ['-1', undefined], ['junk', undefined], ['1.5', undefined], ['0', undefined]]) {
    const response = json({ detail: [{ loc: ['body', 'email'], msg: 'Invalid email' }], code: 'invalid_input' }, 422, { 'Retry-After': header });
    let reads = 0; const original = response.json.bind(response); response.json = () => { reads++; return original(); };
    const error = await page.client.readApiError(response);
    assert.equal(reads, 1); assert.equal(error.message, 'email: Invalid email'); assert.equal(error.retryAfter, expected);
  }
  const malformed = await page.client.readApiError(new Response('<html>offline</html>', { status: 503, headers: { 'Retry-After': '60' } }));
  assert.match(malformed.message, /503/); assert.equal(malformed.retryAfter, 60);
  for (const value of [null, [], { detail: [null, 42] }, { code: 123 }])
    assert.equal((await page.client.readApiError(json(value, 400))).status, 400);
});

test('registration restoration recognizes an inert cookie and public errors remain readable', async () => {
  for (const status of [404, 410]) {
    const page = browser(async () => json({ detail: 'No draft' }, status));
    assert.equal(await page.auth.getRegistrationSession(), null);
  }
  const page = browser(async () => new Response('<html>unavailable</html>', { status: 503 }));
  await assert.rejects(page.auth.login({}), /Authentication request failed \(503\)/);
});

const operations = [
  ['profile read', page => page.profile.getProfile()],
  ['profile write', page => page.profile.updateProfile({ bio: 'hello' })],
  ['avatar upload', page => page.profile.uploadAvatar(new Blob(['image'], { type: 'image/png' }))],
  ['avatar delete', page => page.profile.deleteAvatar()],
  ['public profile', page => page.profile.getPublicProfileById('user')],
  ['2FA status', page => page.auth.getTwoFactorStatus()],
];
for (const [name, operation] of operations) test(`${name}: stalled headers time out, release resources, and allow explicit retry`, async () => {
  let stalled = true, calls = 0;
  const page = browser(async (_url, init) => {
    calls++; if (!stalled) return name === 'avatar delete' ? new Response(null, { status: 204 }) : json({ id: 'user' });
    return new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(new Error('aborted')), { once: true }));
  });
  const rejected = assert.rejects(operation(page), /timed out/);
  await tick(); page.expire(); await rejected;
  assert.equal(calls, 1); assert.equal(page.timers.size, 0);
  stalled = false; await operation(page); assert.equal(calls, 2);
});

test('profile deadline remains active while the response body stalls', async () => {
  const page = browser(async (_url, init) => ({ ok: true, status: 200,
    json: () => new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(new Error('aborted')))) }));
  const rejected = assert.rejects(page.profile.getProfile(), /timed out/);
  await tick(); page.expire(); await rejected; assert.equal(page.timers.size, 0);
});

test('caller cancellation reaches profile fetch and late responses are rejected', async () => {
  const gate = deferred(); let signal;
  const page = browser(async (_url, init) => { signal = init.signal; return gate.promise; });
  const caller = new AbortController(); const pending = page.profile.getProfile(caller.signal);
  const rejected = assert.rejects(pending, /cancelled/);
  caller.abort(); assert.equal(signal.aborted, true); gate.resolve(json({ id: 'old' })); await rejected;
  assert.equal(page.timers.size, 0);
});

test('profile refresh still retries with the renewed token; account changes discard old responses', async () => {
  let calls = 0;
  const page = browser(async (url, init) => {
    if (url.endsWith('/refresh')) return json({ access_token: token('renewed'), token_type: 'bearer' });
    calls++; return init.headers.get('Authorization') === 'Bearer ' + token('renewed') ? json({ id: 'user' }) : json({}, 401);
  });
  assert.equal((await page.profile.getProfile()).id, 'user'); assert.equal(calls, 2);
  const gate = deferred(); const changed = browser(async () => gate.promise);
  const pending = changed.profile.getProfile(); const rejected = assert.rejects(pending, /Session changed/);
  changed.client.invalidateSessionRequests(); gate.resolve(json({ id: 'old' })); await rejected;
});

test('generic unrelated API requests do not inherit profile deadlines', async () => {
  const page = browser(async (_url, init) => { assert.equal(init.signal, undefined); return json({ ok: true }); });
  await page.client.apiJson('/api/v1/stream/status'); assert.equal(page.timers.size, 0);
});

function profileProvider(api) {
  const slots = [], effects = [], cleanups = []; let cursor = 0;
  const react = {
    useState(initial) { const i = cursor++; if (!(i in slots)) slots[i] = typeof initial === 'function' ? initial() : initial;
      return [slots[i], value => { slots[i] = typeof value === 'function' ? value(slots[i]) : value; }]; },
    useRef(initial) { return slots[cursor++] ??= { current: initial }; }, useCallback: fn => fn,
    useEffect(fn, deps) { const i = cursor++; if (!slots[i] || deps.some((v, j) => !Object.is(v, slots[i][j]))) { slots[i] = deps; effects.push(fn); } },
  };
  const client = browser(async () => {}).client;
  const raw = readFileSync(new URL('../src/contexts/profile/CurrentProfileProvider.tsx', import.meta.url), 'utf8') + '\nexport { ProfileSession };';
  const code = ts.transpileModule(raw, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX } }).outputText;
  const exports = {};
  vm.runInNewContext(code, { exports, URL, Error, crypto: webcrypto, require(name) {
    if (name === 'react') return react;
    if (name === 'react/jsx-runtime') return { jsx: (type, props) => ({ type, props }) };
    if (name.endsWith('/client')) return client;
    if (name.endsWith('/CurrentProfileContext')) return { CurrentProfileContext: { Provider: 'Provider' } };
    if (name.endsWith('/profile/api')) return api;
    return {};
  } });
  return { client, render() { cursor = 0; const tree = exports.ProfileSession({ enabled: true });
    effects.splice(0).forEach(fn => { const cleanup = fn(); if (cleanup) cleanups.push(cleanup); }); return tree.props.value; },
    unmount() { cleanups.forEach(fn => fn()); } };
}
const initialProfile = { id: 'user', username: 'before', has_avatar: false, avatar_url: null };

for (const action of ['updateProfile', 'uploadAvatar', 'deleteAvatar']) test(`${action}: uncertain writes reconcile without replay or overlapping saves`, async () => {
  const gate = deferred(); let reads = 0, writes = 0;
  const latest = { ...initialProfile, username: 'after', has_avatar: action !== 'deleteAvatar', avatar_url: '/api/v1/profile/avatar/user?sig=new' };
  const h = profileProvider({ getProfile: async () => ++reads === 1 ? initialProfile : gate.promise,
    [action]: async () => { writes++; throw new Error('Connection lost'); } });
  h.render(); await tick();
  const pending = h.render()[action]({}); const rejected = assert.rejects(pending, /could not be confirmed/);
  await tick(); assert.equal(h.render().isSaving, true); assert.equal(await h.render()[action]({}), false);
  gate.resolve(latest); await rejected;
  const value = h.render(); assert.equal(value.isSaving, false); assert.equal(value.profile.username, 'after');
  assert.equal(reads, 2); assert.equal(writes, 1);
  if (latest.has_avatar) assert.match(value.avatarSrc, /avatarRevision=/); else assert.equal(value.avatarSrc, null);
  h.unmount();
});

test('failed reconciliation releases saving and requires a reload before another write', async () => {
  let reads = 0, writes = 0, offline = true;
  const h = profileProvider({ getProfile: async () => { if (++reads > 1 && offline) throw new Error('Offline'); return initialProfile; },
    updateProfile: async () => { writes++; throw new Error('Timeout'); } });
  h.render(); await tick(); await assert.rejects(h.render().updateProfile({}), /Reload your profile/);
  assert.equal(h.render().isSaving, false); assert.equal(h.render().profile, null); assert.match(h.render().error, /could not be reloaded/);
  assert.equal(await h.render().updateProfile({}), false); assert.equal(writes, 1);
  offline = false; h.render().reloadProfile(); h.render(); await tick(); assert.equal(h.render().profile.id, 'user'); h.unmount();
});

test('definitive validation failures do not trigger unnecessary reconciliation', async () => {
  let reads = 0; let rejection;
  const h = profileProvider({ getProfile: async () => { reads++; return initialProfile; }, updateProfile: async () => { throw rejection; } });
  rejection = new h.client.ApiError(409, 'Username taken');
  h.render(); await tick(); await assert.rejects(h.render().updateProfile({}), /Username taken/);
  assert.equal(reads, 1); assert.equal(h.render().isSaving, false); h.unmount();
});

test('unmounted account cannot receive a late reconciliation result', async () => {
  const gate = deferred(); let reads = 0;
  const h = profileProvider({ getProfile: async () => ++reads === 1 ? initialProfile : gate.promise,
    updateProfile: async () => { throw new Error('Offline'); } });
  h.render(); await tick(); const pending = h.render().updateProfile({}); await tick(); h.unmount();
  gate.resolve({ ...initialProfile, username: 'stale' }); assert.equal(await pending, false);
  assert.equal(h.render().profile.username, 'before');
});
