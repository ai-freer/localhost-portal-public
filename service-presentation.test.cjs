const {test}=require('node:test');const assert=require('node:assert/strict');const P=require('./service-presentation.js');
test('non-web connections have purpose, HTTP bookmarks remain web by default',()=>{
 assert.equal(P.resolve({}, {url:'mysql://example.com:3306',nonWeb:true}).kind,'database');
 assert.equal(P.resolve({}, {url:'redis://example.com:6379',nonWeb:true}).kind,'cache');
 assert.equal(P.resolve({}, {url:'https://example.com'}),null);
});
test('explicit API presentation uses full service URL without mutating saved bookmarks',()=>{
 const item={id:'old',name:'Renamed',url:'https://example.com/api?x=1#root'},before=JSON.stringify(item);
 const map={services:{[item.url]:{service:{role:'endpoint',kind:'model'}}}};
 assert.equal(P.resolve(map,item).action,'复制地址');assert.equal(P.resolve(map,item).kind,'model');
 assert.equal(P.resolve(map,{...item,url:'https://example.com/api?x=2#root'}),null);
 assert.equal(JSON.stringify(item),before);
});
test('invalid or prototype-derived metadata never inserts arbitrary labels or drawings',()=>{
 const item={url:'https://example.com/api'};
 assert.equal(P.resolve({services:Object.create({[item.url]:{service:{role:'endpoint',kind:'model'}}})},item),null);
 for(const kind of ['__proto__','constructor','<script>'])assert.equal(P.resolve({services:{[item.url]:{service:{role:'endpoint',kind}}}},item).kind,'connection');
});

test('brand assets are local raster images and cannot alter endpoint actions',()=>{
 const item={url:'https://example.com/tool'};
 const map={services:{[item.url]:{brand:{file:'assets/brands/example.png',surface:'light',attribution:'Example mark'}}}};
 assert.equal(P.brand(map,item).file,'assets/brands/example.png');assert.equal(P.resolve(map,item),null);
 for(const file of ['https://example.com/a.png','assets/../private.png','assets/evil.svg','assets//a.png']){
  map.services[item.url].brand.file=file;assert.equal(P.brand(map,item),null);
 }
});

test("dark brand variants accept only safe local assets",()=>{const url="http://localhost:1234"; const item={url}; const mapping={services:{[url]:{brand:{file:"assets/brand.png",darkFile:"assets/brand-dark.png"}}}};assert.equal(P.brand(mapping,item).darkFile,"assets/brand-dark.png");mapping.services[url].brand.darkFile="https://example.com/brand.png";assert.equal(P.brand(mapping,item).darkFile,null);});

test("brand scale is bounded and cannot inject styling",()=>{const item={url:"http://localhost:1234"};const mapping={services:{[item.url]:{brand:{file:"assets/brand.png",scale:.68}}}};assert.equal(P.brand(mapping,item).scale,.68);mapping.services[item.url].brand.scale=99;assert.equal(P.brand(mapping,item).scale,1);mapping.services[item.url].brand.scale="url(bad)";assert.equal(P.brand(mapping,item).scale,1);});

test('icon-only brand replaces the icon without adding a background logo',()=>{
 const item={url:'https://example.com/tool'},mapping={services:{[item.url]:{brand:{file:'assets/brands/example.png',iconOnly:true}}}};
 const previousImage=global.Image; const icons=[]; let prepends=0;
 global.Image=class {set src(value){this.url=value;this.onload?.();}};
 try {
  const card={querySelector:s=>s==='.emoji'?{replaceChildren:node=>icons.push(node)}:null,prepend:()=>prepends++};
  P.decorate(card,item,mapping,()=>{});
  assert.equal(icons.length,1);assert.equal(icons[0].url,'assets/brands/example.png');assert.equal(prepends,0);
 } finally {global.Image=previousImage;}
});

test('CLI favicon stays in the icon slot, yields to configured branding, and falls back on failure',()=>{
 const url='https://example.com/tool', file='assets/favicons/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.png';
 const item={url,favicon:{file,origin:'https://example.com'}};
 const original=global.Image, icons=[];
 const card={querySelector:s=>s==='.emoji'?{replaceChildren:node=>icons.push(node)}:null,prepend:()=>assert.fail('unexpected card background')};
 let load=true;
 global.Image=class {set src(value){this.url=value;if(load)this.onload?.();}};
 const render=(entry,mapping={})=>P.decorate(card,entry,mapping,()=>{});
 try {
  render(item);
  assert.equal(icons.at(-1).url,file);
  render(item,{services:{[url]:{brand:{file:'assets/brands/example.png',iconOnly:true}}}});
  assert.equal(icons.at(-1).url,'assets/brands/example.png');
  render({...item,url:'https://example.org'});
  render({...item,favicon:{...item.favicon,file:'https://example.com/icon.png'}});
  load=false;render(item);
  assert.equal(icons.length,2);
 } finally {global.Image=original;}
});

const pinnedItem={id:'demo',url:'https://example.com/console#overview'};
const pinnedSite={probeServices:true,serverProbes:{demo:pinnedItem.url}};
test('指定服务只向同源导航提交 ID，收到目标 HTTP 响应即可确认可达',async()=>{
  for(const status of [200,302,401,503]){
    const calls=[];
    const result=await P.reachability(pinnedSite,pinnedItem,async(...args)=>{
      calls.push(args);
      return {ok:true,json:async()=>({status})};
    });
    assert.equal(result.text,'可达');
    assert.match(result.title,new RegExp('本机服务端收到 HTTP '+status));
    assert.equal(calls.length,1);
    const [[path,options]]=calls;
    assert.equal(path,'/service-probe');
    assert.equal(options.mode,'same-origin');
    assert.equal(options.credentials,'omit');
    assert.equal(options.method,'POST');
    assert.equal(options.redirect,'error');
    assert.equal(options.headers['X-Portal-Probe'],'1');
    assert.deepEqual(JSON.parse(options.body),{id:'demo'});
  }
});

test('本机请求成功不代表目标可达；失败时不重复直连目标',async()=>{
  for(const response of [{ok:false},{ok:true,json:async()=>({status:null})},
    {ok:true,json:async()=>({status:'200'})},{ok:true,json:async()=>({status:999})},null]){
    const calls=[];
    const result=await P.reachability(pinnedSite,pinnedItem,async path=>{
      calls.push(path);
      if(!response) throw Error('offline');
      return response;
    });
    assert.deepEqual(calls,['/service-probe']);
    assert.equal(result.text,'未确认');
  }
});

test('关闭检测、连接串及地址失配都不会触发本机请求，其他网页保留浏览器检测',async()=>{
  const calls=[];
  const record=async(...args)=>{calls.push(args);};
  assert.equal((await P.reachability({...pinnedSite,probeServices:false},pinnedItem,record)).text,'未检测');
  assert.equal((await P.reachability(pinnedSite,{...pinnedItem,nonWeb:true},record)).text,'未检测');
  assert.equal((await P.reachability(pinnedSite,{...pinnedItem,url:pinnedItem.url+'2'},record)).text,'未确认');
  assert.equal(calls.length,0);
  assert.equal((await P.reachability(pinnedSite,{...pinnedItem,id:'other'},record)).text,'可达');
  assert.equal(calls[0][0],pinnedItem.url);
  assert.equal(calls[0][1].mode,'no-cors');
  assert.equal(calls[0][1].credentials,'omit');
  assert.equal((await P.reachability({},pinnedItem,async()=>{throw Error('failed')})).text,'未确认');
});
