const {test}=require('node:test'),assert=require('node:assert/strict');
const {colorRange,styleRange,remap,removeIndex}=require('../../static/card-typography.js');

test('links can be applied and removed on selected Unicode ranges without erasing text styles',()=>{
 let runs=styleRange([{start:0,end:5,fontWeight:'bold'}],1,4,{href:'https://example.com/course'});
 assert.deepEqual(runs,[{start:0,end:1,fontWeight:'bold'},{start:1,end:4,fontWeight:'bold',href:'https://example.com/course'},{start:4,end:5,fontWeight:'bold'}]);
 runs=styleRange(runs,1,4,{href:null});assert.deepEqual(runs,[{start:0,end:5,fontWeight:'bold'}]);
 assert.deepEqual(styleRange([{start:1,end:4,href:'https://example.com'}],1,4,{href:null}),[]);
});

test('overlapping font size, weight, italic and color edits preserve independent character styles',()=>{
 let runs=styleRange([],1,5,{fontWeight:'bold'});
 runs=styleRange(runs,2,4,{fontStyle:'italic',fontSize:24});
 runs=colorRange(runs,3,6,'#123456');
 assert.deepEqual(runs,[{start:1,end:2,fontWeight:'bold'},
  {start:2,end:3,fontWeight:'bold',fontStyle:'italic',fontSize:24},
  {start:3,end:4,fontWeight:'bold',fontStyle:'italic',fontSize:24,color:'#123456'},
  {start:4,end:5,fontWeight:'bold',color:'#123456'},{start:5,end:6,color:'#123456'}]);
 const next=styleRange(runs,2,4,{fontWeight:'normal'});
 assert.equal(next.find(run=>run.start===3).fontStyle,'italic');
 assert.equal(next.find(run=>run.start===3).fontWeight,'normal');
 assert.equal(runs.find(run=>run.start===3).fontWeight,'bold');
 assert.deepEqual(remap([{start:2,end:3,fontSize:30,fontStyle:'italic'}],'Я 😀юрист','Да Я 😀юрист'),[{start:5,end:6,fontSize:30,fontStyle:'italic'}]);
});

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
