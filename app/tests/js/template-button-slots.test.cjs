const {test}=require('node:test');
const assert=require('node:assert/strict');
const {render,href}=require('../../static/card-buttons.js');

test('empty template slots are visible for editing and omitted on public cards',()=>{
  const oldDocument=global.document,oldLocation=global.location;
  const element=()=>({dataset:{},children:[],classList:{add(){}},append(...items){this.children.push(...items);},setAttribute(){}});
  global.document={createElement:element};global.location={href:'https://example.test/static/card-buttons.js'};
  const makeCard=editing=>{
    const target={...element(),replaceChildren(){this.children=[];},get childElementCount(){return this.children.length;},closest(){return null;}};
    return {target,dataset:{},closest(){return editing?{}:null;},querySelector(selector){return selector==='.contact-actions'?target:null;}};
  };
  try{
    const item={kind:'phone',label:'Позвонить',value:''};
    const editor=makeCard(true);render(editor,[item]);
    assert.equal(editor.target.children.length,1);
    assert.equal(editor.target.children[0].href,'#');
    assert.equal(editor.target.children[0].dataset.layoutButton,'0');
    const published=makeCard(false);render(published,[item]);
    assert.equal(published.target.children.length,0);
    assert.equal(published.target.hidden,true);
    assert.equal(href(item),'');
    render(editor,[{kind:'link',label:'Unsafe',value:'javascript:alert(1)'}]);
    assert.equal(editor.target.children.length,1);
    assert.equal(editor.target.children[0].href,'#');
    assert.equal(editor.target.children[0].dataset.incompleteTarget,'true');
    render(published,[{kind:'link',label:'Unsafe',value:'javascript:alert(1)'}]);
    assert.equal(published.target.children.length,0);
    for(const value of ['+7','+7928','abc']){
      render(editor,[{kind:'phone',label:'Позвонить',value}]);
      assert.equal(editor.target.children[0].href,'#');
      render(published,[{kind:'phone',label:'Позвонить',value}]);
      assert.equal(published.target.children.length,0);
    }
  }finally{global.document=oldDocument;global.location=oldLocation;}
});
