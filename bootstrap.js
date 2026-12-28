/* Load the instance before loading the shared UI. Configuration remains single-source JSON. */
(async () => {
  try {
    if (location.protocol === 'file:') throw new Error('请通过本地 HTTP 服务打开本项目，不能直接双击 HTML。参见 README.md。');
    async function json(file) {
      const response = await fetch(file, {cache:'no-store'});
      if (!response.ok) throw new Error(`无法读取 ${file}（${response.status}）`);
      return response.json();
    }
    const [site, services, shares, artwork] = await Promise.all(['instance.json','services.json','shares.json','artwork.json'].map(json));
    PortalConfig.instance(site); PortalConfig.services(services); PortalConfig.shares(shares);
    const canonical = PortalConfig.canonicalLoopback(site, location.href);
    if (canonical) { location.replace(canonical); return; }
    // Only inert local SVG drawing elements are allowed in instance artwork.
    const tags = new Set(['path','rect','circle','ellipse','line','polyline','polygon','g']);
    const attrs = new Set(['d','x','y','x1','x2','y1','y2','width','height','rx','ry','r','cx','cy','points','class','fill','stroke','stroke-width','stroke-dasharray','stroke-linecap','stroke-linejoin','opacity','transform']);
    function validateDrawings(artwork) {
      if(!artwork || typeof artwork!=='object' || Array.isArray(artwork)) throw new Error('artwork.json 必须是对象');
      for (const drawing of Object.values(artwork)) {
        if (typeof drawing !== 'string') throw new Error('配图必须是 SVG 图形片段');
        const doc = new DOMParser().parseFromString(`<svg xmlns="http://www.w3.org/2000/svg">${drawing}</svg>`, 'image/svg+xml');
        if (doc.querySelector('parsererror') || /<!|<\?/.test(drawing)) throw new Error('配图 SVG 无效');
        for (const el of doc.documentElement.querySelectorAll('*')) {
          if (!tags.has(el.localName) || [...el.attributes].some(a=>!attrs.has(a.name) || /url\s*\(/i.test(a.value))) throw new Error('配图只能包含本地静态线稿');
        }
      }
    }
    validateDrawings(artwork);
    let cardMedia = {};
    try { cardMedia = await json('card-media.json'); } catch { /* Optional imagery must never prevent navigation. */ }
    window.PortalInstance = {site, services, shares, artwork, cardMedia};
    const stable = value => JSON.stringify(value, function(key, item) {
      if (item && typeof item === 'object' && !Array.isArray(item)) return Object.fromEntries(Object.entries(item).sort(([a],[b])=>a.localeCompare(b)));
      return item;
    });
    async function readConfig(kind) {
      const response = await fetch(kind+'.json', {cache:'no-store'});
      if (!response.ok) throw new Error('无法读取当前配置文件');
      const body = await response.text();
      return {data:JSON.parse(body), body, revision:response.headers.get('ETag')};
    }
    async function writeConfig(kind, body, revision) {
      const response = await fetch(kind+'.json', {
        method:'PUT',
        headers:{'Content-Type':'application/json','X-Portal-Write':'1','If-Match':revision},
        body,
      });
      if (response.status === 409) throw new Error('配置文件刚被修改，请刷新并核对后重试');
      if (!response.ok) throw new Error('写入本地配置失败，未保存修改');
    }

    async function coverAssets() {
      const drawings=await json('artwork.json');
      validateDrawings(drawings);
      const response=await fetch('card-media.json',{cache:'no-store'});
      if(!response.ok && response.status!==404) throw new Error('无法读取封面配置');
      const mapping=response.ok ? await response.json() : {};
      return {artwork:drawings,cardMedia:mapping};
    }
    async function checkCovers(kind,items,targets,assets) {
      const other=kind==='services' ? 'shares' : 'services';
      const otherItems=PortalConfig.loadSaved(localStorage,site.storage[other],PortalInstance[other],PortalConfig[other])[other];
      const all=[...items,...otherItems];
      const checks=[];
      for(const item of targets){
        try {
          const cover=await PortalCardMedia.checkCover(assets.cardMedia,kind,item,all,assets.artwork,PortalServicePresentation);
          checks.push({id:item.id,name:item.name,cover});
        } catch(error) {
          checks.push({id:item.id,name:item.name,error:error.message});
        }
      }
      return checks;
    }
    async function requireCovers(kind,before,next,assets) {
      const targets=PortalCardMedia.changed(before[kind],next[kind]);
      if(!targets.length) return;
      assets ??= await coverAssets();
      const checks=await checkCovers(kind,next[kind],targets,assets);
      const failed=checks.find(check=>check.error);
      if(failed) throw new Error(failed.name+'：'+failed.error);
      // Reused tabs may predate the freshly prepared media and SVG files.
      Object.assign(PortalInstance,assets);
      return checks[0].cover;
    }

    window.PortalFileStore = {
      enabled: site.filePersistence === true,
      async refreshCovers(event,previous,next) {
        // A different tab saved new artwork. Never replace a newer storage event.
        if(!event.isTrusted || !event.newValue) return true;
        if(!PortalCardMedia.changed(previous,next).length) return true;
        try {
          const assets=await coverAssets();
          if(localStorage.getItem(event.key)!==event.newValue) return false;
          Object.assign(PortalInstance,assets);
        } catch { /* Retain the last usable images if the optional files are offline. */ }
        return localStorage.getItem(event.key)===event.newValue;
      },
      async save(kind, before, next, checkBrowser, assets) {
        if(!checkBrowser){
          const raw=localStorage.getItem(site.storage[kind]);
          checkBrowser=()=>{
            if(localStorage.getItem(site.storage[kind])!==raw) throw new Error('浏览器收藏刚被修改，请重试');
          };
        }
        const cover=await requireCovers(kind,before,next,assets);
        if (!this.enabled) { checkBrowser(); return; }
        const original = await readConfig(kind);
        if (!original.revision) throw new Error('本地保存服务不可用，未保存修改');
        const current = PortalConfig.comparable(kind, original.data, original.data);
        const baseline = PortalConfig.comparable(kind, before, original.data);
        if (stable(current) !== stable(baseline)) throw new Error('配置文件与浏览器收藏不一致，请先用 status 核对并合并');
        const body = JSON.stringify(PortalConfig[kind](next),null,2)+'\n';
        checkBrowser();
        await writeConfig(kind, body, original.revision);
        return {cover,rollback:async () => {
          // Roll back only while the file still contains this exact write.
          const bytes = new TextEncoder().encode(body);
          const digest = await crypto.subtle.digest('SHA-256', bytes);
          const revision = Array.from(new Uint8Array(digest), n=>n.toString(16).padStart(2,'0')).join('');
          await writeConfig(kind, original.body, revision);
        }};
      }
    };

    async function cacheCliFavicon(source, request) {
      if (!source) return null;
      try {
        const image = new Image();
        image.src = source;
        await image.decode();
        const {naturalWidth:width,naturalHeight:height} = image;
        if (!width || !height || width > 4096 || height > 4096) return null;
        const canvas = document.createElement('canvas');
        canvas.width = canvas.height = 64;
        const scale = 64 / Math.max(width,height);
        const w = width*scale, h = height*scale;
        canvas.getContext('2d').drawImage(image,(64-w)/2,(64-h)/2,w,h);
        const payload = canvas.toDataURL('image/png').split(',')[1];
        const cached = await request('favicon',payload);
        return cached.ok ? (await cached.json()).file : null;
      } catch {
        return null;
      }
    }

    const cliOrigin = location.hostname === '127.0.0.1' && location.protocol === 'http:';

    async function runCli(bridge, browserTab) {
      const [,port,ticket] = bridge;
      const endpoint = 'http://127.0.0.1:'+port;
      const request = (action, body) => fetch(endpoint+'/'+action+'/'+ticket, {
        method:'POST', credentials:'omit', redirect:'error', body,
        headers:{Accept:'application/vnd.portal.cover+json'},
      });
      const claim = await request('claim');
      if (claim.status === 409) return; // Another tab in this profile already accepted it.
      if (!claim.ok) throw new Error('无法获取 CLI 请求');
      const command = await claim.json();
      let result;
      try {
        const kind = command.space;
        if (!['services','shares'].includes(kind)) throw new Error('无效的配置空间');
        const raw = localStorage.getItem(site.storage[kind]);
        const {data:file} = await readConfig(kind);
        const before = PortalConfig[kind](raw === null ? file : JSON.parse(raw));
        if (kind === 'shares') before.shares = PortalConfig.shareArtwork(before.shares, file.shares);
        const online = PortalConfig.comparable(kind, before, file);
        const onDisk = PortalConfig.comparable(kind, file, file);
        const inSync = stable(online) === stable(onDisk);
        let data;
        if (command.action === 'covers') {
          const checks=await checkCovers(kind,before[kind],before[kind],await coverAssets());
          const missing=checks.filter(check=>check.error);
          data={space:kind,inSync,total:checks.length,covered:checks.length-missing.length,missing};
        } else if (command.action === 'status') {
          data = {space:kind, inSync, browserSaved:raw !== null, ...PortalConfig.configDiff(kind, onDisk, online, stable)};
        } else {
          if (!PortalFileStore.enabled) throw new Error('实例未启用文件写入，未修改收藏');
          if (!inSync) throw new Error('配置文件与浏览器收藏不一致，请先用 status 核对并合并');
          const needsArtwork=command.action==='add' || command.changes?.artwork!==undefined;
          const assets=needsArtwork ? await coverAssets() : null;
          const currentArtwork=assets?.artwork || PortalInstance.artwork;
          const {next,item,category} = PortalConfig.applyCommand(kind, before, command, currentArtwork);
          if (kind === 'services' && command.action === 'add' && !item.nonWeb) {
            const file = await cacheCliFavicon(command.favicon,request);
            if (file) item.favicon = {file,origin:new URL(item.url).origin};
          }
          const checkBrowser = () => {
            if (localStorage.getItem(site.storage[kind]) !== raw) throw new Error('浏览器收藏刚被修改，请重试');
          };
          const {rollback,cover} = await PortalFileStore.save(kind, before, next, checkBrowser, assets);
          const updated = JSON.stringify(next);
          try {
            checkBrowser();
            localStorage.setItem(site.storage[kind], updated);
          } catch (error) {
            try { await rollback(); }
            catch { throw new Error('浏览器未保存，文件回滚遇到冲突。请用 status 核对后再操作'); }
            throw new Error('浏览器未保存，文件已回滚：'+error.message);
          }
          PortalInstance[kind] = next;
          // Native storage events reach the other tabs; also update the tab that handled this request.
          window.dispatchEvent(new StorageEvent('storage', {
            key:site.storage[kind], oldValue:raw, newValue:updated, storageArea:localStorage,
          }));
          data = {space:kind, action:command.action, inSync:true, entry:item, category, cover};
        }
        result = {ok:true,data:{...data,browserTab}};
      } catch (error) {
        result = {ok:false,error:error.message};
      }
      const finish = await request('finish',JSON.stringify(result));
      if (!finish.ok) throw new Error('CLI 未收到结果');
      return result.ok ? (['status','covers'].includes(command.action) ? 'CLI 已完成检查' : 'CLI 已同步本地配置与浏览器收藏') : 'CLI：'+result.error;
    }
    const bridge = cliOrigin && /^#portal-cli=(\d{1,5})\.([A-Za-z0-9_-]{32})$/.exec(location.hash);
    async function subscribeCli() {
      if (!cliOrigin || !navigator.locks || typeof EventSource === 'undefined') return;
      const profile = await navigator.locks.request('portal-cli-profile', () => {
        const key = site.storage.services+':cli-profile';
        const current = localStorage.getItem(key);
        if (/^[a-f0-9]{32}$/.test(current)) return current;
        const generated = crypto.randomUUID().replaceAll('-','');
        localStorage.setItem(key,generated);
        return generated;
      });
      const ua = navigator.userAgent;
      const browser = /Edg\//.test(ua) ? 'edge' : /Firefox\//.test(ua) ? 'firefox'
        : /OPR\//.test(ua) || navigator.brave ? 'other' : /Chrome\//.test(ua) ? 'chrome'
        : /Safari\//.test(ua) ? 'safari' : 'other';
      const path = '/cli-events?'+new URLSearchParams({profile,browser});
      let disconnect;
      function connect(takeOver = false) {
        if (disconnect) return;
        const controller = new AbortController();
        let release;
        const hold = new Promise(resolve=>{ release = resolve; });
        disconnect = () => { controller.abort(); release(); };
        const options = takeOver ? {steal:true} : {signal:controller.signal};
        // One stream per profile keeps the browser's same-origin connection slots free.
        navigator.locks.request(site.storage.services+':cli-stream',options,async () => {
          if (controller.signal.aborted) return;
          const events = new EventSource(path);
          try {
            events.onmessage = async ({data}) => {
              try {
                const {port,ticket} = JSON.parse(data);
                if (Number.isInteger(port) && port >= 1024 && port <= 65535 && /^[A-Za-z0-9_-]{32}$/.test(ticket)) {
                  await runCli([null,port,ticket],'reused');
                }
              } catch {
                // The CLI may have exited before this tab could claim its request.
              }
            };
            await hold;
          } finally {
            events.close();
          }
        }).catch(()=>release()).finally(()=>{ disconnect = undefined; });
      }
      window.addEventListener('pagehide',()=>disconnect?.());
      window.addEventListener('pageshow',event=>{ if (event.persisted) connect(); });
      document.addEventListener('visibilitychange',()=>{ if (!document.hidden) connect(); });
      connect(Boolean(bridge));
    }

    let cliNotice;
    if (bridge) {
      history.replaceState(null, '', location.pathname+location.search);
      try { cliNotice = await runCli(bridge,'opened'); }
      catch (error) { cliNotice = 'CLI：'+error.message; }
    }
    PortalConfig.loadSaved(localStorage, site.storage.services, services, PortalConfig.services);
    PortalConfig.loadSaved(localStorage, site.storage.shares, shares, PortalConfig.shares);
    document.title = site.title || '服务导航';
    const brand = document.querySelector('.brand');
    brand.lastChild.textContent = ' ' + (site.brand || '导航');
    brand.setAttribute('aria-label', (site.brand || '导航') + '，返回首页');
    document.querySelector('#instance-address').textContent = location.host;
    document.querySelector('#instance-note').textContent = site.sidebarNote || '';
    document.querySelector('.workspace h1').textContent = site.servicesTitle || '服务导航';
    document.querySelector('.workspace .subtitle').textContent = site.servicesSubtitle || '';
    document.querySelector('#quick-url').textContent = new URL('./', location.href).href + '?q=%s';
    document.querySelector('#quick-example').textContent = site.quickExample || '示例';
    for (const src of ['visuals.js','services.js','shares.js']) {
      await new Promise((resolve,reject)=>{
        const script = document.createElement('script');
        script.src = src + '?v=0.3.7-covers';
        script.onload=resolve; script.onerror=()=>reject(new Error(`无法加载 ${src}`));
        document.body.append(script);
      });
    }
    if (cliNotice) toast(cliNotice);
    subscribeCli().catch(()=>{}); // Without a background tab, the CLI opens one as needed.
  } catch (error) {
    const notice = document.createElement('p'); notice.setAttribute('role','alert');
    notice.textContent = '导航未能加载：' + error.message + '。已有浏览器配置未被修改。';
    document.querySelector('.workspace').prepend(notice);
  }
})();
