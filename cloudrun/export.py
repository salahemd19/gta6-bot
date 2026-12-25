"""Loads the project in the CapClip editor in headless Chrome, saves contact sheets, exports the video."""
import sys, time
from playwright.sync_api import sync_playwright
PORT, NAME = sys.argv[1], sys.argv[2]
FIX = """async () => {
  const want = ['avc1.640028', 'avc1.4d0028', 'avc1.42e028', 'avc1.42002a', 'avc1.42001f'], got = {};
  for (const c of want) { try { got[c] = (await VideoEncoder.isConfigSupported({codec: c, width: 1920, height: 1080, bitrate: 3e7, framerate: 30})).supported; } catch (e) { got[c] = String(e); } }
  const ok = want.find(c => got[c] === true);
  if (ok && ok !== want[0]) {
    const conf = VideoEncoder.prototype.configure, sup = VideoEncoder.isConfigSupported.bind(VideoEncoder);
    VideoEncoder.prototype.configure = function (c) { return conf.call(this, {...c, codec: ok}); };
    VideoEncoder.isConfigSupported = c => sup({...c, codec: ok});
  }
  return {got, ok};
}"""
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required", "--enable-unsafe-swiftshader"])
    pg = b.new_page(viewport={"width": 1600, "height": 900}); pg.set_default_timeout(3600_000)
    pg.on("pageerror", lambda e: print("pageerror", str(e)[:300], flush=True))
    pg.goto(f"http://127.0.0.1:{PORT}/")
    print("encoders", pg.evaluate(FIX), flush=True)
    t = time.time(); r = pg.evaluate("async () => { window.L = await import('/loader.js'); return await L.load(); }"); print("loaded", r, round(time.time() - t), "s", flush=True)
    t = time.time(); print("sheets", pg.evaluate("t => L.sheets(t, 1)", r["total"]), round(time.time() - t), "s", flush=True)
    t = time.time(); x = pg.evaluate("n => L.exportTo(n)", NAME); s = time.time() - t
    print("export", x, round(s), "s", round(r["total"] * 30 / s, 1), "frames/s", flush=True)
    b.close()
