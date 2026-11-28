/* The catalog UI is imported only when the user opens icon settings. */
(() => {
  const script=document.currentScript,pickerUrl=script.dataset.pickerUrl,cssUrl=script.dataset.pickerCss;
  let module;
  window.IconSettings={async open(options){
    if(!document.querySelector('link[data-icon-picker]')){const css=document.createElement('link');css.rel='stylesheet';css.href=cssUrl;css.dataset.iconPicker='';document.head.append(css);}
    module??=import(pickerUrl).catch(error=>{module=null;throw error;});
    const loaded=await module;return loaded.open(options);
  }};
})();
