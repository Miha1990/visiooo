const {test}=require('node:test');
const assert=require('node:assert/strict');
const {History}=require('../../static/editor-history.js');
test('undo and redo restore complete draft states including tile geometry',()=>{
 const initial=JSON.stringify({name:'Анна',buttons:[{label:'Телефон'}],layout:{width:1,height:1}});
 const resized=JSON.stringify({name:'Анна',buttons:[{label:'Телефон'}],layout:{width:2,height:2}});
 const history=new History(initial);history.push(resized);history.push(JSON.stringify({name:'Анна',buttons:[]}));
 assert.equal(history.move(-1),resized);assert.equal(history.move(-1),initial);assert.equal(history.move(-1),null);
 assert.equal(history.move(1),resized);
});
test('a new action after undo removes the abandoned redo branch',()=>{
 const history=new History('A');history.push('B');history.push('C');history.move(-1);history.push('D');
 assert.equal(history.canRedo,false);assert.equal(history.move(-1),'B');assert.equal(history.move(1),'D');
});
test('saving resets history and repeated states do not create extra steps',()=>{
 const history=new History('A');history.push('A');assert.equal(history.canUndo,false);
 history.push('B');history.reset('B');assert.equal(history.canUndo,false);assert.equal(history.canRedo,false);
});
test('history retains the latest 50 actions',()=>{
 const history=new History('0');for(let i=1;i<=80;i++)history.push(String(i));
 for(let i=79;i>=30;i--)assert.equal(history.move(-1),String(i));assert.equal(history.move(-1),null);
});
