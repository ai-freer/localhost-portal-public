const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const C = require('./config.js');
const service = {name:'测试',url:'https://example.com/service',category:'工具'};
const share = {id:'reading',name:'阅读',url:'https://example.com/reading',category:'资料',artwork:'reading'};
test('可选统一本机入口保留端口、路径、查询及锚点',()=>{
 assert.equal(C.canonicalLoopback({canonicalLoopback:true},'http://localhost:7575/path?q=abc#part'),'http://127.0.0.1:7575/path?q=abc#part');
 for (const [site,url] of [[{},'http://localhost:7575/'],[{canonicalLoopback:true},'http://127.0.0.1:7575/'],[{canonicalLoopback:true},'https://localhost:7575/'],[{canonicalLoopback:true},'http://example.com/']]) assert.equal(C.canonicalLoopback(site,url),null);
});
test('升级文件版本不覆盖浏览器编辑，加载不写存储',()=>{
 const saved = JSON.stringify({version:1,services:[{...service,name:'自定义标题'}]});
 const storage = {getItem:()=>saved,setItem:()=>assert.fail('不应写入')};
 assert.equal(C.loadSaved(storage,'test',{version:99,services:[]},C.services).services[0].name,'自定义标题');
});
test('用户删除全部条目后，不自动补回默认内容',()=>{
 assert.deepEqual(C.loadSaved({getItem:()=>'{"services":[]}'},'test',{services:[service]},C.services).services,[]);
});
test('首次访问读取文件配置',()=>assert.equal(C.loadSaved({getItem:()=>null},'test',{services:[service]},C.services).services.length,1));
test('损坏的浏览器配置抛错，不删除或替换原值',()=>assert.throws(()=>C.loadSaved({getItem:()=>'{bad'},'test',{services:[]},C.services)));
test('服务和分享不能交叉导入',()=>{
 assert.throws(()=>C.services({categories:['资料'],shares:[share]}));
 assert.throws(()=>C.shares({services:[service]}));
});
test('拒绝重复地址和可执行网页 URL',()=>{
 assert.throws(()=>C.services({services:[service,service]}));
 assert.throws(()=>C.services({services:[{...service,url:'javascript:alert(1)'}]}));
 assert.throws(()=>C.shares({categories:['资料'],shares:[share,{...share,id:'other'}]}));
});
test('分享保留原始 URL、配图及扩展字段',()=>{
 const item={...share,url:'https://example.com/reading?a=%2F&b=2#section',custom:'keep'};
 assert.deepEqual(C.shares({categories:['资料'],shares:[item]}).shares[0],{...item,originalName:'',date:'',aliases:[]});
});
test('无效日期拒绝，合法闰年日期保留',()=>{
 assert.throws(()=>C.shares({categories:['资料'],shares:[{...share,date:'2025-02-29'}]}));
 assert.equal(C.shares({categories:['资料'],shares:[{...share,date:'2024-02-29'}]}).shares[0].date,'2024-02-29');
});
test('非网页连接串保留',()=>assert.equal(C.services({services:[{...service,nonWeb:true,url:'redis://localhost:6379'}]}).services[0].url,'redis://localhost:6379'));
test('当前实例的所有数据和配图引用有效',()=>{
 const site=C.instance(JSON.parse(fs.readFileSync('instance.json')));
 C.services(JSON.parse(fs.readFileSync('services.json')));
 const shares=C.shares(JSON.parse(fs.readFileSync('shares.json')));
 const art=JSON.parse(fs.readFileSync('artwork.json'));
 for(const item of shares.shares) assert.ok(art[item.artwork],item.id);
 assert.notEqual(site.storage.services,site.storage.shares);
});

test('CLI 比较能补齐旧收藏的配图和默认字段，且不会补回删除的条目',()=>{
 const file = {categories:['资料'],shares:[share]};
 const old = {categories:['资料'],shares:[{id:share.id,url:share.url,name:share.name,category:share.category}]};
 assert.deepEqual(C.comparable('shares',old,file), C.comparable('shares',file,file));
 const removed = {...old,shares:[]};
 const diff = C.configDiff('shares',C.comparable('shares',file,file),C.comparable('shares',removed,file),JSON.stringify);
 assert.deepEqual(diff.onlyInFile,[{id:share.id,url:share.url}]);
 assert.equal(diff.browserCount,0);
 assert.deepEqual(removed.shares,[]);
});

test('CLI 能比较旧版无 ID 的条目，但保留现有文件的稳定 ID 和自定义字段',()=>{
 const unkeyed = {categories:['资料'],shares:[{...share,id:undefined}]};
 const browser = {...unkeyed,shares:[share]};
 assert.deepEqual(C.comparable('shares',unkeyed,unkeyed), C.comparable('shares',browser,unkeyed));
 const file = {services:[{...service,id:'fixed',custom:{keep:true}}]};
 const modified = {...file,services:[{...file.services[0],id:'different'}]};
 assert.notDeepEqual(C.comparable('services',file,file), C.comparable('services',modified,file));
 const {next,item} = C.applyCommand('services',file,{action:'update',target:'fixed',changes:{name:'重命名'}},{});
 assert.equal(item.id,'fixed');
 assert.deepEqual(next.services[0].custom,{keep:true});
 assert.equal(file.services[0].name,service.name);
});

test('CLI 新增、编辑、删除按空间验证，规范化 URL 查重和定位',()=>{
 const artwork = {reading:'<path/>'};
 const base = {version:1,categories:['资料'],shares:[share]};
 const {next,item} = C.applyCommand('shares',base,{action:'add',id:'other',changes:{
  name:' 另外一份 ',url:'https://example.com?topic=a#part',category:'学习',artwork:'reading'
 }},artwork);
 assert.equal(item.name,'另外一份');
 assert.equal(item.url,'https://example.com?topic=a#part');
 assert.deepEqual(next.categories,['资料','学习']);
 assert.throws(()=>C.applyCommand('shares',next,{action:'add',id:'duplicate',changes:{
  name:'重复',category:'学习',url:'https://example.com/?topic=a#part'
 }},artwork),/重复/);
 assert.throws(()=>C.applyCommand('shares',next,{action:'update',target:'other',changes:{artwork:'missing'}},artwork),/配图/);
 const updated = C.applyCommand('shares',next,{action:'update',target:'https://example.com/?topic=a#part',changes:{artwork:''}},artwork);
 assert.equal(updated.item.artwork,undefined);
 const deleted = C.applyCommand('shares',updated.next,{action:'delete',target:'other'},artwork);
 assert.equal(deleted.item.id,'other');
 assert.deepEqual(deleted.next.shares.map(row=>row.id),['reading']);
});

test('CLI 只能删除存在且没有链接的分享分类',()=>{
 const before = C.shares({categories:['资料','空分类','另一个'],shares:[share],custom:{keep:true}});
 const run = target=>C.applyCommand('shares',before,{action:'delete-category',target},{});
 assert.throws(()=>run('不存在'),/找不到/);
 assert.throws(()=>run('资料'),/仍有分享/);
 const {next,category} = run('空分类');
 assert.equal(category,'空分类');
 assert.deepEqual(next.categories,['资料','另一个']);
 assert.deepEqual(next.shares,before.shares);
 assert.deepEqual(next.custom,{keep:true});
 assert.deepEqual(before.categories,['资料','空分类','另一个']);
});
