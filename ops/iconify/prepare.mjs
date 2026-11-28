import {readFile,mkdir,writeFile} from 'node:fs/promises';
const prefixes=JSON.parse(await readFile(new URL('../../app/cards/icon_catalog.json',import.meta.url),'utf8')).collections;
await mkdir('icons',{recursive:true});
for(const prefix of prefixes){
  const directory=`node_modules/@iconify-json/${prefix}/`;
  const data=JSON.parse(await readFile(directory+'icons.json','utf8'));
  const info=JSON.parse(await readFile(directory+'info.json','utf8'));
  if(prefix==='bi')info.license.url='https://github.com/twbs/icons/blob/main/LICENSE';
  const metadata=JSON.parse(await readFile(directory+'metadata.json','utf8'));
  Object.assign(data,metadata);
  data.info=info;
  await writeFile(`icons/${prefix}.json`,JSON.stringify(data));
}
console.log('Prepared local collections:',prefixes.join(', '));
