const {test}=require('node:test');
const assert=require('node:assert/strict');
const {init}=require('../../static/max-share-preview.js');

test('clickable preview hands off only to the intended MAX card deep link',()=>{
 const target='https://max.ru/TestBot?startapp=card_c20ba373ab7846a7b4878b9b66f407ee',calls=[];
 init({location:{href:'https://visiooo.ru/max/share/id?url=https://evil.test',replace:url=>calls.push(url)}},{querySelector:()=>({href:target})});
 assert.deepEqual(calls,[target]);
});

test('external URLs, scripts, missing card IDs and malformed bot paths never redirect',()=>{
 for(const href of ['https://evil.test/?startapp=card_c20ba373ab7846a7b4878b9b66f407ee','javascript:alert(1)',
  'https://max.ru/TestBot?startapp=../edit','https://max.ru/TestBot','https://max.ru/a/b?startapp=card_c20ba373ab7846a7b4878b9b66f407ee']){
  const calls=[];init({location:{href:'https://visiooo.ru/max/share/id',replace:url=>calls.push(url)}},{querySelector:()=>({href})});
  assert.deepEqual(calls,[]);
 }
});
