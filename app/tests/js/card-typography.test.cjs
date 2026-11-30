const {test}=require('node:test'),assert=require('node:assert/strict');
const {colorRange,remap,removeIndex}=require('../../static/card-typography.js');

test('coloring one letter splits an existing range and merges identical neighbors',()=>{
 const red='#aa0000',blue='#0000aa';
 let runs=colorRange([],0,5,red);
 runs=colorRange(runs,2,3,blue);
 assert.deepEqual(runs,[{start:0,end:2,color:red},{start:2,end:3,color:blue},{start:3,end:5,color:red}]);
 assert.deepEqual(colorRange(runs,2,3,red),[{start:0,end:5,color:red}]);
});
test('new colors overwrite only the selected text and do not mutate undo snapshots',()=>{
 const before=[{start:1,end:4,color:'#123456'},{start:6,end:9,color:'#654321'}],saved=structuredClone(before);
 assert.deepEqual(colorRange(before,3,7,'#abcdef'),[{start:1,end:3,color:'#123456'},{start:3,end:7,color:'#abcdef'},{start:7,end:9,color:'#654321'}]);
 assert.deepEqual(before,saved);
});
test('ranges follow Unicode code points when text changes before or within styled words',()=>{
 const runs=[{start:2,end:5,color:'#123456'}];
 assert.deepEqual(remap(runs,'Я 😀мир','Да Я 😀мир'),[{start:5,end:8,color:'#123456'}]);
 assert.deepEqual(remap([{start:0,end:3,color:'#123456'}],'мир','мXир'),[{start:0,end:1,color:'#123456'},{start:2,end:4,color:'#123456'}]);
 assert.deepEqual(remap(runs,'Я 😀мир',''),[]);
});
test('deleting a button shifts its formatting while preserving unrelated text',()=>{
 const fields={'name':{font:'lora'},'button.0':{color:'#111111'},'button.1':{color:'#222222'},'button.2':{align:'right'},'daisy.0':{color:'#333333'}};
 assert.deepEqual(removeIndex(fields,'button',1),{name:{font:'lora'},'button.0':{color:'#111111'},'button.1':{align:'right'},'daisy.0':{color:'#333333'}});
});
