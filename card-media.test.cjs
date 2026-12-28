const {test}=require('node:test');const assert=require('node:assert/strict');const M=require('./card-media.js');
const good={file:'assets/card-media/example.jpg',crop:[10,20,300,200],sourceSize:[640,480]};
test('旧收藏只按完整 URL 读取可选配图，不要求迁移 ID',()=>{const map={shares:{'https://example.com/report?x=1#summary':good}};const item={id:'old-id',name:'用户改名',url:'https://example.com/report?x=1#summary'};const before=JSON.stringify(item);assert.equal(M.resolve(map,'shares',item).file,good.file);assert.equal(JSON.stringify(item),before);assert.equal(M.resolve(map,'shares',{...item,url:'https://example.com/report?x=2#summary'}),null);assert.equal(M.resolve(map,'services',item),null);});
test('没有映射、非法素材和非网页服务均回退',()=>{assert.equal(M.resolve(undefined,'shares',{}),null);for(const file of ['https://example.com/img.jpg','//example.com/img.png','../private.jpg','assets/../private.jpg','javascript:alert(1)','assets/payload.svg'])assert.equal(M.validate({...good,file}),null);assert.equal(M.resolve({services:{x:good}},'services',{url:'x',nonWeb:true}),null);});
test('裁切坐标必须在真实图像边界内',()=>{for(const crop of [[0,0,0,200],[-1,0,20,20],[0,0,700,200],[1,2,3,NaN]])assert.equal(M.validate({...good,crop}),null);assert.ok(M.validate(good));});
test('实例样式参数不注入 CSS',()=>{const v=M.validate({...good,focus:'url(https://example.com)',fit:'anything',brightness:99});assert.equal(v.focus,'50% 50%');assert.equal(v.fit,'cover');assert.equal(v.brightness,1.5);});

const P=require('./service-presentation.js');
const url='https://example.com/demo?preview=1#chart';
const drawings={lab:'<circle cx="20" cy="20" r="12"/>',blank:'  '};
const picture={...good,level:1,type:'source-section'};
const check=(space,entry,item={url},probe=async()=>{},others=[]) =>
  M.checkCover({[space]:{[url]:entry}},space,item,[item,...others],drawings,P,probe);

test('新增、改 URL、撤下 SVG 和切换网页类型要重验，旧白卡仍可改名或删除',()=>{
  const old={url,name:'旧卡'}, edit={...old,name:'新名字'};
  assert.deepEqual(M.changed([old],[edit]),[]);
  assert.deepEqual(M.changed([old],[]),[]);
  for(const [before,item] of [[[],old],[[old],{...old,url:url+'2'}],
    [[{...old,artwork:'lab'}],old],[[{...old,nonWeb:true}],old]]){
    assert.deepEqual(M.changed(before,[item]),[item]);
  }
});

test('完整 URL、空间、层级和图像裁切一致才接受主图',async()=>{
  const probes=[];
  const result=await check('services',picture,{url},async(...args)=>probes.push(args));
  assert.deepEqual(result,{level:1,type:picture.type,file:good.file});
  assert.deepEqual(probes,[[good.file,good.sourceSize,good.crop]]);
  await assert.rejects(check('services',picture,{url:url+'2'}),/缺少封面/);
  for(const change of [{file:'assets/favicons/icon.png'},{level:2},{level:3},{type:'generated'},
    {file:'assets//test.png'},{crop:[0,0,900,10]}]){
    await assert.rejects(check('services',{...picture,...change}),/封面/);
  }
  const item={url,artwork:'lab'};
  const generated={...picture,level:2,type:'generated'};
  assert.equal((await check('shares',generated,item)).level,2);
  await assert.rejects(check('shares',generated),/专属 SVG/);
  await assert.rejects(check('shares',generated,item,async src=>{
    if(src===good.file) throw Error('解码失败');
  }),/解码失败/);
  await assert.rejects(check('shares',{...picture,crop:[0,0,1,-2]},item),/裁切/);
});

test('品牌封面要求完整标识，图标、emoji 和空白线稿均不能单独过关',async()=>{
  const brand={file:'assets/brand.png',darkFile:'assets/dark.png'};
  const files=[];
  assert.equal((await check('services',{brand},{url},async src=>files.push(src))).level,1);
  assert.deepEqual(files,[brand.file,brand.darkFile]);
  for(const entry of [undefined,{brand:{...brand,iconOnly:true}},{brand:{file:'https://example.com/a.png'}}])
    await assert.rejects(check('services',entry,{url,emoji:'📌',favicon:{file:brand.file}}),/封面/);
  for(const space of ['shares','services']){
    for(const artwork of ['blank','missing','toString'])
      await assert.rejects(check(space,{}, {url,artwork}),/专属 SVG/);
    const item={url,artwork:'lab'};
    assert.equal((await check(space,{},item)).level,3);
    await assert.rejects(check(space,{},item,undefined,[{...item,url:'https://example.com/other'}]),/独立/);
    await assert.rejects(check(space,{},item,async()=>{throw Error('透明')}),/透明/);
  }
});

test('连接地址保留对应类型线稿，不把分享链接当作连接入口',async()=>{
  const endpoint={service:{role:'endpoint',kind:'model'}};
  assert.equal((await check('services',endpoint)).kind,'model');
  assert.equal((await check('services',{}, {url:'redis://example.com',nonWeb:true})).kind,'cache');
  await assert.rejects(check('shares',endpoint),/专属 SVG/);
});
