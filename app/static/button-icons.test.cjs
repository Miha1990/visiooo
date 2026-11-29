const {test}=require('node:test');
const assert=require('node:assert/strict');
const icons=require('./button-icons.js');
test('URL detection uses the actual hostname and handles contact schemes',()=>{
  const cases=[['https://t.me/a','simple-icons:telegram'],['https://www.whatsapp.com/a','simple-icons:whatsapp'],
    ['https://vk.ru/a','fa6-brands:vk'],['https://t.me.evil.test/a','lucide:globe'],
    ['https://evil.test/t.me/a','lucide:globe'],['https://t.me@evil.test/a','lucide:link'],
    ['tel:+79289091817','lucide:phone'],['mailto:test@example.test','lucide:mail'],
    ['https://yandex.ru/maps/1','lucide:map-pin'],['https://example.test/PRICE.PDF?x=1','lucide:file-text']];
  for(const [value,name] of cases)assert.equal(icons.detect({kind:'link',value})[0],name,value);
});
test('automatic suggestions leave manually selected settings intact',()=>{
  const item={kind:'link',value:'https://t.me/test',icon:{...icons.defaults,source:'library',name:'lucide:heart'}};
  const before=structuredClone(item);icons.detect(item);assert.deepEqual(item,before);
});
test('resolved icons reuse cached metadata without another request',async()=>{
  let calls=0;global.fetch=async()=>{calls++;return {ok:true,json:async()=>({name:'lucide:star',url:'/button-icons/lucide:star.svg',monochrome:true})};};
  assert.equal((await icons.resolve('lucide:star')).name,'lucide:star');
  await icons.resolve('lucide:star');assert.equal(calls,1);delete global.fetch;
});

test('theme icons follow the shared accent while custom and text colors stay independent',()=>{
  global.document={createElement(){return {dataset:{},style:{values:{},setProperty(key,value){this.values[key]=value;}},setAttribute(){},append(){},addEventListener(){}};}};
  try{
    const item={kind:'link',value:'https://t.me/test',icon:{...icons.defaults,colorMode:'theme'}};
    assert.equal(icons.create(item,'/static/icons/link.svg').style.values['--icon-color'],'var(--accent,#2457db)');
    item.icon.colorMode='custom';item.icon.color='#123456';
    assert.equal(icons.create(item,'/static/icons/link.svg').style.values['--icon-color'],'#123456');
    item.icon.colorMode='text';assert.equal(icons.create(item,'/static/icons/link.svg').style.values['--icon-color'],'currentColor');
  }finally{delete global.document;}
});
