const { readFileSync } = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const test = require('node:test');

function stage(name) {
  const file = path.join(__dirname, '../content/lazycat-injects', name + '.js');
  return new Function('ctx', readFileSync(file, 'utf8'));
}
const request = stage('ha-remember');
const response = stage('ha-confirm');
const id = 'a'.repeat(32);
const credentials = { username: 'qa-owner', password: 'example-password' };
function login() {
  const storage = new Map();
  return {
    safe_uid: 'qa', request: {method: 'POST', host: 'ha.test', path: '/auth/login_flow/' + id},
    flow: new Map(), persist: {get: k => storage.get(k), set: (k,v) => storage.set(k,v), del: k => storage.delete(k)},
    body: {getJSON: () => ({...credentials, client_id: 'https://ha.test/'})}
  };
}
function consent(ctx) {
  ctx.persist.set('ha.remember', {id, until: Date.now() + 60000});
}
function submit(ctx, step) {
  request(ctx);
  response({...ctx, status: 200, body: {getJSON: () => ({handler: ['homeassistant', null], ...step})}});
  return ctx.persist.get('ha.login');
}

test('normal login and expired consent never read the password', () => {
  const ctx = login();
  let reads = 0;
  ctx.body.getJSON = () => { reads++; return credentials; };
  request(ctx);
  assert.equal(ctx.flow.size, 0);
  ctx.persist.set('ha.remember', {id, until: Date.now() - 1});
  request(ctx);
  assert.equal(ctx.flow.size, 0);
  assert.equal(reads, 0);
});
test('an invalid password leaves existing saved credentials intact', () => {
  const ctx = login();
  ctx.persist.set('ha.login', {username: 'old'});
  consent(ctx);
  assert.deepEqual(submit(ctx, {type:'form',step_id:'init',errors:{base:'invalid_auth'}}), {username:'old'});
  assert.equal(ctx.persist.get('ha.remember'), undefined);
});
test('a completed login or a primary password accepted before MFA can be remembered', () => {
  for (const step of [{type:'create_entry'}, {type:'form',step_id:'mfa'}, {type:'form',step_id:'select_mfa_module'}]) {
    const ctx=login();
    consent(ctx);
    assert.deepEqual(submit(ctx,step),credentials);
  }
});
test('other clients, providers, unauthenticated requests and second-factor codes are excluded', () => {
  for (const change of [
    ctx => {ctx.safe_uid='';},
    ctx => {ctx.body.getJSON=()=>({...credentials,client_id:'https://other.test/'});},
    ctx => {ctx.body.getJSON=()=>({code:'123456',client_id:'https://ha.test/'});},
    ctx => {ctx.request.path='/auth/login_flow/'+ 'b'.repeat(32);}
  ]) {
    const ctx=login();consent(ctx);change(ctx);
    assert.equal(submit(ctx,{type:'create_entry'}),undefined);
  }
  const ctx=login();consent(ctx);
  assert.equal(submit(ctx,{type:'create_entry',handler:['other',null]}),undefined);
});
