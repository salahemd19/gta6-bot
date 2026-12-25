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

// Contact sheets of the loaded montage, one frame every `step` seconds, straight from the editor: every graphic is
// checked BEFORE the export, so a video is exported once. Saved to the project's render folder as sheet_<n>.jpg.
export async function sheets(total, step = 1, perSheet = 60) {
  const cols = 6, w = 320, h = 180, n = Math.ceil(total / step), made = [];
  const cv = document.createElement('canvas'), g = cv.getContext('2d');
  EXPORTING = true; OFFLINE = true;
  try {
    for (let i = 0; i < n; i++) {
      const k = i % perSheet;
      if (k === 0) { cv.width = cols * w; cv.height = Math.ceil(Math.min(perSheet, n - i) / cols) * h; }
      const t = Math.min(total - 0.05, i * step + step / 2);
      window.capclip.S.t = t; await seekAll(t); render();
      const x = k % cols * w, y = Math.floor(k / cols) * h;
      g.drawImage(stage, x, y, w, h);
      g.font = 'bold 18px Arial'; g.lineWidth = 4; g.strokeStyle = '#000'; g.fillStyle = '#ff0';
      g.strokeText(t.toFixed(1), x + 4, y + 18); g.fillText(t.toFixed(1), x + 4, y + 18);
      if (k === perSheet - 1 || i === n - 1) {
        const name = `sheet_${made.length}.jpg`, b = await new Promise(r => cv.toBlob(r, 'image/jpeg', 0.85));
        const r = await fetch('/save?name=' + name, {method: 'POST', body: b});
        if (!r.ok) throw new Error('sheet not saved');
        made.push(name);
      }
    }
  } finally { EXPORTING = false; OFFLINE = false; window.capclip.S.t = 0; }
  return made;
}
