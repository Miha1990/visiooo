const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');const vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../../static/client-editor.js'),'utf8');
function setup(reply){
 const group={tagName:'DETAILS',open:false,parentElement:null};
 const name={value:'Анна',type:'text',parentElement:group,setCustomValidity(v){this.validityMessage=v;},focus(){this.focused=true;}};
 const version={value:'1'},uploadVersion={value:'1'},events={},windowEvents={};let calls=0,submissions=0,notice=null;
 const form={action:'/edit',elements:{namedItem:key=>({name,draft_version:version})[key]},addEventListener:(key,fn)=>events[key]=fn,
  querySelector:()=>notice,prepend:node=>notice=node,dispatchEvent:event=>{events[event.type]?.(event);},checkValidity:()=>true,inert:false};
 const button={disabled:false};
 const upload={hasAttribute:key=>key==='data-ajax-media'&&Boolean(upload.ajaxMedia),dispatchEvent:event=>{upload.lastEvent=event;},addEventListener:(key,fn)=>upload[key]=fn,requestSubmit(submitter){submissions++;upload.submit({submitter,preventDefault(){throw Error('Approved native submission must proceed');}});}};
 const status={dataset:{}},saveButton={addEventListener:(key,fn)=>saveButton[key]=fn};
 const editor={querySelector:selector=>selector==='[data-save-status]'?status:saveButton,querySelectorAll:selector=>selector.startsWith('input')?[version,uploadVersion]:[upload]};form.closest=()=>editor;
 class FormData{constructor(){this.entries=[['name',name.value],['draft_version',version.value]];}[Symbol.iterator](){return this.entries[Symbol.iterator]();}}
 const document={getElementById:()=>form,createElement:()=>({dataset:{},setAttribute(){},scrollIntoView(){}})};
 const window={addEventListener:(key,fn)=>windowEvents[key]=fn};
 class CustomEvent extends Event{constructor(type,options){super(type);this.detail=options?.detail;}}
 vm.runInNewContext(source,{document,window,FormData,WeakSet,Event,CustomEvent,queueMicrotask,location:{href:'/edit'},fetch:async()=>{calls++;return reply();}});
 const submit=()=>{let prevented=false;const promise=upload.submit({submitter:button,preventDefault(){prevented=true;}});return {promise,get prevented(){return prevented;}};};
 return {form,name,version,upload,uploadVersion,button,group,submit,events,windowEvents,status,saveButton,get calls(){return calls;},get submissions(){return submissions;},get notice(){return notice;}};
}

test('a later submit cancellation keeps the unsaved-changes guard active',async()=>{
 const f=setup(()=>{});f.name.value='Несохранённое имя';
 const event={defaultPrevented:false};f.events.submit(event);event.defaultPrevented=true;await Promise.resolve();
 let blocked=false;f.windowEvents.beforeunload({preventDefault(){blocked=true;}});assert.equal(blocked,true);
});

test('editor exit detects changed, reverted and pending builder data',async()=>{
 const f=setup(()=>({ok:true,json:async()=>({version:2})}));
 const original=f.name.value;
 assert.equal(f.form.hasUnsavedChanges(),false);
 f.name.value='Updated name';assert.equal(f.form.hasUnsavedChanges(),true);
 f.name.value=original;assert.equal(f.form.hasUnsavedChanges(),false);
 f.form.dataset={pendingBuilder:'true'};assert.equal(f.form.hasUnsavedChanges(),true);
 await f.form.saveForPublication();assert.equal(f.form.hasUnsavedChanges(),false);
});
test('save without leaving reports pending, saving and saved states',async()=>{
 let resolve;const f=setup(()=>new Promise(r=>resolve=r));
 assert.equal(f.status.dataset.state,'saved');assert.equal(f.saveButton.disabled,true);
 f.name.value='Новое имя';f.events.input({target:f.name});await Promise.resolve();
 assert.equal(f.status.dataset.state,'dirty');assert.equal(f.saveButton.disabled,false);
 const saving=f.saveButton.click();assert.equal(f.status.dataset.state,'saving');assert.equal(f.saveButton.disabled,true);
 resolve({ok:true,json:async()=>({version:2})});await saving;
 assert.equal(f.status.dataset.state,'saved');assert.equal(f.version.value,2);assert.equal(f.submissions,0);
});
test('failed save keeps edits and allows retry without leaving',async()=>{
 let fails=true;const f=setup(()=>{if(fails)throw Error('offline');return {ok:true,json:async()=>({version:2})};});
 f.name.value='Правки';await f.saveButton.click();assert.equal(f.status.dataset.state,'error');assert.equal(f.name.value,'Правки');assert.equal(f.saveButton.disabled,false);
 // The actual DOM notice can be removed after the successful retry.
 f.notice.remove=()=>{};fails=false;await f.saveButton.click();assert.equal(f.status.dataset.state,'saved');
});
test('publication saves a newly activated builder layout even without other field edits',async()=>{
 const f=setup(()=>({ok:true,json:async()=>({version:2})}));f.form.dataset={pendingBuilder:'true'};f.upload.action='/publish';
 const action=f.submit();assert.equal(action.prevented,true);await action.promise;
 assert.equal(f.calls,1);assert.equal(f.version.value,2);assert.equal(f.form.dataset.pendingBuilder,undefined);assert.equal(f.submissions,1);
});
test('upload waits for text save and submits with the returned draft version',async()=>{
 let resolve;const f=setup(()=>new Promise(r=>resolve=r));f.name.value='Новый клиент';
 const action=f.submit();assert.equal(action.prevented,true);assert.equal(f.submissions,0);assert.equal(f.form.inert,true);
 resolve({ok:true,json:async()=>({version:2})});await action.promise;
 assert.equal(f.calls,1);assert.equal(f.submissions,1);assert.equal(f.version.value,2);assert.equal(f.uploadVersion.value,2);assert.equal(f.form.inert,false);
});
test('validation failure keeps entered data and file upload pending',async()=>{
 const f=setup(()=>({ok:false,json:async()=>({errors:{name:[{message:'Исправьте имя'}]}})}));f.name.value='Новый клиент';
 await f.submit().promise;
 assert.equal(f.submissions,0);assert.equal(f.name.value,'Новый клиент');assert.equal(f.name.validityMessage,'Исправьте имя');assert.equal(f.group.open,true);assert.equal(f.name.focused,true);
 assert.equal(f.button.disabled,false);assert.equal(f.version.value,'1');
 assert.equal(f.upload.lastEvent.type,'card:submit-failed');
});
test('unchanged content uploads directly, while unsaved navigation is guarded',async()=>{
 const f=setup(()=>{throw Error('No save needed');});await f.submit().promise;assert.equal(f.calls,0);
 const g=setup(()=>{});g.name.value='Изменено';let blocked=false;g.windowEvents.beforeunload({preventDefault(){blocked=true;}});assert.equal(blocked,true);
});

test('canceling an address change prevents autosave and the pending upload',async()=>{
 const f=setup(()=>{throw Error('Canceled address must not be saved');});f.name.value='Изменено';
 let confirmations=0;f.form.confirmAddress=()=>{confirmations++;return false;};
 const action=f.submit();await action.promise;
 assert.equal(action.prevented,true);assert.equal(confirmations,1);assert.equal(f.calls,0);assert.equal(f.submissions,0);assert.equal(f.form.inert,false);
});
test('an asynchronous media save keeps later unsaved text navigation guarded',async()=>{
 const f=setup(()=>{throw Error('No text save needed');});f.upload.ajaxMedia=true;await f.submit().promise;
 f.name.value='Новая правка после перестановки фото';let blocked=false;f.windowEvents.beforeunload({preventDefault(){blocked=true;}});assert.equal(blocked,true);
});
