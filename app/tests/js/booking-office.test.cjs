const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../../static/booking-office.js'),'utf8');
function setup(){
 class Element{
  constructor(){this.children=[];this.dataset={};this.events={};}
  append(node){this.children.push(node);}
  setAttribute(){}
  addEventListener(type,fn){this.events[type]=fn;}
  get options(){return this.children;}
  get value(){return this.current??this.children[0]?.value??'';}
  set value(value){this.current=value;}
  get selectedOptions(){return this.children.filter(option=>option.value===this.value);}
  focus(){this.focused=true;}
 }
 const option=(value,date)=>Object.assign(new Element(),{value,dataset:{date}});
 const slots=new Element();slots.append(option(''));slots.append(option('a','2026-12-10'));slots.append(option('b','2026-12-11'));
 let dateLabel;slots.closest=()=>({before:label=>dateLabel=label});
 const appointment=new Element(),submit={},transfer=new Element();transfer.elements={namedItem:name=>name==='slot'?slots:appointment};transfer.querySelector=()=>submit;
 const link=new Element();link.dataset.rescheduleId='appointment:2';const details={open:false};
 let submitted=0;const day=new Element();day.checkValidity=()=>true;day.value='2026-12-10';
 const form={classList:{add(){}},querySelector:()=>day,requestSubmit(){submitted++;}};
 const document={querySelector:selector=>selector==='.booking-day-filter'?form:transfer,querySelectorAll:()=>[link],createElement:()=>new Element(),getElementById:()=>details};
 vm.runInNewContext(source,{document,Set});
 return {slots,appointment,submit,transfer,link,details,day,get chooser(){return dateLabel.children[0];},get submitted(){return submitted;}};
}
test('moving between dates disables stale time choices and resets selection',()=>{
 const f=setup();assert.equal(f.slots.options[1].disabled,false);assert.equal(f.slots.options[2].disabled,true);
 f.slots.value='a';f.chooser.value='2026-12-11';f.chooser.events.change();
 assert.equal(f.slots.value,'');assert.equal(f.slots.options[1].disabled,true);assert.equal(f.slots.options[2].disabled,false);
});
test('transfer link opens the form for the chosen appointment revision',()=>{
 const f=setup();f.link.events.click();assert.equal(f.details.open,true);assert.equal(f.appointment.value,'appointment:2');assert.equal(f.appointment.focused,true);
 f.transfer.events.submit();assert.equal(f.submit.disabled,true);
});
test('valid schedule date submits the daily filter',()=>{
 const f=setup();f.day.events.change();assert.equal(f.submitted,1);f.day.value='';f.day.events.change();assert.equal(f.submitted,1);
});
