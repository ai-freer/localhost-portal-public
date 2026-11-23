/* Shared validation and storage policy; no instance content belongs here. */
const PortalConfig = (() => {
  const fail = message => { throw new Error(message); };
  const text = value => typeof value === 'string' && value.trim();
  function services(data) {
    if (!data || !Array.isArray(data.services) || 'shares' in data) fail('请选择 services.json 服务配置');
    const ids = new Set(), urls = new Set();
    for (const s of data.services) {
      if (!s || !text(s.name) || !text(s.url) || !text(s.category)) fail('每个服务需要名称、地址和分类');
      let url; try { url = new URL(s.url); } catch { fail('服务地址格式无效'); }
      if (['javascript:', 'data:', 'file:', 'vbscript:'].includes(url.protocol) || (!s.nonWeb && !['http:', 'https:'].includes(url.protocol))) fail('网页服务只支持 HTTP(S) 地址');
      if (urls.has(url.href) || (s.id && ids.has(s.id))) fail('服务地址或 ID 重复');
      urls.add(url.href); if (s.id) ids.add(s.id);
      if (s.aliases !== undefined && (!Array.isArray(s.aliases) || s.aliases.some(a=>typeof a!=='string'))) fail('别名应为文本数组');
    }
    return {...data, version:data.version || 1};
  }
  function shares(data) {
    const ALL = '全部分享';
    if (!data || !Array.isArray(data.shares) || !Array.isArray(data.categories) || 'services' in data || data.categories.some(c => !text(c) || c === ALL)) fail('请选择 shares.json 分享配置');
    const ids = new Set(), urls = new Set();
    const items = data.shares.map(s => {
      if (!s || !text(s.name) || !text(s.category) || s.category === ALL || !text(s.url)) fail('每个分享需要标题、分类和地址');
      let url; try { url = new URL(s.url); } catch { fail('分享地址格式无效'); }
      if (!['http:', 'https:'].includes(url.protocol)) fail('分享只支持 HTTP(S) 地址');
      if (s.aliases !== undefined && (!Array.isArray(s.aliases) || s.aliases.some(a=>typeof a!=='string'))) fail('别名应为文本数组');
      if (s.originalName !== undefined && typeof s.originalName !== 'string') fail('原始名称应为文本');
      if (s.date && (typeof s.date !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(s.date) || Number.isNaN(Date.parse(s.date)) || new Date(s.date).toISOString().slice(0,10) !== s.date)) fail('日期格式应为有效的 YYYY-MM-DD');
      if (urls.has(url.href)) fail('配置中存在重复链接');
      urls.add(url.href);
      const id = text(s.id) ? s.id : crypto.randomUUID();
      if (ids.has(id)) fail('配置中存在重复 ID');
      ids.add(id);
      return {...s, id, name:s.name.trim(), category:s.category.trim(), originalName:s.originalName || '', date:s.date || '', aliases:s.aliases || []};
    });
    return {...data, version:data.version || 1, categories:[...new Set([...data.categories, ...items.map(s=>s.category)])], shares:items};
  }
  const validators = {services, shares};
  const sameUrl = (a,b) => new URL(a).href === new URL(b).href;
  const sameEntry = (a,b) => (a.id && a.id === b.id) || sameUrl(a.url,b.url);
  function shareArtwork(items, fileItems) {
    return items.map(item=>{
      const artwork = item.artwork || fileItems.find(original=>sameEntry(item,original))?.artwork;
      return artwork ? {...item,artwork} : item;
    });
  }
  function comparable(kind, data, file) {
    const validated = validators[kind](data);
    const items = kind === 'shares' ? shareArtwork(validated[kind],file[kind]) : validated[kind];
    const withoutId = new Set(file[kind].filter(item=>!item.id).map(item=>new URL(item.url).href));
    return {...validated,[kind]:items.map(item=>{
      if (!withoutId.has(new URL(item.url).href)) return item;
      const copy = {...item};
      delete copy.id;
      return copy;
    })};
  }
  function configDiff(kind, file, browser, stable) {
    const {[kind]:fileItems,...fileMeta} = file;
    const {[kind]:browserItems,...browserMeta} = browser;
    const identity = item => ({id:item.id,url:item.url});
    const missing = (items,other) => items.filter(item=>!other.some(candidate=>sameEntry(item,candidate))).map(identity);
    const changed = fileItems.flatMap(item=>{
      const saved = browserItems.find(candidate=>sameEntry(item,candidate));
      if (!saved) return [];
      const fields = [...new Set([...Object.keys(item),...Object.keys(saved)])]
        .filter(field=>stable(item[field]) !== stable(saved[field]));
      return fields.length ? [{...identity(item),fields}] : [];
    });
    return {
      fileCount:fileItems.length, browserCount:browserItems.length,
      onlyInFile:missing(fileItems,browserItems), onlyInBrowser:missing(browserItems,fileItems), changed,
      orderDiffers:stable(fileItems.map(identity)) !== stable(browserItems.map(identity)),
      metadataDiffers:stable(fileMeta) !== stable(browserMeta),
    };
  }
  function applyCommand(kind, before, command, artwork) {
    const {action,target,changes,id} = command;
    if (kind === 'shares' && action === 'delete-category') {
      if (!before.categories.includes(target)) fail('找不到该分享分类');
      if (before.shares.some(item=>item.category===target)) fail('该分类仍有分享链接，请先移动或删除这些链接');
      const categories = before.categories.filter(category=>category!==target);
      return {next:shares({...before,categories}),category:target};
    }
    let item, items;
    if (action === 'add') {
      item = {...changes,id};
      items = [...before[kind],item];
    } else {
      if (!['update','delete'].includes(action)) fail('未知的 CLI 操作');
      let targetUrl;
      try { targetUrl = new URL(target).href; } catch { /* An ID needs no URL normalization. */ }
      const matches = before[kind].filter(entry=>entry.id === target || new URL(entry.url).href === targetUrl);
      if (matches.length !== 1) fail('找不到唯一条目，请使用 list 核对 ID 或完整 URL');
      const original = matches[0];
      item = action === 'delete' ? original : {...original,...changes};
      items = action === 'delete' ? before[kind].filter(entry=>entry !== original)
        : before[kind].map(entry=>entry === original ? item : entry);
    }
    if (action !== 'delete') {
      for (const field of ['name','url','category']) if (typeof item[field] === 'string') item[field]=item[field].trim();
      if (item.artwork === '') delete item.artwork;
      if (item.artwork !== undefined && !Object.hasOwn(artwork,item.artwork)) fail('配图引用不存在');
    }
    const next = validators[kind]({...before,[kind]:items});
    return {next,item:action === 'delete' ? item : next[kind][items.indexOf(item)]};
  }
  function loadSaved(storage, key, defaults, validate) {
    const raw = storage.getItem(key);
    // Never overwrite saved data during initialization, including on a file version bump.
    return raw === null ? validate(defaults) : validate(JSON.parse(raw));
  }
  function instance(site) {
    if (site?.schemaVersion !== 1 || !text(site.storage?.services) || !text(site.storage?.shares) || site.storage.services === site.storage.shares) fail('实例存储配置无效');
    if (site.canonicalLoopback !== undefined && typeof site.canonicalLoopback !== 'boolean') fail('canonicalLoopback 必须为布尔值');
    if (site.filePersistence !== undefined && typeof site.filePersistence !== 'boolean') fail('filePersistence 必须为布尔值');
    for (const key of ['serviceCategories','shareCategories']) {
      if (!site[key] || typeof site[key] !== 'object' || Array.isArray(site[key])) fail('实例分类配置无效');
      for (const c of Object.values(site[key])) {
        if (!c || (c.tone && !['blue','teal','violet','amber','rose'].includes(c.tone)) || (c.sort && !['manual','date-desc'].includes(c.sort))) fail('分类颜色或排序规则无效');
      }
    }
    return site;
  }
  function canonicalLoopback(site, href) {
    const url = new URL(href);
    if (site.canonicalLoopback !== true || url.protocol !== 'http:' || url.hostname !== 'localhost') return null;
    url.hostname = '127.0.0.1';
    return url.href;
  }
  return {services, shares, shareArtwork, comparable, configDiff, applyCommand, loadSaved, instance, canonicalLoopback};
})();
if (typeof module !== 'undefined') module.exports = PortalConfig;
