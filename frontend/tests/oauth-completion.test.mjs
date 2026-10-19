import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';
import ts from 'typescript';

const tick = () => new Promise(resolve => setImmediate(resolve));
const code = ts.transpileModule(readFileSync(new URL('../src/modules/auth/pages/OAuthComplete.tsx', import.meta.url), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
}).outputText;

function page(mode, result, failure) {
  const slots = [], effects = [], accepted = [], calls = [];
  let cursor = 0;
  class ApiError extends Error {}
  const react = {
    useState(initial) { const i = cursor++; if (!(i in slots)) slots[i] = initial;
      return [slots[i], value => { slots[i] = typeof value === 'function' ? value(slots[i]) : value; }]; },
    useRef(initial) { return slots[cursor++] ??= { current: initial }; },
    useEffect(fn, deps) { const i = cursor++; if (!slots[i] || deps.some((v, j) => v !== slots[i][j])) { slots[i] = deps; effects.push(fn); } },
  };
  const acceptSession = tokens => accepted.push(tokens);
  const api = {
    getOAuthSession: async () => { calls.push('session'); if (failure) throw failure; return { mode, csrf_token: 'csrf' }; },
    finishOAuthLogin: async (...args) => { calls.push(args); return result; },
    isTwoFactorChallenge: value => 'challenge_token' in value,
  };
  const exports = {};
  const jsx = (type, props) => ({ type, props });
  vm.runInNewContext(code, { exports, Error, Date, window: { location: { replace() {} } }, require(name) {
    if (name === 'react') return react;
    if (name === 'react/jsx-runtime') return { jsx, jsxs: jsx };
    if (name === 'react-router-dom') return { Link: 'Link', Navigate: 'Navigate' };
    if (name.endsWith('/useAuth')) return { useAuth: () => ({ isAuthenticated: false, acceptSession }) };
    if (name.endsWith('/useExpiry')) return { useExpiry: () => 0 };
    if (name.endsWith('/client')) return { ApiError };
    if (name.endsWith('/validation')) return { validatePassword: () => ({ valid: true }), validatePasswordConfirm: () => ({ valid: true }) };
    if (name.endsWith('/policies')) return { policyAcceptance: { policies_accepted: true } };
    if (name === '../api') return api;
    if (name === '../providers') return { oauthProviders: { '42': { label: '42 Intra' } } };
    const component = name.split('/').at(-1);
    return { [component]: component };
  } });
  return { accepted, calls, render() {
    cursor = 0; const tree = exports.OAuthComplete({ provider: '42' });
    effects.splice(0).forEach(fn => fn()); return tree;
  } };
}

function find(tree, type) {
  if (!tree || typeof tree !== 'object') return undefined;
  if (tree.type === type) return tree;
  return [tree.props?.children].flat(Infinity).map(child => find(child, type)).find(Boolean);
}

test('OAuth signup submits password and accepts session directly, without email-code UI', async () => {
  const tokens = { access_token: 'access', token_type: 'bearer' };
  const h = page('register', tokens); h.render(); await tick();
  let tree = h.render();
  assert.equal(find(tree, 'RegistrationVerification'), undefined);
  find(tree, 'Input').props.onChange({ target: { value: 'password' } });
  const agreement = find(tree, 'PolicyAgreement');
  if (agreement) agreement.props.onChange(true);
  tree = h.render(); find(tree, 'form').props.onSubmit({ preventDefault() {} }); await tick();
  assert.deepEqual(h.accepted, [tokens]);
  assert.equal(h.calls.length, 2);
  assert.equal(h.calls[1][1], 'csrf');
  assert.equal(h.calls[1][2].policies_accepted, true);
});

test('linked OAuth login completes automatically without signup verification', async () => {
  const tokens = { access_token: 'access', token_type: 'bearer' };
  const h = page('sign_in', tokens); h.render(); await tick();
  assert.deepEqual(h.accepted, [tokens]);
  assert.equal(h.calls.length, 2);
});

test('enabled two-factor challenge remains required after OAuth login', async () => {
  const challenge = { challenge_token: 'second-factor' };
  const h = page('sign_in', challenge); h.render(); await tick();
  const tree = h.render();
  assert.equal(find(tree, 'TwoFactorChallengeForm').props.challenge, challenge);
  assert.deepEqual(h.accepted, []);
  assert.equal(find(tree, 'RegistrationVerification'), undefined);
});

test('retired pending signup shows restart path instead of accepting a session', async () => {
  const h = page('register', null, new Error('Sign-in expired. Please start again.'));
  h.render(); await tick(); const tree = h.render();
  assert.equal(find(tree, 'Link').props.to, '/login');
  assert.deepEqual(h.accepted, []);
  assert.deepEqual(h.calls, ['session']);
});
