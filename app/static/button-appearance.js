/* Shared appearance controls for contact buttons, save contact and the main action. */
(function(root,factory){const api=factory();if(typeof module==='object')module.exports=api;else root.ButtonAppearance=api;})(typeof window==='object'?window:globalThis,function(){
 const names={backgroundColor:'background',textColor:'text',borderColor:'border',borderWidth:'border-width',radius:'radius',padding:'padding',fontSize:'font-size',glassOpacity:'glass-opacity',glassBlur:'glass-blur'};
 function apply(el,style={}){
  el.dataset.customButton=String(Object.keys(style).some(key=>!['fontSize','textWrap'].includes(key)));el.dataset.buttonVariant=style.variant||'filled';
  el.dataset.buttonTextWrap=style.textWrap||'auto';el.dataset.buttonFontSize=String(style.fontSize!==undefined);
  for(const [key,name]of Object.entries(names)){
   if(style[key]!==undefined)el.style.setProperty('--custom-button-'+name,style[key]+(['borderWidth','radius','padding','fontSize','glassBlur'].includes(key)?'px':key==='glassOpacity'?'%':''));
   else el.style.removeProperty('--custom-button-'+name);
  }
  if(style.shadow!==undefined)el.style.setProperty('--custom-button-shadow',style.shadow?'0 4px 16px #0002':'none');else el.style.removeProperty('--custom-button-shadow');
 }
 function controls(onChange){
  const el=document.createElement('fieldset');el.className='button-appearance-controls';
  const node=(tag,text)=>{const e=document.createElement(tag);if(text)e.textContent=text;return e;};
  el.append(node('legend','Внешний вид кнопки'));
  let value={};const inputs=[];
  const emit=()=>onChange?.({...value});
  const variant=node('select');variant.setAttribute('aria-label','Вид кнопки');
  for(const [key,text]of [['','Как в оформлении'],['filled','С заливкой'],['outline','Контурная'],['plain','Без фона и рамки'],['glass','Стекло']]){const o=node('option',text);o.value=key;variant.append(o);}
  const label=node('label','Вид кнопки');label.append(variant);el.append(label);
  variant.addEventListener('change',()=>{if(variant.value)value.variant=variant.value;else delete value.variant;syncGlass();emit();});
  inputs.push(()=>variant.value=value.variant||'');
  const glass=node('div');glass.className='button-glass-controls';el.append(glass);
  function syncGlass(){glass.hidden=value.variant!=='glass';}
  for(const [key,title,max,fallback,unit]of [['glassOpacity','Плотность стекла',100,18,'%'],['glassBlur','Размытие под стеклом',40,14,' px']]){
   const row=node('label',title),input=node('input'),out=node('output');input.type='range';input.min=0;input.max=max;input.step=1;input.setAttribute('aria-label',title);row.append(input,out);glass.append(row);
   input.addEventListener('input',()=>{value[key]=Number(input.value);out.textContent=input.value+unit;emit();});inputs.push(()=>{input.value=value[key]??fallback;out.textContent=input.value+unit;});
  }
  glass.append(node('p','Эффект стекла лучше виден поверх фотографии или цветного фона. Текст остаётся непрозрачным.'));inputs.push(syncGlass);
  const textWrap=node('select');textWrap.setAttribute('aria-label','Перенос текста');
  for(const [key,text]of [['auto','Автоматически'],['nowrap','В одну строку'],['wrap','С переносом']]){const option=node('option',text);option.value=key;textWrap.append(option);}
  const wrapLabel=node('label','Перенос текста');wrapLabel.append(textWrap);el.append(wrapLabel);
  textWrap.addEventListener('change',()=>{value.textWrap=textWrap.value;emit();});inputs.push(()=>textWrap.value=value.textWrap||'auto');
  const fontLabel=node('label','Размер текста'),font=node('input'),fontValue=node('output');font.type='range';font.min=8;font.max=48;font.step=1;font.setAttribute('aria-label','Размер текста');fontLabel.append(font,fontValue);el.append(fontLabel);
  font.addEventListener('input',()=>{value.fontSize=Number(font.value);fontValue.textContent=font.value+' px';emit();});inputs.push(()=>{font.value=value.fontSize??14;fontValue.textContent=value.fontSize===undefined?'Как в оформлении':font.value+' px';});
  for(const [key,title,fallback]of [['backgroundColor','Цвет фона','#2457db'],['textColor','Цвет текста','#ffffff'],['borderColor','Цвет рамки','#2457db']]){
   const row=node('div'),check=node('input'),color=node('input'),caption=node('label',title);row.className='button-appearance-color';check.type='checkbox';check.setAttribute('aria-label','Свой '+title.toLowerCase());color.type='color';color.setAttribute('aria-label',title);caption.prepend(check);row.append(caption,color);el.append(row);
   check.addEventListener('change',()=>{if(check.checked)value[key]=color.value;else delete value[key];emit();});
   color.addEventListener('input',()=>{check.checked=true;value[key]=color.value;emit();});
   inputs.push(()=>{check.checked=value[key]!==undefined;color.value=value[key]||fallback;});
  }
  for(const [key,title,max,fallback]of [['radius','Скругление',180,14],['borderWidth','Толщина рамки',8,1],['padding','Внутренние отступы',40,12]]){
   const row=node('label',title),input=node('input'),out=node('output');input.type='range';input.min=0;input.max=max;input.step=1;input.setAttribute('aria-label',title);row.append(input,out);el.append(row);
   input.addEventListener('input',()=>{value[key]=Number(input.value);out.textContent=input.value+' px';emit();});inputs.push(()=>{input.value=value[key]??fallback;out.textContent=input.value+' px';});
  }
  const shadow=node('input'),shadowLabel=node('label','Тень');shadow.type='checkbox';shadowLabel.prepend(shadow);el.append(shadowLabel);shadow.addEventListener('change',()=>{value.shadow=shadow.checked;emit();});inputs.push(()=>shadow.checked=Boolean(value.shadow));
  const reset=node('button','Сбросить оформление');reset.type='button';reset.addEventListener('click',()=>{set({});emit();});el.append(reset);
  function set(style={}){value={...style};inputs.forEach(update=>update());}
  set();return {element:el,set,get:()=>({...value})};
 }
 return {apply,controls};
});
