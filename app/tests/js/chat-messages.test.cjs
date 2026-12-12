const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
function chat(){
  class Element{
    constructor(tag){this.tagName=tag;this.children=[];this.dataset={};this.scrollTop=0;this.clientHeight=100;this.className='';}
    append(...items){for(const item of items)if(item.tagName==='#fragment')this.children.push(...item.children);else this.children.push(item);}
    replaceChildren(...items){this.children=[];this.append(...items);}
    addEventListener(){}
    setAttribute(key,value){this[key]=value;}
    get scrollHeight(){return this.children.reduce((sum,group)=>sum+group.children.length*40,0);}
  }
  const document={createElement:tag=>new Element(tag),createDocumentFragment:()=>new Element('#fragment'),createTextNode:text=>({textContent:text})};
  const window={};vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/card-chat-common.js'),'utf8'),{window,document,Date,URL});
  return {...window.VisioooChat,target:new Element('div')};
}
test('calendar labels handle today, yesterday, year and month boundaries',()=>{
  const C=chat(),now=new Date(2026,0,1,1);
  assert.equal(C.dayLabel(new Date(2026,0,1,0),now),'Сегодня');
  assert.equal(C.dayLabel(new Date(2025,11,31,23),now),'Вчера');
  assert.match(C.dayLabel(new Date(2025,11,30),now),/2025/);
  assert.equal(C.dayLabel(new Date(2024,1,29,23),new Date(2024,2,1,1)),'Вчера');
});

test('polling URLs keep history requests independent and encode the state token',()=>{
  const C=chat();
  assert.equal(C.pollUrl('/chat',null),'/chat');
  assert.equal(C.pollUrl('/chat',{pollToken:'abc'}),'/chat?pollToken=abc');
  assert.equal(C.pollUrl('/chat?mode=owner',{pollToken:'a&b'}),'/chat?mode=owner&pollToken=a%26b');
});
test('messages group by calendar day and show only HH:mm below the text',()=>{
  const C=chat(),items=[{seq:1,role:'VISITOR',text:'Первое',at:new Date(2026,10,30,9,5).toISOString()},
    {seq:2,role:'OWNER',text:'Ответ',at:new Date(2026,10,30,10,6).toISOString()},
    {seq:3,role:'VISITOR',text:'Следующий день',at:new Date(2026,11,1,11,7).toISOString()}];
  C.messages(C.target,{messages:items,readThrough:2});
  assert.equal(C.target.children.length,2);
  assert.equal(C.target.children[0].children.filter(e=>e.className==='vchat-date').length,1);
  const bubbles=C.target.children.flatMap(group=>group.children.filter(e=>e.className.includes('vchat-bubble')));
  assert.equal(bubbles.length,3);assert.ok(bubbles[0].className.includes('is-mine'));assert.ok(!bubbles[1].className.includes('is-mine'));
  for(const bubble of bubbles){assert.equal(bubble.children.length,2);assert.equal(bubble.children[0].className,'vchat-rich');assert.equal(bubble.children[1].tagName,'time');assert.match(bubble.children[1].textContent,/^\d{2}:\d{2}$/);}
});
test('older page has a load button without repeating the synthetic greeting',()=>{
  const C=chat();C.messages(C.target,{hasOlder:true,messages:[{seq:100,role:'OWNER',text:'История',at:new Date().toISOString()}]}, {welcome:'Приветствие',onOlder(){},mine:'OWNER'});
  assert.equal(C.target.children[0].tagName,'button');
  const group=C.target.children[1];assert.equal(group.children.length,2);assert.ok(group.children[1].className.includes('is-mine'));
});
test('only outgoing messages show receipts and the peer read position controls the double check',()=>{
 const C=chat(),mine={seq:2,role:'OWNER',text:'Ответ',at:new Date().toISOString()};
 assert.equal(C.receipt(mine,{readThrough:1},'OWNER'),'sent');assert.equal(C.receipt(mine,{readThrough:2},'OWNER'),'read');assert.equal(C.receipt(mine,{readThrough:20},'VISITOR'),null);
 C.messages(C.target,{messages:[mine],readThrough:2},{mine:'OWNER'});
 const mark=C.target.children[0].children[1].children[1].children[0];assert.equal(mark.dataset.state,'read');assert.equal(mark['aria-label'],'Прочитано');
});
test('composer distinguishes sending, unconfirmed retry and confirmed send states',()=>{
 const C=chat();let status;const update=C.sendStatus({insertAdjacentElement(position,node){assert.equal(position,'afterend');status=node;}});
 assert.equal(status.hidden,true);update('sending');assert.equal(status.dataset.state,'sending');assert.equal(status.hidden,false);
 update('pending');assert.match(status.textContent,/не подтверждена/);assert.match(status.textContent,/не продублируется/);
 update('sent');assert.equal(status.textContent,'Отправлено');update('');assert.equal(status.hidden,true);
});

const inviteUrl='https://cabinet.example.test/client-partner/invite/b882c16b-6872-4a92-aec5-7d8561a26712.1.Test_Mixed-Case-Signature';
const textOf=el=>el.textContent===undefined?(el.children||[]).map(textOf).join(''):el.textContent;
function renderLinks(text){const C=chat();C.rich(C.target,text);return {target:C.target,links:C.target.children.filter(el=>el.tagName==='a')};}

test('signed invitation URLs exclude surrounding punctuation without changing the token',()=>{
  for(const [before,after] of [['Ссылка: ','.'],['Приглашение (',').'],['«','»'],['',','],['',']']]){
    const text=before+inviteUrl+after,{target,links}=renderLinks(text);
    assert.equal(links.length,1);assert.equal(links[0].href,inviteUrl);
    assert.equal(textOf(target),text);assert.equal(links[0].target,'_blank');assert.equal(links[0].rel,'noopener noreferrer');
  }
});

test('Markdown links use the exact destination and render their label as plain text',()=>{
  for(const label of ['Регистрация',inviteUrl,'<img src=x onerror=alert(1)>']){
    const {target,links}=renderLinks(`Открыть [${label}](${inviteUrl}).`);
    assert.equal(links.length,1);assert.equal(links[0].href,inviteUrl);assert.equal(links[0].textContent,label);
    assert.equal(textOf(target),`Открыть ${label}.`);
  }
});

test('link rendering preserves balanced URL parentheses, IPv6, query and fragment',()=>{
  for(const url of ['https://example.test/a_(b)?token=Mixed_Case-1.2&x=3#section','https://[::1]/path','https://example.test/token_']){
    for(const text of [`(${url}).`,`[Перейти](${url})`]){
      const {links}=renderLinks(text);assert.equal(links.length,1);assert.equal(links[0].href,url);
    }
  }
});

test('adjacent Markdown links and unsafe schemes cannot become one invitation URL',()=>{
  const {target,links}=renderLinks(`[Один](${inviteUrl})[Два](https://example.test/two) [Нет](javascript:alert(1))`);
  assert.equal(links.length,2);assert.equal(links[0].href,inviteUrl);assert.equal(links[1].href,'https://example.test/two');
  assert.equal(textOf(target),'ОдинДва [Нет](javascript:alert(1))');
});
