/* Crawlers get the share artwork metadata; readers enter the fixed MAX app URL. */
((root,factory)=>{const api=factory();if(typeof module==='object')module.exports=api;else api.init(root,document);})(typeof window==='object'?window:globalThis,()=>{
 function init(win,doc){
  const link=doc.querySelector('[data-max-preview-launch]');if(!link)return;
  const url=new URL(link.href,win.location.href);
  if(url.origin!=='https://max.ru'||!/^\/[A-Za-z0-9_]+$/.test(url.pathname)||!/^card_[a-f0-9]{32}$/.test(url.searchParams.get('startapp')||''))return;
  win.location.replace(url.href);
 }
 return {init};
});
