/* One renderer for cached library icons, private uploads, and legacy fallbacks. */
(function(root,factory){const api=factory(root);if(typeof module==='object')module.exports=api;else root.ButtonIcon=api;})(typeof window==='object'?window:globalThis,function(root){
  const defaults={enabled:true,source:'auto',name:'',colorMode:'text',color:'#263342',size:22,position:'left',gap:8,backgroundColor:null,backgroundShape:'none',backgroundSize:32,customAssetId:null,effect:'none'};
  const brands={
    't.me':['simple-icons:telegram','#26A5E4'],'telegram.me':['simple-icons:telegram','#26A5E4'],
    'wa.me':['simple-icons:whatsapp','#25D366'],'whatsapp.com':['simple-icons:whatsapp','#25D366'],
    'instagram.com':['simple-icons:instagram','#E4405F'],'vk.com':['fa6-brands:vk','#0077FF'],'vk.ru':['fa6-brands:vk','#0077FF'],
    'youtube.com':['simple-icons:youtube','#FF0000'],'youtu.be':['simple-icons:youtube','#FF0000'],'tiktok.com':['simple-icons:tiktok','#000000'],
    'ok.ru':['fa6-brands:odnoklassniki','#EE8208'],'github.com':['simple-icons:github','#181717'],'pinterest.com':['simple-icons:pinterest','#BD081C'],'linkedin.com':['fa6-brands:linkedin','#0A66C2'],
    'max.ru':['lucide:message-circle','#2457DB'],'rutube.ru':['lucide:video','#263342'],'dzen.ru':['lucide:circle-dot','#263342'],
    'avito.ru':['lucide:shopping-bag','#263342'],'wildberries.ru':['lucide:shopping-bag','#A73AFD'],'ozon.ru':['lucide:shopping-cart','#005BFF']
  };
  const metadata=new Map();
  function detect(item){
    if(item.kind==='save')return ['lucide:contact-round','#263342'];
    const value=String(item.value||'').trim();
    if(['phone','other_phone'].includes(item.kind)||/^tel:/i.test(value))return ['lucide:phone','#263342'];
    if(item.kind==='email'||/^mailto:/i.test(value))return ['lucide:mail','#263342'];
    if(item.kind==='file')return ['lucide:file-text','#263342'];
    const networkHost={telegram:'t.me',whatsapp:'wa.me',instagram:'instagram.com',vk:'vk.com',youtube:'youtube.com',ok:'ok.ru',max:'max.ru',dzen:'dzen.ru',avito:'avito.ru'}[item.kind];
    if(networkHost)return brands[networkHost];
    try{
      const url=new URL(value.includes('://')?value:'https://'+value),host=url.hostname.toLowerCase().replace(/\.$/,'');
      if(url.username||url.password)return ['lucide:link','#263342'];
      for(const [domain,result]of Object.entries(brands))if(host===domain||host.endsWith('.'+domain))return result;
      if((['yandex.ru','yandex.com','ya.ru'].includes(host)&&url.pathname.startsWith('/maps'))||['maps.google.com','maps.app.goo.gl'].includes(host)||(['google.com','www.google.com'].includes(host)&&url.pathname.startsWith('/maps')))return ['lucide:map-pin','#263342'];
      if(url.pathname.toLowerCase().endsWith('.pdf'))return ['lucide:file-text','#263342'];
    }catch{}
    return ['lucide:globe','#263342'];
  }
  function bindError(img){
    if(img.dataset.iconBound)return;img.dataset.iconBound='true';
    img.addEventListener('error',()=>{const box=img.closest('.button-icon'),glyph=box?.querySelector('.button-icon-glyph');if(!img.dataset.fallbackTried&&img.dataset.iconFallback){if(box?.dataset.iconEffect==='glass'&&glyph)glyph.style.setProperty('--icon-url',`url("${img.dataset.iconFallback}")`);else{glyph?.remove();img.classList.remove('button-icon-probe');}img.dataset.fallbackTried='true';img.src=img.dataset.iconFallback;}else if(box)box.hidden=true;});
  }
  function create(item,fallback){
    const config={...defaults,...item.icon};if(!config.enabled||config.source==='none')return null;
    const [detected,detectedColor]=detect(item),name=config.source==='library'?config.name:detected;
    const brand=config.source==='library'?(Object.values(brands).find(([icon])=>icon===name)?.[1]||'#000000'):detectedColor;
    const meta=metadata.get(config.source==='custom'?config.customAssetId:name);
    let src=config.source==='custom'?meta?.url||'/app/icon-assets/'+config.customAssetId:'/button-icons/'+name+'.svg';
    const mono=meta?.monochrome??config.source!=='custom',mask=mono&&(!(config.source==='custom'&&config.colorMode==='brand')||config.effect==='glass');
    const box=document.createElement('i');box.className='button-icon';box.setAttribute('aria-hidden','true');box.dataset.backgroundShape=config.backgroundShape;box.dataset.iconEffect=config.effect;
    const area=config.backgroundShape==='none'?config.size:Math.max(config.size,config.backgroundSize);
    const color=config.colorMode==='theme'?'var(--accent,#2457db)':config.colorMode==='text'?'currentColor':config.colorMode==='custom'?config.color:brand;
    for(const [key,value]of Object.entries({'--icon-size':config.size+'px','--icon-area':area+'px','--icon-color':color,'--icon-bg':config.backgroundShape==='none'?'transparent':config.backgroundColor||'transparent','--icon-radius':({circle:999,rounded:8})[config.backgroundShape]+'px'}))box.style.setProperty(key,value==='undefinedpx'?'0px':value);
    if(mask){const glyph=document.createElement('span');glyph.className='button-icon-glyph';glyph.style.setProperty('--icon-url',`url("${src}")`);box.append(glyph);}
    const img=document.createElement('img');img.src=src;img.alt='';img.width=config.size;img.height=config.size;img.dataset.iconFallback=fallback;if(mask)img.className='button-icon-probe';bindError(img);box.append(img);return box;
  }
  function apply(anchor,item,fallback){
    if(!item.icon)return;
    const config={...defaults,...item.icon};anchor.classList.add('has-button-icon');anchor.dataset.iconPosition=config.position;
    const area=config.backgroundShape==='none'?config.size:Math.max(config.size,config.backgroundSize);
    anchor.style.setProperty('--configured-icon-size',config.size+'px');anchor.style.setProperty('--configured-icon-area',area+'px');anchor.style.setProperty('--configured-icon-gap',config.gap+'px');
    anchor.style.setProperty('--configured-icon-background-area',(config.backgroundShape==='none'?0:config.backgroundSize)+'px');
    anchor.querySelector(':scope>img')?.remove();anchor.querySelector(':scope>.button-icon')?.remove();const icon=create(item,fallback);if(icon)anchor.prepend(icon);
  }
  async function resolve(name,signal){
    if(metadata.has(name))return metadata.get(name);
    const response=await fetch('/app/icons/resolve?'+new URLSearchParams({name}),{signal,headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok)throw new Error(data.error||'Не удалось загрузить иконку.');metadata.set(name,data);return data;
  }
  if(typeof document==='object')document.querySelectorAll('.button-icon img[data-icon-fallback]').forEach(bindError);
  return {defaults,detect,metadata,create,apply,resolve};
});
