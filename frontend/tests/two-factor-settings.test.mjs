import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';
import ts from 'typescript';

const code = ts.transpileModule(readFileSync(new URL('../src/modules/profile/components/TwoFactorSettings.tsx', import.meta.url), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
const tick = () => new Promise(resolve => setImmediate(resolve));
function find(tree, type) {
  if (!tree || typeof tree !== 'object') return undefined;
  if (tree.type === type) return tree;
  return [tree.props?.children].flat(Infinity).map(child => find(child,type)).find(Boolean);
}
function page(enabled, method = enabled ? 'email' : null) {
  const slots = [], calls = [], accepted = []; let cursor = 0;
  const challenge = { challenge_token:'challenge', generation:1 };
  const tokens = { access_token:'access', token_type:'bearer' };
  const react = {
    useState(initial) { const i=cursor++; if (!(i in slots)) slots[i]=typeof initial==='function' ? initial() : initial;
      return [slots[i],value => { slots[i]=typeof value==='function' ? value(slots[i]) : value; }]; },
    useRef(initial) { return slots[cursor++] ??= {current:initial}; },
  };
  const api = {
    startEmailEnrollment:async (...args) => { calls.push(['start',args]); return challenge; },
    confirmEmailEnrollment:async (...args) => { calls.push(['confirm',args]); return tokens; },
    disableTwoFactor:async (...args) => { calls.push(['disable',args]); return tokens; },
  };
  const exports = {}, jsx = (type,props) => ({type,props});
  vm.runInNewContext(code,{exports,Error,Date,require(name) {
    if (name==='react') return react;
    if (name==='react/jsx-runtime') return {jsx,jsxs:jsx};
    if (name.endsWith('/auth/api')) return api;
    if (name.endsWith('/useAuth')) return {useAuth:()=>({acceptSession:tokens=>accepted.push(tokens)})};
    if (name.endsWith('/useExpiry')) return {useExpiry:()=>0};
    if (name.endsWith('/client')) return {ApiError:class extends Error {}};
    if (name.endsWith('/twoFactor')) return {emptyProof:()=>({method:'totp',code:''}),validProof:proof=>/^\d{6}$/.test(proof.code)};
    const component=name.split('/').at(-1);return {[component]:component};
  }});
  return {calls,accepted,render() { cursor=0; return exports.TwoFactorSettings({status:{enabled,method,enrollment_available:true},statusError:null,onRefresh:async()=>{}}); }};
}

test('activation starts without password and still confirms the setup email code', async () => {
  const h=page(false);find(h.render(),'Switch').props.onChange();
  let tree=h.render();
  assert.equal(find(tree,'Input'),undefined);
  assert.equal(find(tree,'SecondFactorInput'),undefined);
  find(tree,'form').props.onSubmit({preventDefault(){}});await tick();
  assert.equal(h.calls[0][0],'start');assert.equal(h.calls[0][1].length,0);
  assert.equal(h.accepted.length,0);
  tree=h.render();const input=find(tree,'EmailCodeInput');
  assert.ok(input);assert.equal(find(tree,'Input'),undefined);
  input.props.onChange({method:'email_code',code:'123456',challenge_token:'challenge'});
  find(h.render(),'form').props.onSubmit({preventDefault(){}});await tick();
  assert.equal(h.calls[1][0],'confirm');assert.equal(h.calls[1][1][1],'123456');
  assert.equal(h.accepted.length,1);
});

for (const method of ['email','totp']) test(`${method} deactivation asks only for the password`, async () => {
  const h=page(true,method);find(h.render(),'Switch').props.onChange();
  const tree=h.render();
  assert.ok(find(tree,'Input'));
  assert.equal(find(tree,'EmailCodeInput'),undefined);
  assert.equal(find(tree,'SecondFactorInput'),undefined);
  find(tree,'form').props.onSubmit({preventDefault(){}});await tick();
  assert.equal(h.calls.length,0);
  find(tree,'Input').props.onChange({target:{value:'current-password'}});
  find(h.render(),'form').props.onSubmit({preventDefault(){}});await tick();
  assert.equal(h.calls[0][0],'disable');
  assert.equal(JSON.stringify(h.calls[0][1][0]),JSON.stringify({password:'current-password'}));
  assert.equal(h.accepted.length,1);
});
