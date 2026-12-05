const {test}=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync(require('node:path').join(__dirname,'../../static/card-chat-inbox.js'),'utf8');
test('an unchanged poll retries a failed read receipt without requiring another scroll',async()=>{
 const nodes=new Map(),intervals=new Map();let reads=0;
 const element=()=>({value:'',children:[],events:{},dataset:{},hidden:false,scrollHeight:100,clientHeight:100,scrollTop:0,
   addEventListener(type,fn){this.events[type]=fn;},append(el){this.children.push(el);},replaceChildren(){this.children=[];},querySelectorAll(){return [];},getClientRects(){return [{}];},setAttribute(){}});
 const get=selector=>{if(!nodes.has(selector))nodes.set(selector,element());return nodes.get(selector);};
 get('[data-owner-compose]').querySelector=selector=>get(selector==='textarea'?'compose-text':'send-button');
 const classes=new Set(),root={dataset:{threadBase:'/thread/',chatInbox:'/list'},querySelector:get,classList:{add:v=>classes.add(v),remove:v=>classes.delete(v),contains:v=>classes.has(v)}};
 const id='00000000-0000-0000-0000-000000000001';
 const C={node:element,sendStatus:()=>()=>{},error:()=>{},refreshDates:()=>{},statusLabels:{ACTIVE:'Переписка'},messages:()=>{},pollUrl:(url,state)=>url+(state?'?pollToken=same':''),
   async request(url,body){if(body?.operation==='read'){reads++;if(reads===1)throw Error('offline');return {unreadCount:0};}
     if(url.startsWith('/list'))return {threads:[],pages:1,page:1,unreadCount:1,unansweredCount:1};
     return url.includes('pollToken')?{unchanged:true}:{id,lastSeq:1,messages:[{seq:1,role:'VISITOR'}],unreadCount:1,status:'ACTIVE',needsReply:true};}};
 const document={hidden:false,querySelector:()=>root,addEventListener(){}};
 vm.runInNewContext(source,{document,window:{VisioooChat:C,addEventListener(){}},location:{search:'?thread='+id},URLSearchParams,Map,Set,setTimeout(){},setInterval:(fn,delay)=>intervals.set(delay,fn)});
 const settle=()=>new Promise(resolve=>setImmediate(resolve));await settle();assert.equal(reads,1);
 await intervals.get(3000)();await settle();assert.equal(reads,2);
 document.hidden=true;await intervals.get(3000)();assert.equal(reads,2);
});
