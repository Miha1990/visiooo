const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
test('viewer options are set before document loading without browser preference overrides',()=>{
 const options=new Map(),listeners=new Map(),document={addEventListener:(event,callback)=>listeners.set(event,callback)};
 const context={document,parent:{document}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/pdf-viewer-config.js'),'utf8'),context);
 listeners.get('webviewerloaded')({detail:{source:{PDFViewerApplicationOptions:{set:(key,value)=>options.set(key,value)}}}});
 assert.equal(options.get('disablePreferences'),true);
 assert.equal(options.get('enableScripting'),false);
 assert.equal(options.get('enableXfa'),false);
 assert.equal(options.get('annotationEditorMode'),-1);
 assert.equal(options.get('enableAltTextModelDownload'),false);
 assert.equal(options.get('localeProperties').lang,'ru');
 assert.equal(options.get('defaultUrl'),'');
});
