/* Optional instance-owned card imagery. Never reads or writes browser storage. */
const PortalCardMedia = (() => {
  const own = (o,k) => Object.prototype.hasOwnProperty.call(o,k);
  function validate(entry) {
    if (!entry || typeof entry !== 'object') return null;
    // Only instance-local static raster assets; no remote requests or executable URLs.
    if (typeof entry.file !== 'string' || !/^assets\/[A-Za-z0-9_/-]+\.(?:png|jpe?g|webp|avif)$/i.test(entry.file) || entry.file.includes('..')) return null;
    const v = {...entry};
    v.textWidth = Number.isFinite(v.textWidth) ? Math.max(45,Math.min(90,v.textWidth)) : null;
    if (v.crop !== undefined) {
      if (!Array.isArray(v.crop) || v.crop.length!==4 || !v.crop.every(Number.isFinite) || !Array.isArray(v.sourceSize) || v.sourceSize.length!==2 || !v.sourceSize.every(n=>Number.isFinite(n)&&n>0)) return null;
      const [x,y,w,h]=v.crop, [sw,sh]=v.sourceSize;
      if(x<0||y<0||w<=0||h<=0||x+w>sw||y+h>sh) return null;
    }
    v.focus = typeof v.focus==='string' && /^(?:\d+(?:\.\d+)?%|left|right|center) (?:\d+(?:\.\d+)?%|top|bottom|center)$/.test(v.focus) ? v.focus : '50% 50%';
    v.fit = v.fit==='contain'?'contain':'cover';
    v.brightness = Number.isFinite(v.brightness) ? Math.max(.5,Math.min(1.5,v.brightness)) : 1;
    return v;
  }
  function resolve(mapping,space,item) {
    if(item.nonWeb || !mapping || !own(mapping,space)) return null;
    const entries=mapping[space];
    // Full URL deliberately preserves query and hash, and works for old saved IDs.
    return entries && own(entries,item.url) ? validate(entries[item.url]) : null;
  }
  // Only new or re-linked cards need admission checks. Old favorites must still load.
  function changed(before,after) {
    const byUrl=new Map(before.map(item=>[item.url,item]));
    return after.filter(item=>{
      const old=byUrl.get(item.url);
      return !old || old.artwork!==item.artwork || !!old.nonWeb!==!!item.nonWeb;
    });
  }
  async function visibleImage(src,size,crop) {
    const image=new Image();
    image.src=src;
    try { await image.decode(); }
    catch { throw new Error('封面无法加载或解码，请检查本地素材'); }
    if(size && (image.naturalWidth!==size[0] || image.naturalHeight!==size[1]))
      throw new Error('封面 sourceSize 与图片实际尺寸不符');
    const canvas=document.createElement('canvas');
    canvas.width=192;canvas.height=128;
    const ctx=canvas.getContext('2d');
    if(crop) ctx.drawImage(image,...crop,0,0,192,128);
    else ctx.drawImage(image,0,0,192,128);
    if(!ctx.getImageData(0,0,192,128).data.some((value,i)=>i%4===3 && value))
      throw new Error('封面为空或完全透明');
  }
  async function checkCover(mapping,space,item,items,drawings,presentation,probe=visibleImage) {
    const service=space==='services';
    const entry=mapping?.[space]?.[item.url];
    const art=item.artwork;
    if(!service || art!==undefined){
      if(typeof art!=='string' || !art.trim() || !own(drawings,art) || !drawings[art]?.trim())
        throw new Error('缺少专属 SVG 封面，请先在 artwork.json 准备线稿并填写 artwork 键');
      const reused=items.some(other=>other!==item && other.artwork &&
        (other.artwork===art || (own(drawings,other.artwork) && drawings[other.artwork].trim()===drawings[art].trim())));
      if(reused) throw new Error('封面线稿已被其他卡片使用，请准备独立线稿');
      // The caller has already checked every drawing against the same SVG allowlist as startup.
      const svg='<svg xmlns="http://www.w3.org/2000/svg" width="192" height="128" viewBox="0 0 96 64" fill="none" stroke="currentColor"><style>*[fill]{fill:none}</style>'+drawings[art]+'</svg>';
      await probe('data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg));
    }
    const checkFile=async(file,size,crop)=>{
      if(!/^assets\/(?:[A-Za-z0-9_-]+\/)*[A-Za-z0-9_-]+\.(?:png|jpe?g|webp|avif)$/i.test(file) || /^assets\/favicons\//i.test(file))
        throw new Error('封面必须是 assets 下的本地图片，favicon 不算封面');
      await probe(file,size,crop);
    };
    const brand=service && presentation.brand(mapping,item);
    if(service && entry?.brand && entry.brand.iconOnly!==true &&
        (!brand || (own(entry.brand,'darkFile') && !brand.darkFile)))
      throw new Error('封面品牌图片路径无效，请检查 brand.file 和 brand.darkFile');
    if(brand && !brand.iconOnly){
      await checkFile(brand.file);
      if(brand.darkFile) await checkFile(brand.darkFile);
      return {level:1,type:'official-brand',file:brand.file};
    }
    const endpoint=service && presentation.resolve(mapping,item);
    if(endpoint) return {level:3,type:'endpoint',kind:endpoint.kind};
    if(entry && own(entry,'file')){
      const media=resolve(mapping,space,item);
      if(!media) throw new Error('封面路径或裁切无效，请检查 card-media.json');
      if(![1,2].includes(media.level) || (media.level===2)!==(media.type==='generated'))
        throw new Error('原生封面用 level 1，概念封面用 level 2 和 type generated');
      await checkFile(media.file,media.sourceSize,media.crop);
      return {level:media.level,type:media.type||'source',file:media.file};
    }
    if(art) return {level:3,type:'artwork',artwork:art};
    throw new Error('缺少封面，请按完整 URL 在 card-media.json 配图或指定专属 artwork，图标不能代替封面');
  }
  function attach(card,item,space) {
    if(space==='services' && item.artwork && !card.classList.contains('endpoint-card') &&
        own(PortalInstance.artwork,item.artwork)){
      card.classList.add('service-illustrated');
      card.insertAdjacentHTML('afterbegin',PortalVisuals.artwork(item));
    }
    const v=resolve(PortalInstance.cardMedia,space,item);
    if(!v) return;
    if(v.textWidth)card.style.setProperty('--card-media-text-width',v.textWidth+'%');
    const layer=document.createElement('span');layer.className='card-media-layer';layer.setAttribute('aria-hidden','true');
    let visual;
    if(v.crop) {
      const ns='http://www.w3.org/2000/svg';visual=document.createElementNS(ns,'svg');
      visual.setAttribute('viewBox',v.crop.join(' '));visual.setAttribute('preserveAspectRatio','xMidYMin slice');
      const image=document.createElementNS(ns,'image');image.setAttribute('width',v.sourceSize[0]);image.setAttribute('height',v.sourceSize[1]);image.setAttribute('href',v.file);visual.append(image);
    } else {
      visual=document.createElement('img');visual.alt='';visual.src=v.file;
      visual.style.objectPosition=v.focus;visual.style.objectFit=v.fit;
    }
    visual.classList.add('card-media-image');visual.style.filter=`brightness(${v.brightness})`;
    const veil=document.createElement('span');veil.className='card-media-veil';layer.append(visual,veil);
    let tries=0;const probe=new Image();
    const fail=()=>{card.classList.remove('has-card-media','native-card-crop','vivid-card-media');layer.remove();card.style.removeProperty('--card-media-text-width');};
    const succeed=()=>{if(v.crop)visual.firstChild.setAttribute('href',probe.src);else visual.src=probe.src;if(!card.contains(layer))card.prepend(layer);card.classList.add('has-card-media');if(v.crop)card.classList.add('native-card-crop');if(v.vivid===true)card.classList.add('vivid-card-media');};
    // A failed refresh leaves the existing SVG/white card in place, without hiding content.
    probe.onload=succeed;probe.onerror=()=>{if(tries++===0)probe.src=v.file+'?retry=1';else fail();};
    (v.crop?visual.firstChild:visual).addEventListener('error',fail);
    probe.src=v.file;
  }
  return {validate,resolve,attach,changed,checkCover};
})();
if(typeof module!=='undefined') module.exports=PortalCardMedia;
