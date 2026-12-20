// Loads r/cc_project.json into the open CapClip editor as a normal, editable project (see capclip_project.py).
export async function load(log = console.log) {
  const cc = window.capclip, pr = await (await fetch('/media/cc_project.json', {cache: 'no-store'})).json();
  cc.newProject();
  document.querySelector('#projName').value = pr.name;
  const sel = document.querySelector('#aspect'); sel.value = pr.aspect; sel.dispatchEvent(new Event('change', {bubbles: true}));
  cc.S.aspect = pr.aspect;
  const ids = {};
  for (const [name, type] of Object.entries(pr.assets)) {
    const b = await (await fetch('/media/' + name, {cache: 'no-store'})).blob();
    const before = new Set(Object.keys(cc.S.assets));
    await cc.importFiles([new File([b], name, {type})]);
    ids[name] = Object.keys(cc.S.assets).find(k => !before.has(k));
    if (!ids[name]) throw new Error('not imported: ' + name);
  }
  for (const kind of new Set(pr.clips.filter(c => c.sfx).map(c => c.sfx))) {
    const before = new Set(Object.keys(cc.S.assets));
    cc.makeSfx(kind); cc.S.clips.pop();
    ids['sfx:' + kind] = Object.keys(cc.S.assets).find(k => !before.has(k));
  }
  for (const c of pr.clips) {
    const {asset, sfx, p, ...rest} = c, id = ids[sfx ? 'sfx:' + sfx : asset];
    const q = cc.newClip({...rest, kf: rest.kf || {}, ramp: rest.ramp || null});
    if (id) q.assetId = id;
    if (sfx) q.dur = cc.S.assets[id].dur;
    Object.assign(q.p, p);
    cc.S.clips.push(q);
  }
  cc.S.sel = null;
  await cc.saveProject();
  await cc.openProject(cc.PROJ.id);   // redraws the timeline from the saved project
  return {clips: cc.S.clips.length, assets: Object.keys(cc.S.assets).length, total: pr.total};
}

// CapClip's own fast export at 1080p, with AAC at 192 kb/s, saved to long-form/exports/<name> by the local server.
// The finished file is several hundred MB, more than this browser accepts as one Blob: its buffer is sent in parts.
export async function exportTo(name, quality = 14) {
  const conf = AudioEncoder.prototype.configure, click = HTMLAnchorElement.prototype.click, RealBlob = window.Blob;
  let buf = null;
  AudioEncoder.prototype.configure = function (c) { return conf.call(this, c.codec.startsWith('mp4a') ? {...c, bitrate: 192000} : c); };
  HTMLAnchorElement.prototype.click = function () { if (!(this.download && this.href.startsWith('blob:'))) click.call(this); };
  window.Blob = class extends RealBlob {
    constructor(parts, o) { if (o && o.type === 'video/mp4') { buf = parts[0]; parts = []; } super(parts, o); }
  };
  try { await fastExport(1080, 30, quality); } finally {
    AudioEncoder.prototype.configure = conf; HTMLAnchorElement.prototype.click = click; window.Blob = RealBlob;
  }
  if (!buf) throw new Error('export failed: ' + document.querySelector('#toast').textContent);
  const step = 16 << 20;
  for (let i = 0; i * step < buf.byteLength; i++) {
    const r = await fetch(`/save?name=${name}&part=${i}`, {method: 'POST', body: new Uint8Array(buf, i * step, Math.min(step, buf.byteLength - i * step))});
    if (!r.ok) throw new Error('save failed at part ' + i);
  }
  return {name, bytes: buf.byteLength};
}
