// Minimal WebSocket (RFC6455) istemcisi - kahinin kullanacagi protokolun dogrulugu
// Node: net + crypto, harici modul yok.
const net=require('net');
const crypto=require('crypto');
const fs=require('fs');

function parseWsUrl(u){
  const m=/^ws:\/\/([^:/]+):(\d+)(\/.*)?$/.exec(u);
  if(!m) throw new Error('gecersiz ws url: '+u);
  return {host:m[1],port:+m[2],path:m[3]||'/'};
}

function wsConnect(url){
  return new Promise((resolve,reject)=>{
    const {host,port,path}=parseWsUrl(url);
    const key=crypto.randomBytes(16).toString('base64');
    const sock=net.connect(port,host,()=>{
      sock.write(
        'GET '+path+' HTTP/1.1\r\n'+
        'Host: '+host+':'+port+'\r\n'+
        'Upgrade: websocket\r\n'+
        'Connection: Upgrade\r\n'+
        'Sec-WebSocket-Key: '+key+'\r\n'+
        'Sec-WebSocket-Version: 13\r\n\r\n');
    });
    let buf=Buffer.alloc(0);
    let up=false;
    const handlers={};
    sock.on('data',d=>{
      buf=Buffer.concat([buf,d]);
      if(!up){
        const i=buf.indexOf('\r\n\r\n');
        if(i<0) return;
        const head=buf.slice(0,i).toString();
        if(!/101/.test(head.split('\r\n')[0])){ reject(new Error('handshake basarisiz:\n'+head)); return; }
        up=true; buf=buf.slice(i+4);
        resolve(api);
      }
      // frame decode
      while(buf.length>=2){
        const b0=buf[0],b1=buf[1];
        const opcode=b0&0x0f;
        const masked=(b1&0x80)!==0;
        let len=b1&0x7f, off=2;
        if(len===126){ if(buf.length<4)return; len=buf.readUInt16BE(2); off=4; }
        else if(len===127){ if(buf.length<10)return; len=Number(buf.readBigUInt64BE(2)); off=10; }
        let mask=null;
        if(masked){ if(buf.length<off+4)return; mask=buf.slice(off,off+4); off+=4; }
        if(buf.length<off+len)return;
        let payload=buf.slice(off,off+len);
        if(mask){ const p=Buffer.alloc(len); for(let i=0;i<len;i++)p[i]=payload[i]^mask[i%4]; payload=p; }
        buf=buf.slice(off+len);
        if(opcode===1){
          const s=payload.toString();
          if(handlers.msg) handlers.msg(s);
        } else if(opcode===8){ sock.end(); }
        else if(opcode===9){ sendFrame(0xA,payload); }
      }
    });
    sock.on('error',reject);

    function sendFrame(op,payload){
      const len=payload.length;
      const mask=crypto.randomBytes(4);
      let head;
      if(len<126){ head=Buffer.alloc(2); head[1]=0x80|len; }
      else if(len<65536){ head=Buffer.alloc(4); head[1]=0x80|126; head.writeUInt16BE(len,2); }
      else { head=Buffer.alloc(10); head[1]=0x80|127; head.writeBigUInt64BE(BigInt(len),2); }
      head[0]=0x80|op;
      // RFC6455: istemci cerceveleri MASK zorunlu
      const masked=Buffer.alloc(len);
      for(let i=0;i<len;i++) masked[i]=payload[i]^mask[i%4];
      sock.write(Buffer.concat([head,mask,masked]));
    }
    const api={
      send(str){ sendFrame(0x1,Buffer.from(str,'utf8')); },
      onMsg(fn){ handlers.msg=fn; },
      close(){ sock.end(); },
      raw:sock
    };
  });
}

(async()=>{
  const pf=process.argv[2]||'/tmp/opencode/cdptest/ud/DevToolsActivePort';
  const [port,guid]=fs.readFileSync(pf,'utf8').trim().split('\n');
  // guid satiri "/devtools/browser/<uuid>" seklinde gelir
  const path=guid.startsWith('/')?guid:'/devtools/browser/'+guid;
  const url='ws://127.0.0.1:'+port+path;
  console.log('WS hedef:',url);

  const ws=await wsConnect(url);
  console.log('WS handshake: 101 OK');

  let id=0;
  const pending=new Map();
  ws.onMsg(s=>{
    const m=JSON.parse(s);
    if(m.id&&pending.has(m.id)){ pending.get(m.id)(m); pending.delete(m.id); }
    else console.log('  [event]',m.method||JSON.stringify(m).slice(0,90));
  });
  const cmd=(method,params)=>new Promise(res=>{
    const i=++id; pending.set(i,res);
    ws.send(JSON.stringify({id:i,method,params:params||{}}));
  });

  const t=await cmd('Target.getTargets');
  console.log('\nTarget.getTargets OK -> hedef sayisi:',t.result.targetInfos.length);
  for(const x of t.result.targetInfos.slice(0,6)) console.log('   ',x.type,'|',x.title.slice(0,40),'|',x.url.slice(0,50));

  const v=await cmd('Browser.getVersion');
  console.log('\nBrowser.getVersion ->',JSON.stringify(v.result));

  // Yeni sekme ac ve sayfa hedefine baglan
  const nt=await cmd('Target.createTarget',{url:'about:blank'});
  console.log('Target.createTarget ->',nt.result.targetId);

  const at=await cmd('Target.attachToTarget',{targetId:nt.result.targetId,flatten:true});
  const sid=at.result.sessionId;
  console.log('Target.attachToTarget -> sessionId',sid);

  await new Promise(res=>{
    const i=++id; pending.set(i,m=>{console.log('Runtime.evaluate ->',JSON.stringify(m.result&&m.result.result)); res();});
    ws.send(JSON.stringify({id:i,sessionId:sid,method:'Runtime.evaluate',params:{expression:'1+2+3'}}));
  });

  // sayfaya git
  await new Promise(res=>{
    const i=++id; pending.set(i,m=>{console.log('Page.navigate ->',JSON.stringify(m.result)); res();});
    ws.send(JSON.stringify({id:i,sessionId:sid,method:'Page.navigate',params:{url:'data:text/html,<title>KAHIN_TEST</title><h1>ok</h1>'}}));
  });
  await new Promise(r=>setTimeout(r,1200));
  await new Promise(res=>{
    const i=++id; pending.set(i,m=>{console.log('Page.getNavigationHistory ->',JSON.stringify(m.result).slice(0,160)); res();});
    ws.send(JSON.stringify({id:i,sessionId:sid,method:'Page.getNavigationHistory',params:{}}));
  });

  await cmd('Target.closeTarget',{targetId:nt.result.targetId});
  console.log('\nTarget.closeTarget OK');
  ws.close();
  console.log('\nWS UCTAN UCA TEST: BASARILI');
  process.exit(0);
})().catch(e=>{ console.error('HATA:',e.message); process.exit(1); });
