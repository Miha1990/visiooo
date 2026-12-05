/* Local draft history. Server versions and uploaded files are never rolled back. */
((root,factory)=>{
  const api=factory();if(typeof module==='object')module.exports=api;else{root.EditorHistory=api;document.addEventListener('DOMContentLoaded',()=>api.mount());}
})(typeof window==='object'?window:globalThis,()=>{
  class History{
    constructor(value){this.reset(value);}
    reset(value){this.entries=[value];this.index=0;}
    push(value){if(value===this.entries[this.index])return;this.entries.splice(this.index+1);this.entries.push(value);if(this.entries.length>51)this.entries.shift();this.index=this.entries.length-1;}
    get canUndo(){return this.index>0;}
    get canRedo(){return this.index<this.entries.length-1;}
    move(delta){const next=this.index+delta;if(next<0||next>=this.entries.length)return null;this.index=next;return this.entries[next];}
  }
  function mount(){
    const form=document.getElementById('editor-form'),editor=form?.closest('.editor'),undo=editor?.querySelector('[data-editor-undo]'),redo=editor?.querySelector('[data-editor-redo]');if(!undo||!redo)return;
    const controls=()=>[...form.elements].filter(el=>el.name&&!['csrfmiddlewaretoken','draft_version','address_confirmed'].includes(el.name)&&!['file','submit','button','reset'].includes(el.type));
    const snapshot=()=>JSON.stringify(controls().map(el=>({name:el.name,value:el.value,checked:el.checked})));
    const history=new History(snapshot());let restoring=false,timer;
    const paint=()=>{undo.disabled=!history.canUndo;redo.disabled=!history.canRedo;};
    const flush=()=>{clearTimeout(timer);if(!restoring)history.push(snapshot());paint();};
    const schedule=event=>{
      if(restoring)return;clearTimeout(timer);
      const typing=event.type==='input'&&(event.target.isContentEditable||event.target.tagName==='TEXTAREA'||['text','url','email','tel','search','number'].includes(event.target.type));
      timer=setTimeout(flush,typing?600:0);
    };
    for(const type of ['input','change'])form.addEventListener(type,schedule);
    // Finish the previous action before a new button action begins.
    editor.addEventListener('click',flush,true);
    form.addEventListener('focusout',()=>{if(!restoring)flush();});
    function move(delta){
      if(form.inert||restoring)return;flush();const value=history.move(delta);if(value===null)return;
      restoring=true;form.dataset.restoring='true';
      try{
        editor.querySelectorAll('dialog[open]').forEach(dialog=>dialog.close());
        const values=JSON.parse(value),fields=controls(),changed=[];
        for(const entry of values){const el=fields.find(field=>field.name===entry.name);if(!el)continue;fields.splice(fields.indexOf(el),1);
          if(el.value!==entry.value||el.checked!==entry.checked)changed.push(el);el.value=entry.value;if(entry.checked!==undefined)el.checked=entry.checked;el.setCustomValidity?.('');}
        const card=editor.querySelector('.contact-card'),layout=form.elements.namedItem('layout_data');
        if(card&&layout)window.CardLayout?.set(card,JSON.parse(layout.value||'{}'));
        form.dispatchEvent(new Event('card:restore'));
        for(const el of changed){el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));}
        form.dispatchEvent(new Event('input',{bubbles:true}));
      }finally{delete form.dataset.restoring;restoring=false;paint();}
    }
    undo.addEventListener('click',()=>move(-1));redo.addEventListener('click',()=>move(1));
    document.addEventListener('keydown',event=>{
      if(!(event.ctrlKey||event.metaKey)||event.altKey||event.target.closest('input,textarea,select,[contenteditable=true]'))return;
      const key=event.key.toLowerCase();if(key==='z'||key==='y'){event.preventDefault();move(key==='y'||event.shiftKey?1:-1);}
    });
    // A server save may permanently remove media. Start a new safe history there.
    for(const type of ['card:saved','card:media-saved'])form.addEventListener(type,()=>{clearTimeout(timer);history.reset(snapshot());paint();});
    paint();
  }
  return {History,mount};
});
