// Serveur statique minimal : un port par variante. Journalise les requêtes.
const http=require('http'),fs=require('fs'),path=require('path');
const S=__dirname;
const sites={4321:'/home/user/clash_royale_meta_tracker/site/dist',4322:S+'/dist-j0',4323:S+'/dist-inv',4324:S+'/dist-invsig',4325:S+'/dist-h31',4326:S+'/dist-h29',4327:S+'/dist-nolast'};
const types={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.json':'application/json; charset=utf-8','.svg':'image/svg+xml','.png':'image/png'};
for(const [port,root] of Object.entries(sites)){
  http.createServer((req,res)=>{
    let p=decodeURIComponent(new URL(req.url,'http://x').pathname);
    let f=path.join(root,p);
    if(!f.startsWith(root)){res.writeHead(403);return res.end();}
    if(fs.existsSync(f)&&fs.statSync(f).isDirectory())f=path.join(f,'index.html');
    if(!fs.existsSync(f)){res.writeHead(404,{'Content-Type':'text/plain'});return res.end('404');}
    res.writeHead(200,{'Content-Type':types[path.extname(f)]||'application/octet-stream'});
    fs.createReadStream(f).pipe(res);
  }).listen(Number(port),'127.0.0.1');
}
console.log('ok');
