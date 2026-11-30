const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
test('repeat copies the nearest complete previous day, skips days off, and emits both times together',()=>{
 const events={},notifications=[],fields={},buttons=[],rows=[];
 const form={elements:{namedItem:name=>fields[name]},querySelectorAll:()=>rows,addEventListener:(type,fn)=>events[type]=fn};
 for(let day=0;day<7;day++){
  const button={addEventListener:(type,fn)=>button[type]=fn};buttons.push(button);rows.push({dataset:{workDay:String(day)},querySelector:()=>button});
  for(const part of ['open','close']){const name=`work_${day}_${part}`;fields[name]={name,value:'',dispatchEvent(event){notifications.push({type:event.type,day,open:fields[`work_${day}_open`].value,close:fields[`work_${day}_close`].value});events[event.type]?.({target:this});}};}
 }
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/card-work-editor.js'),'utf8'),{document:{getElementById:()=>form},Event:class{constructor(type){this.type=type;}}});
 const set=(day,open,close)=>{fields[`work_${day}_open`].value=open;fields[`work_${day}_close`].value=close;events.input({target:fields[`work_${day}_close`]});};
 assert(buttons.every(button=>button.disabled));
 set(0,'09:00','19:00');assert.equal(buttons[0].disabled,true);assert.equal(buttons[2].disabled,false);
 buttons[2].click();assert.equal(fields.work_2_open.value,'09:00');assert.equal(fields.work_2_close.value,'19:00');assert.equal(fields.work_1_open.value,'');
 assert.equal(notifications.length,4);assert(notifications.every(event=>event.open==='09:00'&&event.close==='19:00'));
 set(3,'20:00','02:00');buttons[4].click();assert.equal(fields.work_4_open.value,'20:00');assert.equal(fields.work_4_close.value,'02:00');
 set(3,'10:00','');buttons[4].click();assert.equal(fields.work_4_open.value,'09:00');assert.equal(fields.work_4_close.value,'19:00');
 set(0,'','');set(2,'','');set(4,'','');assert.equal(buttons[4].disabled,true);buttons[4].click();assert.equal(fields.work_4_open.value,'');
});
