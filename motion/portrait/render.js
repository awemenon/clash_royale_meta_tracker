const {chromium}=require('playwright');const {spawn}=require('child_process');
// Usage : node render.js [page.html] [sortie.mp4] [audio.wav] (défauts : vidéo du 18/11).
const [PAGE='index.html',OUT='top10_cartes_top1000_portrait.mp4',WAV='audio.wav']=process.argv.slice(2);
(async()=>{const FPS=30;const b=await chromium.launch();const pg=await b.newPage({viewport:{width:1080,height:1920}});
await pg.goto('file://'+__dirname+'/'+PAGE+(PAGE.includes('?')?'&':'?')+'render');await pg.evaluate(()=>window.ready);
const T=(await pg.evaluate(()=>window.TIMELINE)).T_END;const N=Math.round(T*FPS);
const ff=spawn('ffmpeg',['-y','-loglevel','error','-f','image2pipe','-framerate',String(FPS),'-c:v','mjpeg','-i','-','-i',WAV,
 '-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart',OUT],{stdio:['pipe','inherit','inherit']});
for(let i=0;i<N;i++){await pg.evaluate(t=>render(t),i/FPS);const buf=await pg.screenshot({type:'jpeg',quality:95});
 if(!ff.stdin.write(buf)) await new Promise(r=>ff.stdin.once('drain',r)); if(i%300===0)console.log(i,'/',N);}
ff.stdin.end();await new Promise(r=>ff.on('close',r));await b.close();console.log('done');})();
