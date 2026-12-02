const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function view(connected) {
  const cached = new Map([['gdrive_auth_token', '{"token":"old-private-token"}']]);
  const requests=[], notices=[], clipboard=[];
  const context=vm.createContext({
    window:{location:{search:''},history:{replaceState(){}}},
    document:{getElementById:()=>null}, URLSearchParams, console:{warn(){}},
    localStorage:{getItem:k=>cached.get(k)||null,setItem:(k,v)=>cached.set(k,v),removeItem:k=>cached.delete(k)},
    fetch:async(url,options)=>{requests.push({url,options});return {ok:true,json:async()=>({connected,token:{token:'should-not-cache'},email:'test@example.invalid'})};},
    navigator:{clipboard:{writeText:async text=>clipboard.push(text),readText:async()=>{clipboard.push('read');return '{}';}}},
    showAlert:message=>notices.push(message), alert:message=>notices.push(message),
  });
  vm.runInContext(fs.readFileSync('static/js/drive.js','utf8'),context);
  context.updateDriveUIState=()=>{};
  context.syncWithGoogleDrive=async()=>{};
  return {context,cached,requests,notices,clipboard};
}

test('connected status removes legacy browser authorization and never exports tokens',async()=>{
  const v=view(true);
  await v.context.checkDriveStatus();
  assert.equal(v.cached.has('gdrive_auth_token'),false);
  assert.deepEqual(v.requests.map(r=>r.url),['/api/drive/status']);
});

test('a disconnected profile does not send a cached authorization back to the server',async()=>{
  const v=view(false);
  await v.context.checkDriveStatus();
  assert.equal(v.cached.has('gdrive_auth_token'),false);
  assert.deepEqual(v.requests.map(r=>r.url),['/api/drive/status']);
});

test('legacy session-transfer controls do not read clipboard, send or expose tokens',async()=>{
  const v=view(true);
  await v.context.copyDriveSessionToken();
  await v.context.pasteDriveSessionToken();
  await v.context.submitPastedDriveSessionToken();
  await v.context._restoreDriveTokenFromString('{"token":"private"}');
  assert.deepEqual(v.requests,[]);
  assert.deepEqual(v.clipboard,[]);
  assert.equal(v.notices.length,4);
  assert.ok(v.notices.every(message=>/Google/.test(message)&&!message.includes('private')));
});
