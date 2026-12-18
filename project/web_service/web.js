const http = require('http');
const fs = require('fs');
const path = require('path');
const os = require('os');

const PORT = process.env.PORT || 3000;
const HOST = process.env.HOST || '0.0.0.0';
const BUILD = path.join(__dirname, 'build');

const MIME = {
  '.html':'text/html','.js':'application/javascript','.css':'text/css',
  '.json':'application/json','.png':'image/png','.jpg':'image/jpeg',
  '.jpeg':'image/jpeg','.svg':'image/svg+xml','.ico':'image/x-icon',
  '.gif':'image/gif','.webp':'image/webp','.woff':'font/woff',
  '.woff2':'font/woff2','.ttf':'font/ttf','.mp3':'audio/mpeg','.mp4':'video/mp4',
};

function send(res, file, code){
  const ext = path.extname(file).toLowerCase();
  res.writeHead(code||200, {'Content-Type': MIME[ext] || 'application/octet-stream'});
  fs.createReadStream(file).pipe(res);
}

http.createServer((req,res)=>{
  let p = decodeURIComponent(req.url.split('?')[0]);
  if(!p.startsWith('/')) p = '/'+p;
  let f = path.normalize(path.join(BUILD,p));
  if(!f.startsWith(BUILD)){ res.writeHead(403); return res.end(); }
  try{ if(fs.statSync(f).isDirectory()) f = path.join(f,'index.html'); }catch(e){}
  if(fs.existsSync(f) && fs.statSync(f).isFile()) return send(res,f);
  if(path.extname(p)){ res.writeHead(404); return res.end('404'); }
  const idx = path.join(BUILD,'index.html');
  if(fs.existsSync(idx)) return send(res,idx);
  res.writeHead(500); res.end('build/index.html not found');
}).listen(PORT, HOST, async ()=>{

  console.log('========================================');
  console.log('  Сайт запущен. Открывай по ссылкам ниже:');
  console.log('========================================');

  // 1) локальная проверка
  console.log('  http://localhost:' + PORT);

  // 2) все IP машины (для VPS / локалки в сети)
  const nets = os.networkInterfaces();
  const ips = [];
  for(const name in nets){
    for(const n of nets[name]){
      if(n.family === 'IPv4' && !n.internal){
        ips.push(n.address);
        console.log('  http://' + n.address + ':' + PORT);
      }
    }
  }

  // 3) внешний IP (если сервер в интернете)
  try{
    const pub = await new Promise((resolve,reject)=>{
      http.get('http://api.ipify.org', r=>{
        let d=''; r.on('data',c=>d+=c); r.on('end',()=>resolve(d));
      }).on('error',reject);
    });
    if(pub){
      console.log('  http://' + pub + ':' + PORT + '   <-- внешняя ссылка');
    }
  }catch(e){}

  // 4) если хостинг сам дал URL — печатаем его
  const envUrl = process.env.APP_URL || process.env.HOSTING_URL || process.env.SITE_URL;
  if(envUrl) console.log('  ' + envUrl + '   <-- ссылка от хостинга (без порта!)');

  console.log('========================================');
});