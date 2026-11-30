/* Configure the local Mozilla viewer before it opens any document. */
(() => {
  const configure = event => {
    const viewer=event.detail.source,options=viewer.PDFViewerApplicationOptions;
    options.set('disablePreferences',true);
    options.set('enableScripting',false);
    options.set('enableXfa',false);
    options.set('annotationEditorMode',-1);
    options.set('enableAltTextModelDownload',false);
    options.set('enableGuessAltText',false);
    options.set('defaultUrl','');
    options.set('localeProperties',{lang:'ru'});
    options.set('defaultZoomValue','page-width');
  };
  document.addEventListener('webviewerloaded',configure,{once:true});
  try {if(parent.document!==document)parent.document.addEventListener('webviewerloaded',configure,{once:true});}catch{}
})();
