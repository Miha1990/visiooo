const {test}=require('node:test');const assert=require('node:assert/strict');
const {href,icon,normalize}=require('../../static/card-buttons.js');

test('new button inherits visual settings without the previous logo, contact data or text ranges',()=>{
 const {presentation}=require('../../static/card-buttons.js');
 const original={kind:'phone',label:'Личный номер',value:'+79289091817',extension:'123',
  appearance:'plain',style:{backgroundColor:'#123456',textColor:'#ffffff',radius:16,fontSize:18},
  icon:{source:'custom',customAssetId:'photo-in-this-workspace',size:24,position:'left',colorMode:'brand'}};
 const geometry={span:2,rowSpan:2,shape:'auto',iconSize:24,radius:20,offsetX:30,offsetY:70};
 const typography={font:'lora',fontSize:18,align:'center',color:'#123456',runs:[{start:0,end:6,color:'#ffffff'}]};
 const copied=presentation(original,geometry,typography);
 assert.equal(copied.item.icon.customAssetId,undefined);assert.equal(copied.item.icon.name,undefined);assert.equal(copied.item.icon.source,'auto');
 assert.equal(copied.item.appearance,'plain');assert.equal(copied.item.style.backgroundColor,'#123456');
 for(const field of ['kind','label','value','extension'])assert.equal(copied.item[field],undefined);
 assert.equal(copied.geometry.span,2);assert.equal(copied.geometry.rowSpan,2);
 assert.equal(copied.geometry.offsetX,undefined);assert.equal(copied.geometry.offsetY,undefined);
 assert.equal(copied.typography.runs,undefined);assert.equal(copied.typography.font,'lora');
 copied.item.style.radius=8;copied.item.icon.size=12;copied.geometry.span=1;
 assert.equal(original.style.radius,16);assert.equal(original.icon.size,24);assert.equal(geometry.span,2);
 const next=presentation(copied.item,copied.geometry,copied.typography);next.item.icon.position='top';
 assert.equal(copied.item.icon.position,'left');
 assert.deepEqual(presentation(),{item:{},geometry:{},typography:{}});
});

test('automatic inherited icons retain their appearance and detect the new contact type',()=>{
 const {presentation}=require('../../static/card-buttons.js'),icons=require('../../static/button-icons.js');
 const inherited=presentation({icon:{source:'auto',size:20,position:'right',backgroundShape:'circle',backgroundSize:36}});
 const email={...inherited.item,kind:'email',value:'mail@example.test'};
 assert.equal(icons.detect(email)[0],'lucide:mail');assert.equal(email.icon.position,'right');assert.equal(email.icon.backgroundSize,36);
});

test('Instagram uses its own logo after a different manually selected logo and preserves it when edited',()=>{
 const {presentation}=require('../../static/card-buttons.js'),icons=require('../../static/button-icons.js');
 const previous={icon:{source:'library',name:'simple-icons:telegram',size:28,position:'left',colorMode:'brand'}};
 const inherited=presentation(previous);
 const instagram={kind:'instagram',value:'https://www.instagram.com/example',...inherited.item};
 assert.equal(instagram.icon.name,undefined);assert.equal(instagram.icon.source,'auto');assert.equal(instagram.icon.size,28);
 assert.equal(icons.detect(instagram)[0],'simple-icons:instagram');
 assert.equal(icons.detect({...instagram,value:''})[0],'simple-icons:instagram');
 assert.equal(icons.detect({...instagram,value:'https://t.me/typing_a_new_address'})[0],'simple-icons:instagram');
 const custom={icon:{source:'custom',customAssetId:'my-instagram-logo',size:24,position:'right'}};
 assert.deepEqual(presentation(custom,{}, {},true).item.icon,custom.icon);
 const library={icon:{source:'library',name:'simple-icons:instagram',size:24}};
 assert.deepEqual(presentation(library,{}, {},true).item.icon,library.icon);
 assert.equal(presentation(custom).item.icon.customAssetId,undefined);
});
test('typed buttons preserve their action and normalize phone or web values',()=>{
 assert.equal(href({kind:'phone',value:'8 (928) 909-18-17'}),'tel:+79289091817');
 assert.equal(href({kind:'other_phone',value:'+74951234567'}),'tel:+74951234567');
 assert.equal(href({kind:'telegram',value:'t.me/person'}),'https://t.me/person');
 assert.equal(href({kind:'email',value:'a@example.test'}),'mailto:a@example.test');
 assert.equal(href({kind:'file',value:''},'/owned/file.pdf'),'/owned/file.pdf');
 assert.equal(icon('other_phone'),'phone');assert.equal(icon('other_social'),'website');
});
test('incomplete file and unsafe values do not create public buttons',()=>{
 for(const item of [{kind:'file',value:''},{kind:'phone',value:'abc'},{kind:'link',value:'javascript:alert(1)'},{kind:'unknown',value:'https://example.com'}])assert.equal(href(item),'');
});

test('network usernames and phone numbers become canonical contact links',()=>{
 assert.equal(normalize('whatsapp','+7 (928) 909-18-17'),'https://wa.me/79289091817');
 assert.equal(normalize('whatsapp','https://api.whatsapp.com/send?phone=79289091817'),'https://wa.me/79289091817');
 assert.equal(normalize('telegram','@person'),'https://t.me/person');
 assert.equal(normalize('telegram','person.t.me'),'https://t.me/person');
 assert.equal(normalize('instagram','person.name'),'https://www.instagram.com/person.name');
 assert.equal(normalize('vk','id123456'),'https://vk.com/id123456');
 assert.equal(normalize('youtube','@channel'),'https://www.youtube.com/@channel');
 assert.equal(href({kind:'phone',value:'89289091817',extension:'123'}),'tel:+79289091817;ext=123');
});

test('wrong social domains, incomplete Russian numbers and extension injection are rejected',()=>{
 for(const [kind,value]of [['telegram','hello world'],['vk','https://vk.com.evil.test/user'],['instagram','https://evil.test/person'],['phone','+79289091'],['whatsapp','https://evil.test/79289091817']])assert.equal(normalize(kind,value),'');
 assert.equal(href({kind:'phone',value:'89289091817',extension:'1;ext=2'}),'');
});
