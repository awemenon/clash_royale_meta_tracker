// Outils de fabrication des vidéos (appelés par motion/fabriquer.sh).
//   node motion/outils.js timeline <page.html?d=...>            -> JSON de window.TIMELINE sur la sortie standard
//   node motion/outils.js lignes <page.html?d=...>              -> JSON de window.LINES (répliques à faire lire par motion/voix.py)
//   node motion/outils.js apercu <page.html?d=...> <sortie.jpg>  -> planche d'aperçu (une image par scène, à mi-scène)
const {chromium}=require('playwright');const path=require('path');
const [cmd,page,out]=process.argv.slice(2);
(async()=>{const b=await chromium.launch();const pg=await b.newPage({viewport:{width:1080,height:1920}});
  const errs=[];pg.on('pageerror',e=>errs.push(e.message));pg.on('console',m=>{if(m.type()==='error')errs.push(m.text())});
  const url='file://'+path.resolve(page.split('?')[0])+'?'+(page.split('?')[1]||'')+'&render';
  await pg.goto(url);
  try{await pg.evaluate(()=>window.ready);}catch(e){console.error('ERREUR de chargement (image ou police manquante ?) :',e.message,errs);process.exit(1);}
  const TL=await pg.evaluate(()=>window.TIMELINE);
  if(cmd==='timeline'){process.stdout.write(JSON.stringify(TL));}
  else if(cmd==='lignes'){process.stdout.write(JSON.stringify(await pg.evaluate(()=>window.LINES||[])));}
  else if(cmd==='apercu'){ // une capture par scène, assemblées en planche (6 colonnes, 360×640)
    const shots=[];for(const s of TL.scenes){const t=s.t0+s.D*.7;await pg.evaluate(t=>render(t),t);
      shots.push((await pg.screenshot({type:'jpeg',quality:70})).toString('base64'));}
    const cols=6,w=360,h=640,rows=Math.ceil(shots.length/cols);
    const sheet=await b.newPage({viewport:{width:cols*w,height:rows*h}});
    await sheet.setContent(`<body style="margin:0;background:#fff;display:flex;flex-wrap:wrap;width:${cols*w}px">${shots.map(s=>`<img src="data:image/jpeg;base64,${s}" style="width:${w}px;height:${h}px">`).join('')}</body>`);
    await sheet.screenshot({path:out,type:'jpeg',quality:80,fullPage:true});console.error('aperçu :',out,`(${TL.scenes.length} scènes, ${TL.T_END} s)`);}
  if(errs.length){console.error('erreurs de la page :',errs);process.exit(1);}
  await b.close();})();
