const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require.resolve('../../static/card-builder.js'),'utf8');
const saveFunction=source.slice(source.indexOf('  function saveIconSelection('),source.indexOf('  async function openIconSettings('));
function setup(){
 const buttons=[{kind:'telegram',value:'https://t.me/example',label:'Telegram',icon:{source:'library',name:'lucide:star',size:22}}];
 const petals=[{kind:'link',value:'https://example.test',label:'Site'}],layout={buttons:{0:{shape:'icon',iconSize:22,height:22,cells:{width:2,height:1}}}},field={value:''};
 let saved=null,previews=0;
 const state={editing:0,editingDaisy:false,structuredClone,activeItems:()=>state.editingDaisy?petals:buttons,editor:{querySelector:()=>({})},window:{CardLayout:{get:()=>layout}},field:()=>field,persist:()=>{saved=JSON.parse(JSON.stringify(state.activeItems()));},previewIcon:()=>previews++};
 const save=vm.runInNewContext('('+saveFunction+')',state);
 return {state,buttons,petals,layout,field,save,get saved(){return saved;},get previews(){return previews;}};
}
test('confirmed SVG selection is stored immediately without confirming the parent button dialog',()=>{
 const f=setup(),icon={source:'custom',customAssetId:'3dfec7cb-e6f3-4f4b-9b82-d6f84631504c',size:36,colorMode:'brand'};
 f.save(icon);
 assert.deepEqual(f.saved[0].icon,icon);assert.deepEqual(f.buttons[0].icon,icon);
 assert.equal(f.saved[0].value,'https://t.me/example');assert.equal(f.saved[0].label,'Telegram');
 assert.equal(JSON.parse(f.field.value).buttons[0].iconSize,36);assert.equal(f.layout.buttons[0].height,36);assert.deepEqual(f.layout.buttons[0].cells,{width:2,height:1});
 icon.source='auto';assert.equal(f.saved[0].icon.source,'custom');assert.equal(f.buttons[0].icon.source,'custom');assert.equal(f.previews,1);
});
test('cancel restores the original icon, new contacts stay drafts and daisy icons keep their own settings',()=>{
 const f=setup(),original=structuredClone(f.buttons[0].icon);
 f.save({source:'custom',size:36,customAssetId:'uploaded'});f.save(original);assert.deepEqual(f.saved[0].icon,original);assert.equal(f.layout.buttons[0].iconSize,22);
 f.save(null);assert.equal('icon' in f.saved[0],false);
 f.state.editing=-1;f.save({source:'custom',customAssetId:'pending',size:24});assert.equal(f.buttons.length,1);assert.equal(f.previews,3);
 f.state.editing=0;f.state.editingDaisy=true;const geometry=JSON.stringify(f.layout);f.save({source:'custom',customAssetId:'petal',size:28});assert.equal(f.saved[0].icon.customAssetId,'petal');assert.equal(JSON.stringify(f.layout),geometry);
});
