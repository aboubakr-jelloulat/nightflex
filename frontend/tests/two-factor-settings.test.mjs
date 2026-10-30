import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';
import ts from 'typescript';

const code = ts.transpileModule(readFileSync(new URL('../src/modules/profile/components/TwoFactorSettings.tsx', import.meta.url), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
const tick = () => new Promise(resolve => setImmediate(resolve));
function find(tree, type, label) {
  if (!tree || typeof tree !== 'object') return undefined;
  if (tree.type === type && (label === undefined || tree.props.children === label)) return tree;
  if (tree.type === 'AuthDialog' && !tree.props.open) return undefined;
  return [tree.props?.children].flat(Infinity).map(child => find(child,type,label)).find(Boolean);
}
function page(enabled, method = enabled ? 'email' : null) {
  const slots = [], calls = [], accepted = []; let cursor = 0;
  const tokens = { access_token:'access', token_type:'bearer' };
  const react = {
    useState(initial) { const i=cursor++; if (!(i in slots)) slots[i]=typeof initial==='function' ? initial() : initial;
      return [slots[i],value => { slots[i]=typeof value==='function' ? value(slots[i]) : value; }]; },
    useRef(initial) { return slots[cursor++] ??= {current:initial}; },
  };
  const api = {
    enableTwoFactor:async (...args) => { calls.push(['enable',args]); return tokens; },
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
    if (name.endsWith('/twoFactor')) return {emptyProof:()=>({method:'email_code',code:''}),validProof:proof=>/^\d{6}$/.test(proof.code.trim())};
    const component=name.split('/').at(-1);return {[component]:component};
  }});
  return {calls,accepted,render() { cursor=0; return exports.TwoFactorSettings({status:{enabled,method,enrollment_available:true},statusError:null,onRefresh:async()=>{}}); }};
}

test('email activation issues the updated session without an authenticator setup', async () => {
  const h=page(false);find(h.render(),'Switch').props.onChange();await tick();
  assert.equal(find(h.render(),'Input'),undefined);
  assert.equal(find(h.render(),'SecondFactorInput'),undefined);
  assert.equal(h.calls[0][0],'enable');assert.equal(h.calls[0][1].length,0);
  assert.equal(h.accepted.length,1);
});

test('email deactivation asks only for the password and closes after success', async () => {
  const h=page(true);find(h.render(),'Switch').props.onChange();
  const tree=h.render();
  assert.equal(find(tree,'AuthDialog').props.open,true);
  assert.ok(find(tree,'Input'));
  assert.equal(find(tree,'SecurityFactorInput'),undefined);
  find(tree,'form').props.onSubmit({preventDefault(){}});await tick();
  assert.equal(h.calls.length,0);
  find(tree,'Input').props.onChange({target:{value:'current-password'}});
  find(h.render(),'form').props.onSubmit({preventDefault(){}});await tick();
  assert.equal(h.calls[0][0],'disable');
  assert.equal(JSON.stringify(h.calls[0][1][0]),JSON.stringify({password:'current-password'}));
  assert.equal(h.accepted.length,1);
  assert.equal(find(h.render(),'form'),undefined);
});

test('cancelling password confirmation clears the password', () => {
  const h=page(true);find(h.render(),'Switch').props.onChange();
  find(h.render(),'Input').props.onChange({target:{value:'current-password'}});
  find(h.render(),'Button','Cancel').props.onClick();
  assert.equal(find(h.render(),'form'),undefined);
  find(h.render(),'Switch').props.onChange();
  assert.equal(find(h.render(),'Input').props.value,'');
  assert.equal(h.calls.length,0);
});
