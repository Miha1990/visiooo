/* Address suggestions and a movable pin. Coordinates remain an implementation detail. */
(() => {
  const point=place=>Number.isFinite(place.latitude)&&Number.isFinite(place.longitude);
  const helpers=new Set();
  new MutationObserver(()=>{for(const helper of helpers)if(!helper.box.isConnected){helper.dispose();helpers.delete(helper);}}).observe(document.body,{childList:true,subtree:true});
  function mount(input,parent,location=()=>({address:input.value.trim()}),save=()=>{}) {
    const node=(tag,cls,text)=>{const el=document.createElement(tag);el.className=cls;if(text)el.textContent=text;return el;};
    const box=node('div','map-address-helper'),suggestions=node('div','map-address-suggestions'),show=node('button','button secondary','Выбрать точку на карте'),canvas=node('div','map-address-canvas'),message=node('p','helptext');
    show.type='button';canvas.hidden=true;suggestions.hidden=true;suggestions.setAttribute('aria-label','Подсказки адреса');message.setAttribute('role','status');
    input.autocomplete='off';
    box.append(suggestions,show,message,canvas);parent.append(box);
    let map,marker,timer,controller,resize,generation=0,results=[],active=-1;
    helpers.add({box,dispose:()=>{cancel();resize?.disconnect();map?.remove();}});
    function cancel(){clearTimeout(timer);controller?.abort();generation++;}
    function clearSuggestions(){suggestions.replaceChildren();suggestions.hidden=true;results=[];active=-1;}
    function mark(place){
      if(!map||!point(place))return;
      const position=[place.latitude,place.longitude];
      if(marker)marker.setLatLng(position);
      else{
        marker=L.marker(position,{draggable:true,autoPan:true,title:'Перетащите метку к нужному месту',alt:'Место на карте',icon:L.divIcon({className:'map-address-pin',html:'<span></span>',iconSize:[28,36],iconAnchor:[14,36]})}).addTo(map);
        marker.on('dragend',()=>choosePoint(marker.getLatLng()));
      }
    }
    function openMap(){
      if(!window.L){message.textContent='Не удалось загрузить карту. Адрес можно сохранить вручную.';return;}
      canvas.hidden=false;
      if(!map){
        map=L.map(canvas,{scrollWheelZoom:false}).setView([55.751244,37.618423],10);
        L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>'}).addTo(map).on('tileerror',()=>{message.textContent='Не удалось загрузить часть карты. Попробуйте открыть карту позже.';});
        map.on('click',event=>choosePoint(event.latlng));
        resize=new ResizeObserver(()=>map.invalidateSize());resize.observe(canvas);
      }
      map.invalidateSize();
      const place=location();if(point(place)){mark(place);map.setView([place.latitude,place.longitude],16);}
      message.textContent='Нажмите на нужное место или перетащите метку. Точка сохранится вместе с адресом.';
    }
    function choosePoint(position){
      cancel();clearSuggestions();
      const place={address:input.value.trim(),latitude:Math.max(-90,Math.min(90,position.lat)),longitude:((position.lng+180)%360+360)%360-180};
      save(place);mark(place);message.textContent='Точка выбрана. Сохраните изменения визитки.';
    }
    function choose(place){
      cancel();clearSuggestions();input.value=place.label;save({address:place.label,latitude:place.latitude,longitude:place.longitude});openMap();
    }
    async function search(query,version){
      controller=new AbortController();
      try{
        const response=await fetch('/app/address-search?'+new URLSearchParams({q:query}),{signal:controller.signal,headers:{Accept:'application/json'}});
        if(!response.ok)throw new Error('unavailable');
        const data=await response.json();if(version!==generation||!input.isConnected)return;
        clearSuggestions();results=(data.results||[]).filter(point).slice(0,5);
        for(const place of results){const option=node('button','map-address-option',place.label);option.type='button';option.addEventListener('click',()=>choose(place));suggestions.append(option);}
        suggestions.hidden=!results.length;
        message.textContent=results.length?'Выберите адрес из подсказок или укажите точку на карте.':'Адрес не найден. Уточните его или поставьте точку на карте.';
      }catch(error){if(error.name!=='AbortError'&&version===generation)message.textContent='Подсказки недоступны. Введите адрес и выберите точку на карте.';}
    }
    input.addEventListener('input',()=>{
      cancel();clearSuggestions();show.disabled=!input.value.trim();
      // The save callback also updates the field: keep a trailing space while typing.
      if(marker){marker.remove();marker=null;}save({address:input.value});
      const query=input.value.trim(),version=generation;
      message.textContent=query.length<3?'Введите город, улицу и дом.':'Ищем адрес…';
      if(query.length>=3)timer=setTimeout(()=>search(query,version),600);
    });
    input.addEventListener('keydown',event=>{
      if(event.key==='Escape'){cancel();clearSuggestions();event.preventDefault();event.stopPropagation();return;}
      if(suggestions.hidden)return;
      if(event.key==='ArrowDown'||event.key==='ArrowUp'){
        event.preventDefault();active=(active+(event.key==='ArrowDown'?1:-1)+results.length)%results.length;
        [...suggestions.children].forEach((option,index)=>option.classList.toggle('is-active',index===active));
      }else if(event.key==='Enter'){event.preventDefault();choose(results[active<0?0:active]);}
    });
    show.disabled=!input.value.trim();show.addEventListener('click',async()=>{
      cancel();clearSuggestions();openMap();
      if(map&&!point(location())&&input.value.trim().length>=3){
        const version=generation;await search(input.value.trim(),version);
        if(version===generation&&results.length){map.setView([results[0].latitude,results[0].longitude],16);message.textContent='Найдено место рядом с адресом. Выберите подсказку или нажмите на точное место на карте.';}
      }
    });
    return {openMap};
  }
  window.CardMapEditor={mount};
  const form=document.getElementById('editor-form'),input=form?.elements.namedItem('map_address');
  if(input){
    const fields=['map_latitude','map_longitude'].map(key=>form.elements.namedItem(key));
    mount(input,input.parentElement,()=>{
      const place={address:input.value.trim()};if(fields.every(field=>field?.value!==''&&field?.value!=null)){place.latitude=Number(fields[0].value);place.longitude=Number(fields[1].value);}return place;
    },place=>{
      input.value=place.address;fields.forEach((field,index)=>{if(field)field.value=place[index?'longitude':'latitude']??'';});
      const pointAddress=form.elements.namedItem('map_point_address');if(pointAddress)pointAddress.value=point(place)?place.address:'';
      form.dispatchEvent(new Event('input',{bubbles:true}));
    });
  }
})();
