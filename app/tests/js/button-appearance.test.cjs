const {test}=require('node:test'),assert=require('node:assert/strict');
const {apply}=require('../../static/button-appearance.js');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
test('changing button appearance clears obsolete properties on reset and preserves action attributes',()=>{
 const el={dataset:{},href:'/c/example/contact.vcf',style:{values:{},setProperty(k,v){this.values[k]=v;},removeProperty(k){delete this.values[k];}}};
 apply(el,{variant:'outline',textColor:'#123456',radius:24,padding:16,shadow:true,fontSize:18,textWrap:'nowrap'});
 assert.equal(el.dataset.buttonVariant,'outline');assert.equal(el.style.values['--custom-button-radius'],'24px');
 assert.equal(el.style.values['--custom-button-text'],'#123456');assert.equal(el.href,'/c/example/contact.vcf');
 assert.equal(el.style.values['--custom-button-font-size'],'18px');assert.equal(el.dataset.buttonTextWrap,'nowrap');
 apply(el,{});assert.equal(el.dataset.customButton,'false');assert.deepEqual(el.style.values,{});
 apply(el,{fontSize:20,textWrap:'nowrap'});assert.equal(el.dataset.customButton,'false');assert.equal(el.dataset.buttonFontSize,'true');
 apply(el,{variant:'glass',glassOpacity:24,glassBlur:18});
 assert.equal(el.dataset.buttonVariant,'glass');assert.equal(el.style.values['--custom-button-glass-opacity'],'24%');assert.equal(el.style.values['--custom-button-glass-blur'],'18px');
 apply(el,{});assert.deepEqual(el.style.values,{});assert.equal(el.href,'/c/example/contact.vcf');
 apply(el,{backgroundOpacity:35});assert.equal(el.dataset.backgroundOpacity,'35');assert.equal(el.dataset.customButton,'false');
 apply(el,{});assert.equal(el.dataset.backgroundOpacity,undefined);
});

test('the shared action editor opens, saves its label and accepts library icon changes',async()=>{
 class Node{
  constructor(tag='div'){this.tag=tag;this.children=[];this.dataset={};this.attrs={};this.events={};this.value='';this.textContent='';this.style={setProperty(){},removeProperty(){}};this.classList={contains:()=>false,remove(){}};}
  setAttribute(key,value){this.attrs[key]=value;}
  append(...els){this.children.push(...els);}
  prepend(el){this.children.unshift(el);}
  replaceChildren(...els){this.children=els;}
  addEventListener(type,fn){(this.events[type]??=[]).push(fn);}
  dispatchEvent(event){for(const fn of this.events[event.type]||[])fn(event);}
  async fire(type){for(const fn of this.events[type]||[])await fn({target:this});}
  querySelectorAll(){return [];}
  querySelector(){return null;}
  cloneNode(){return new Node(this.tag);}
  showModal(){this.open=true;}
  close(){this.open=false;}
 }
 const form=new Node('form'),card=new Node(),editor=new Node(),save=new Node('span'),saveLabel=new Node('span'),primary=new Node('a'),primaryLabel=new Node('span');
 saveLabel.textContent='Сохранить контакт';editor.dataset.cardId='card-id';
 const source={value:'{}',dispatchEvent:event=>form.dispatchEvent(event)},csrf={value:'csrf'},fields={button_settings:source,csrfmiddlewaretoken:csrf,action_label:{value:''}};
 form.elements={namedItem:name=>fields[name]};
 card.querySelector=selector=>({'.contact-save':save,'[data-save-label]':saveLabel,'[data-primary-action] a':primary,'[data-primary-label]':primaryLabel})[selector]||null;
 const document={getElementById:()=>form,createElement:tag=>new Node(tag),querySelector:selector=>selector==='.editor'?editor:selector.startsWith('script')?{src:'https://example.test/static/card-action-buttons.hash.js'}:card};
 let picked;
 const window={CardTypography:{refresh(){}},ButtonIcon:{defaults:{enabled:true},create:()=>new Node('i'),apply(){}},IconSettings:{async open(options){picked=options;options.onChange({source:'library',name:'lucide:scale',position:'top',colorMode:'theme'});}}};
 const context={window,document,URL,Event:class{constructor(type){this.type=type;}},getComputedStyle:()=>({getPropertyValue:()=> '#2457db'})};
 for(const file of ['button-appearance.js','card-action-buttons.js'])vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static',file),'utf8'),context);
 window.CardActionButtons.open('save');
 const dialog=form.children[0],caption=dialog.children.find(el=>el.attrs['aria-label']==='Название кнопки');
 assert.equal(dialog.open,true);assert.equal(caption.value,'Сохранить контакт');
 assert.equal(caption.tag,'textarea');caption.value='Сохранить\nконтакт';await caption.fire('input');assert.equal(JSON.parse(source.value).save.label,'Сохранить\nконтакт');
 caption.value='Контакты адвоката';await caption.fire('input');
 assert.equal(JSON.parse(source.value).save.label,'Контакты адвоката');assert.equal(saveLabel.textContent,'Контакты адвоката');
 await dialog.children.find(el=>el.textContent==='Выбрать и настроить значок').fire('click');
 assert.equal(picked.uploadUrl,'/app/cards/card-id/icons/upload');assert.equal(picked.csrf,'csrf');
 assert.equal(JSON.parse(source.value).save.icon.position,'top');
 const panel=dialog.children.find(el=>el.className==='button-appearance-controls');
 const transparency=panel.children.find(el=>el.children.some(child=>child.attrs['aria-label']==='Прозрачность фона')).children.find(el=>el.attrs['aria-label']==='Прозрачность фона');
 transparency.value='75';await transparency.fire('input');assert.equal(JSON.parse(source.value).save.style.backgroundOpacity,25);
 const variant=panel.children[1].children[0],glass=panel.children.find(el=>el.className==='button-glass-controls');
 assert.equal(glass.hidden,true);variant.value='glass';await variant.fire('change');assert.equal(glass.hidden,false);
 const blur=glass.children[1].children[0];blur.value='20';await blur.fire('input');assert.equal(JSON.parse(source.value).save.style.glassBlur,20);
 const color=panel.children.find(el=>el.className==='button-appearance-color').children[1];
 color.value='#112233';await color.fire('input');
 assert.equal(JSON.parse(source.value).save.style.backgroundColor,'#112233');
 const font=panel.children.find(el=>el.children.some(child=>child.attrs['aria-label']==='Размер текста')).children.find(el=>el.attrs['aria-label']==='Размер текста');
 font.value='18';await font.fire('input');assert.equal(JSON.parse(source.value).save.style.fontSize,18);
});
