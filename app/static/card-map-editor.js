/* Address lookup preview shared by both card editors. */
(() => {
  function mount(input, parent, location = () => ({address: input.value.trim()})) {
    const box=document.createElement('div');box.className='map-address-helper';
    const show=document.createElement('button');show.type='button';show.className='button secondary';show.textContent='Показать место на карте';
    const preview=document.createElement('div');preview.hidden=true;
    const message=document.createElement('p');message.className='helptext';message.setAttribute('role','status');
    box.append(show,message,preview);parent.append(box);
    function reset(){preview.replaceChildren();preview.hidden=true;message.textContent='';show.disabled=!input.value.trim();}
    input.addEventListener('input',reset);reset();
    show.addEventListener('click',()=>{
      const place=location(),url=window.CardEmbeds.map(place);if(!url)return;
      const frame=document.createElement('iframe');frame.title='Место на карте: '+place.address;frame.src=url;frame.loading='lazy';frame.referrerPolicy='no-referrer-when-downgrade';
      frame.style.cssText='display:block;width:100%;height:280px;border:0;border-radius:12px';
      const link=document.createElement('a');link.href='https://yandex.ru/maps/?'+new URLSearchParams({text:place.address});link.target='_blank';link.rel='noopener noreferrer';link.textContent='Открыть большую карту';
      preview.replaceChildren(frame,link);preview.hidden=false;
      message.textContent='Проверьте найденное место. Если оно не совпадает, уточните адрес и покажите карту ещё раз. Перемещение карты не меняет адрес визитки.';
    });
  }
  window.CardMapEditor={mount};
  const form=document.getElementById('editor-form'),input=form?.elements.namedItem('map_address');
  if(input){
    input.addEventListener('input',()=>{for(const key of ['map_latitude','map_longitude']){const field=form.elements.namedItem(key);if(field)field.value='';}});
    mount(input,input.parentElement,()=>{
      const place={address:input.value.trim()},lat=form.elements.namedItem('map_latitude')?.value,lon=form.elements.namedItem('map_longitude')?.value;
      if(lat&&lon){place.latitude=Number(lat);place.longitude=Number(lon);}return place;
    });
  }
})();
