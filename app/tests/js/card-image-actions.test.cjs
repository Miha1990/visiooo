const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function fixture(){
 let click,collapsed=true;const editor={dataset:{view:'preview'}},target={id:'',hidden:false,classList:{contains:()=>collapsed}},buttons=[];
 const card={querySelector:selector=>selector==='[data-layout-block="text-1234abcd"]'?target:null,querySelectorAll:()=>buttons,events:{},addEventListener(name,fn){this.events[name]=fn;}};
 const make=key=>{const el={dataset:{imageBlockTarget:key},attrs:{},setAttribute(name,value){this.attrs[name]=value;},closest:selector=>selector==='.editor'?editor:card};buttons.push(el);return el;};
 const first=make('text-1234abcd'),second=make('text-1234abcd'),missing=make('text-deadbeef'),calls=[];
 const window={CardBlockSettings:{toggle(card,key){calls.push(key);collapsed=!collapsed;card.events['card:block-toggled']();}}};
 const document={querySelectorAll:()=>[card],addEventListener(name,fn){if(name==='click')click=fn;}};
 vm.runInNewContext(fs.readFileSync(require.resolve('../../static/card-image-actions.js'),'utf8'),{window,document});
 return {editor,target,first,second,missing,calls,click:button=>click({target:{closest:()=>button},preventDefault(){},stopPropagation(){}})};
}
test('photo buttons share expanded state and missing targets stay disabled',()=>{
 const f=fixture();assert.equal(f.first.attrs['aria-expanded'],'false');assert.equal(f.missing.disabled,true);
 f.click(f.first);assert.deepEqual(f.calls,['text-1234abcd']);assert.equal(f.first.attrs['aria-expanded'],'true');assert.equal(f.second.attrs['aria-expanded'],'true');
 assert.equal(f.first.attrs['aria-controls'],f.target.id);
 f.click(f.second);assert.equal(f.first.attrs['aria-expanded'],'false');
});
test('editing a photo does not execute its action; preview mode executes it',()=>{
 const f=fixture();f.editor.dataset.view='edit';f.click(f.first);assert.equal(f.calls.length,0);
 f.editor.dataset.view='preview';f.click(f.first);assert.equal(f.calls.length,1);
});
