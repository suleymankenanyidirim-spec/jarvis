/* J.A.R.V.I.S. mobil — v3.2 KAMERA MODU
 * Canlı kamera + turkuaz HUD. Modlar:
 *   hud     : normal görüntü, nişangâh, pusula şeridi, ufuk çizgisi, saat
 *   gece    : gece görüşü (otomatik kazanç, yeşil fosfor, tarama çizgileri, kumlanma)
 *   termal  : parlaklıktan sahte-termal renk paleti (gerçek ısı ölçmez) + en parlak nokta
 *   tarama  : hologram / kenar algılama (Sobel), tarayan çizgi
 *   tanima  : nesne tanıma (TensorFlow COCO-SSD, ilk açılışta internetten yüklenir) + yüz bulma
 *   qr      : QR / barkod okuyucu (BarcodeDetector, yoksa jsQR)
 *   hareket : hareket algılayıcı / nöbet modu (alarm: titreşim + bip)
 * Ortak: ön/arka kamera, fener, yakınlaştırma (iki parmak + kaydırıcı), fotoğraf, video kaydı,
 *   "NE GÖRÜYORSUN?" / "YAZIYI OKU" / sesli soru: kare yapay zekâya (Gemini / OpenAI / Claude) gönderilir.
 * Saf yardımcılar (testli): coverRect, thermalLut, nightVision, sobel, motion, parseCameraCommand.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.JarvisCamera = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const MODES = ["hud", "gece", "termal", "tarama", "tanima", "qr", "hareket"];
  const MODE_NAME = { hud: "HUD", gece: "GECE GÖRÜŞÜ", termal: "TERMAL", tarama: "TARAMA", tanima: "TANIMA", qr: "QR / BARKOD", hareket: "HAREKET" };
  const MODE_SHORT = { hud: "HUD", gece: "GECE", termal: "TERMAL", tarama: "TARAMA", tanima: "TANIMA", qr: "QR", hareket: "HAREKET" };
  const CDN = {
    tf: "https://cdn.jsdelivr.net/npm/@tensorflow/tfjs@4.22.0/dist/tf.min.js",
    coco: "https://cdn.jsdelivr.net/npm/@tensorflow-models/coco-ssd@2.2.3/dist/coco-ssd.min.js",
    jsqr: "https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.min.js",
  };
  const COCO_TR = {
    person: "insan", bicycle: "bisiklet", car: "araba", motorcycle: "motosiklet", airplane: "uçak", bus: "otobüs", train: "tren",
    truck: "kamyon", boat: "tekne", "traffic light": "trafik ışığı", "fire hydrant": "yangın musluğu", "stop sign": "dur levhası",
    "parking meter": "park sayacı", bench: "bank", bird: "kuş", cat: "kedi", dog: "köpek", horse: "at", sheep: "koyun", cow: "inek",
    elephant: "fil", bear: "ayı", zebra: "zebra", giraffe: "zürafa", backpack: "sırt çantası", umbrella: "şemsiye", handbag: "el çantası",
    tie: "kravat", suitcase: "valiz", frisbee: "frizbi", skis: "kayak", snowboard: "snowboard", "sports ball": "top", kite: "uçurtma",
    "baseball bat": "beyzbol sopası", "baseball glove": "beyzbol eldiveni", skateboard: "kaykay", surfboard: "sörf tahtası",
    "tennis racket": "tenis raketi", bottle: "şişe", "wine glass": "kadeh", cup: "fincan", fork: "çatal", knife: "bıçak", spoon: "kaşık",
    bowl: "kase", banana: "muz", apple: "elma", sandwich: "sandviç", orange: "portakal", broccoli: "brokoli", carrot: "havuç",
    "hot dog": "sosisli", pizza: "pizza", donut: "çörek", cake: "pasta", chair: "sandalye", couch: "kanepe", "potted plant": "saksı bitkisi",
    bed: "yatak", "dining table": "masa", toilet: "klozet", tv: "televizyon", laptop: "dizüstü bilgisayar", mouse: "fare", remote: "kumanda",
    keyboard: "klavye", "cell phone": "telefon", microwave: "mikrodalga", oven: "fırın", toaster: "tost makinesi", sink: "lavabo",
    refrigerator: "buzdolabı", book: "kitap", clock: "saat", vase: "vazo", scissors: "makas", "teddy bear": "oyuncak ayı",
    "hair drier": "saç kurutma makinesi", toothbrush: "diş fırçası",
  };

  // ============================================================ saf yardımcılar
  /** Videoyu ekranı dolduracak şekilde kırpma dikdörtgeni (object-fit: cover) + dijital yakınlaştırma. */
  function coverRect(vw, vh, cw, ch, zoom) {
    zoom = Math.max(1, zoom || 1);
    const scale = Math.max(cw / vw, ch / vh) * zoom;
    const sw = cw / scale, sh = ch / scale;
    return { sx: (vw - sw) / 2, sy: (vh - sh) / 2, sw, sh, scale };
  }
  /** Sahte-termal palet: 256 girişlik [r,g,b] tablosu (siyah→mavi→mor→kırmızı→turuncu→sarı→beyaz). */
  function thermalLut() {
    const stops = [[0, 0, 0, 0], [.15, 20, 0, 90], [.35, 120, 0, 160], [.55, 220, 30, 60], [.75, 255, 140, 0], [.9, 255, 230, 40], [1, 255, 255, 255]];
    const lut = new Uint8Array(256 * 3);
    for (let i = 0; i < 256; i++) {
      const v = i / 255;
      let k = 0; while (k < stops.length - 2 && v > stops[k + 1][0]) k++;
      const a = stops[k], b = stops[k + 1], f = (v - a[0]) / (b[0] - a[0] || 1);
      for (let c = 0; c < 3; c++) lut[i * 3 + c] = Math.round(a[c + 1] + (b[c + 1] - a[c + 1]) * f);
    }
    return lut;
  }
  const lumOf = (d, i) => (d[i] * 77 + d[i + 1] * 150 + d[i + 2] * 29) >> 8;
  /** RGBA dizisini parlaklığa çevirir (Uint8Array, piksel başına 1 bayt). */
  function luminance(d, out) {
    const n = d.length >> 2;
    out = out && out.length === n ? out : new Uint8Array(n);
    for (let p = 0, i = 0; p < n; p++, i += 4) out[p] = lumOf(d, i);
    return out;
  }
  /** Termal: yerinde boyar. Dönüş: en parlak noktanın indeksi ve değeri. */
  function thermal(d, lut) {
    let best = -1, bi = 0;
    for (let i = 0, p = 0; i < d.length; i += 4, p++) {
      const l = lumOf(d, i);
      if (l > best) { best = l; bi = p; }
      d[i] = lut[l * 3]; d[i + 1] = lut[l * 3 + 1]; d[i + 2] = lut[l * 3 + 2];
    }
    return { index: bi, value: best };
  }
  /** Gece görüşü: ortalama parlaklığa göre otomatik kazanç, yeşil fosfor, tarama çizgisi, kumlanma. Dönüş: kazanç. */
  function nightVision(d, w, seed) {
    let sum = 0; const n = d.length >> 2;
    for (let i = 0; i < d.length; i += 16) sum += lumOf(d, i);
    const mean = sum / Math.max(1, n / 4);
    const gain = Math.max(1, Math.min(6, 115 / Math.max(1, mean)));
    let s = (seed >>> 0) || 1;
    for (let i = 0, p = 0; i < d.length; i += 4, p++) {
      s = (s * 1664525 + 1013904223) >>> 0;
      let v = lumOf(d, i) * gain + ((s >>> 24) - 128) * 0.12;
      if (((p / w) | 0) % 2) v *= 0.82;
      v = v < 0 ? 0 : v > 255 ? 255 : v;
      d[i] = v * 0.22; d[i + 1] = v; d[i + 2] = v * 0.35;
    }
    return gain;
  }
  /** Sobel kenar algılama → turkuaz hologram. lum: parlaklık dizisi (w*h). */
  function sobel(d, lum, w, h) {
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const p = y * w + x, i = p * 4;
      let v = 0;
      if (x > 0 && y > 0 && x < w - 1 && y < h - 1) {
        const a = lum[p - w - 1], b = lum[p - w], c = lum[p - w + 1], e = lum[p - 1], f = lum[p + 1], g = lum[p + w - 1], k = lum[p + w], m = lum[p + w + 1];
        const gx = -a - 2 * e - g + c + 2 * f + m, gy = -a - 2 * b - c + g + 2 * k + m;
        v = Math.min(255, (Math.abs(gx) + Math.abs(gy)) * 0.9);
      }
      const base = lum[p] * 0.1;
      d[i] = base * 0.3 + v * 0.17; d[i + 1] = base + v * 0.9; d[i + 2] = base + v * 0.84;
    }
  }
  /** Hareket: arka plan modeline (bg, Float32Array) göre fark. Pikselleri boyar, bg'yi günceller.
   *  Dönüş: { ratio: hareketli piksel oranı, box: [x0,y0,x1,y1] | null } (çalışma çözünürlüğünde). */
  function motion(d, lum, bg, w, h, thr) {
    thr = thr || 28;
    let moved = 0, x0 = w, y0 = h, x1 = -1, y1 = -1;
    const first = !bg.inited;
    for (let p = 0, i = 0; p < lum.length; p++, i += 4) {
      const l = lum[p];
      if (first) { bg[p] = l; continue; }
      const diff = Math.abs(l - bg[p]);
      bg[p] = bg[p] * 0.92 + l * 0.08;
      if (diff > thr) {
        moved++;
        const x = p % w, y = (p / w) | 0;
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
        d[i] = 255; d[i + 1] = 60 + (d[i + 1] >> 2); d[i + 2] = 70;
      } else { d[i] *= 0.55; d[i + 1] *= 0.6; d[i + 2] *= 0.6; }
    }
    bg.inited = true;
    const ratio = moved / lum.length;
    return { ratio, box: x1 >= 0 && ratio > 0.002 ? [x0, y0, x1, y1] : null };
  }
  /** Türkçe kamera komutunu çözer. Dönüş: null ya da { action, mode?, on?, question? }.
   *  action: open | close | mode | photo | rec | stoprec | torch | flip | analyze | read */
  function parseCameraCommand(text, camOpen) {
    const t = String(text || "").toLocaleLowerCase("tr-TR").replace(/[.,!?]+/g, " ").replace(/\s+/g, " ").trim();
    if (!t) return null;
    const modeOf = () => {
      if (/gece (görüş|mod)|karanlık mod/.test(t)) return "gece";
      if (/termal|ısı (kamera|görüş|mod)/.test(t)) return "termal";
      if (/tarama|hologram|kenar (algıla|mod)|röntgen/.test(t)) return "tarama";
      if (/nesne (tanı|algıla|bul)|tanıma mod|obje/.test(t)) return "tanima";
      if (/\bqr\b|karekod|barkod/.test(t)) return "qr";
      if (/hareket (algıla|sensör|mod)|güvenlik mod|nöbet/.test(t)) return "hareket";
      if (/normal mod|hud mod|normal kamera/.test(t)) return "hud";
      return null;
    };
    const camWord = /kamera/.test(t);
    if (camWord && /(kapat|kapa|çık|durdur)/.test(t) && !/kayd/.test(t)) return { action: "close" };
    if (camOpen && /^(kapat|kapa|çık|çıkış|geri|tamam kapat)$/.test(t)) return { action: "close" };
    const mode = modeOf();
    if (/(fotoğraf|foto|resim) (çek|al)|ekran(ı)? yakala|çek bakalım/.test(t)) return { action: "photo" };
    if (/(kaydı|kayıt|videoyu?) (durdur|bitir|kapat)/.test(t)) return { action: "stoprec" };
    if (/(video|kayıt|kayda) (çek|başla|al|başlat)|kaydet(meye)? başla/.test(t)) return { action: "rec" };
    if (/(fener|flaş|ışı)[a-zçğıöşü]*\s+(.*\s)?(kapat|söndür)/.test(t)) return { action: "torch", on: false };
    if (/(fener|flaş|ışı)[a-zçğıöşü]*\s+(.*\s)?(aç|yak)/.test(t)) return { action: "torch", on: true };
    if (/(ön|arka|selfi) kamera|kamerayı çevir|kamera değiştir/.test(t)) return { action: "flip", to: /ön|selfi/.test(t) ? "user" : (/arka/.test(t) ? "environment" : "") };
    if (mode) return { action: camOpen ? "mode" : "open", mode };
    if (camWord && /(aç|başlat|göster|çalıştır|modu|moduna)/.test(t)) return { action: "open", mode: null };
    if (camOpen && /(yazı(yı|ları)?|metni?) (oku|okur musun)|ne yazıyor/.test(t)) return { action: "read", question: text };
    if (!camOpen && /(kamerayla|kameradan|şu) (yazıyı|metni) oku/.test(t)) return { action: "read", question: text };
    if (/ne görüyorsun|neye bakıyorum|önümde ne var|etrafımda ne var|kameraya bak/.test(t)) return { action: "analyze", question: text };
    if (camOpen) return { action: "analyze", question: text };      // kamera açıkken her soru görüntü hakkında
    return null;
  }

  // ============================================================ tarayıcı kısmı
  function loadScript(url) {
    return new Promise((res, rej) => {
      if (document.querySelector(`script[data-src="${url}"]`)) { const s = document.querySelector(`script[data-src="${url}"]`); if (s.dataset.ok) return res(); s.addEventListener("load", () => res()); s.addEventListener("error", rej); return; }
      const s = document.createElement("script");
      s.src = url; s.async = true; s.crossOrigin = "anonymous"; s.dataset.src = url;
      s.onload = () => { s.dataset.ok = "1"; res(); }; s.onerror = () => rej(new Error("yüklenemedi: " + url));
      document.head.appendChild(s);
    });
  }
  const TEAL = "44,229,213";
  const tc = (a) => `rgba(${TEAL},${a})`;

  function create(opts) {
    opts = opts || {};
    const $ = (id) => document.getElementById(id);
    const root = $("cam"), video = $("camVideo"), cv = $("camCanvas"), ctx = cv.getContext("2d");
    const work = document.createElement("canvas"), wctx = work.getContext("2d", { willReadFrequently: true });
    const lut = thermalLut();
    const say = opts.say || (() => {});
    const note = (t) => { (opts.note || (() => {}))(t); if (S.open) info(t, 5000); };
    const store = opts.store || { get: () => ({}), set: () => {} };
    const saved = Object.assign({ mode: "hud", facing: "environment", motionSens: 2, announce: true }, store.get() || {});

    const S = {
      open: false, mode: MODES.includes(saved.mode) ? saved.mode : "hud", facing: saved.facing === "user" ? "user" : "environment",
      stream: null, track: null, caps: {}, torch: false, zoom: 1, hwZoom: false, W: 0, H: 0, D: 1,
      raf: 0, last: 0, seed: 1, lum: null, bg: null, info: "", gain: 1, hot: null, motion: null,
      dets: [], faces: [], detBusy: false, lastDet: 0, model: null, modelState: "", faceDet: null,
      qr: null, qrBusy: false, lastQr: 0, barcode: null, rec: null, recChunks: [], recStart: 0,
      heading: null, tiltX: 0, tiltY: 0, alarmAt: 0, armedAt: 0, announced: {}, lastShot: null, busyAsk: false,
    };

    // ------------------------------------------------------------ açma / kapama
    async function open(mode) {
      if (mode && MODES.includes(mode)) S.mode = mode;
      if (S.open) { setMode(S.mode); return true; }
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        note("Bu tarayıcı kameraya erişemiyor. Kamera için sayfanın https (GitHub Pages) üzerinden açılması gerekir.");
        return false;
      }
      root.hidden = false; requestAnimationFrame(() => root.classList.add("open"));
      S.open = true; opts.onOpen && opts.onOpen();
      orientationOn();
      const ok = await startStream();
      if (!ok) { close(); return false; }
      setMode(S.mode, true);
      S.raf = requestAnimationFrame(frame);
      return true;
    }
    function close() {
      if (S.rec) stopRec();
      S.open = false; cancelAnimationFrame(S.raf); S.raf = 0;
      stopStream();
      root.classList.remove("open"); setTimeout(() => { if (!S.open) root.hidden = true; }, 220);
      orientationOff();
      opts.onClose && opts.onClose();
    }
    async function startStream() {
      stopStream();
      const want = { video: { facingMode: { ideal: S.facing }, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false };
      try { S.stream = await navigator.mediaDevices.getUserMedia(want); }
      catch (e) {
        try { S.stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false }); }
        catch (e2) {
          const why = e2.name === "NotAllowedError" ? "Kamera izni verilmedi. Tarayıcı adres çubuğundaki kilit simgesinden izin verin."
            : e2.name === "NotFoundError" ? "Kamera bulunamadı." : "Kamera açılamadı: " + (e2.message || e2.name);
          note(why); return false;
        }
      }
      video.srcObject = S.stream;
      video.classList.toggle("mirror", S.facing === "user");
      try { await video.play(); } catch (_) {}
      S.track = S.stream.getVideoTracks()[0];
      S.caps = (S.track && S.track.getCapabilities) ? S.track.getCapabilities() : {};
      S.torch = false; S.zoom = 1;
      S.hwZoom = !!(S.caps.zoom && S.caps.zoom.max > S.caps.zoom.min);
      const z = $("camZoom");
      if (S.hwZoom) { z.min = S.caps.zoom.min; z.max = Math.min(S.caps.zoom.max, 10); z.step = S.caps.zoom.step || 0.1; z.value = (S.track.getSettings().zoom || S.caps.zoom.min); S.zoom = +z.value; }
      else { z.min = 1; z.max = 5; z.step = 0.1; z.value = 1; }
      $("camTorch").hidden = !S.caps.torch;
      $("camTorch").classList.remove("on");
      S.bg = null;
      return true;
    }
    function stopStream() {
      if (S.stream) S.stream.getTracks().forEach((t) => { try { t.stop(); } catch (_) {} });
      S.stream = null; S.track = null; video.srcObject = null;
    }
    async function flip(to) {
      S.facing = to || (S.facing === "user" ? "environment" : "user");
      saved.facing = S.facing; store.set(saved);
      if (S.open) await startStream();
    }
    async function torch(on) {
      if (!S.track || !S.caps.torch) { note("Bu kamerada fener desteklenmiyor."); return; }
      S.torch = on === undefined ? !S.torch : !!on;
      try { await S.track.applyConstraints({ advanced: [{ torch: S.torch }] }); } catch (_) { S.torch = false; }
      $("camTorch").classList.toggle("on", S.torch);
    }
    async function setZoom(z) {
      const el = $("camZoom");
      z = Math.max(+el.min, Math.min(+el.max, z)); S.zoom = z; el.value = z;
      if (S.hwZoom && S.track) { try { await S.track.applyConstraints({ advanced: [{ zoom: z }] }); } catch (_) {} }
    }
    const digitalZoom = () => (S.hwZoom ? 1 : S.zoom);

    function setMode(m, quiet) {
      if (!MODES.includes(m)) return;
      S.mode = m; saved.mode = m; store.set(saved);
      S.bg = null; S.dets = []; S.faces = []; S.qr = null; S.hot = null; S.motion = null; S.announced = {};
      document.querySelectorAll("#camModes button").forEach((b) => b.classList.toggle("on", b.dataset.cm === m));
      const btn = document.querySelector(`#camModes button[data-cm="${m}"]`);
      if (btn && btn.scrollIntoView) btn.scrollIntoView({ inline: "center", block: "nearest", behavior: "smooth" });
      $("camQr").hidden = true;
      if (m === "hareket") S.armedAt = performance.now() + 1500;
      if (m === "tanima") ensureModel();
      if (m === "qr") ensureBarcode();
      if (!quiet) { info(MODE_NAME[m]); if (navigator.vibrate) navigator.vibrate(8); }
    }
    function info(text, ms) {
      const el = $("camInfo");
      el.textContent = text; el.classList.add("on");
      clearTimeout(info.t); info.t = setTimeout(() => el.classList.remove("on"), ms || 1800);
    }

    // ------------------------------------------------------------ tanıma / qr yükleyiciler
    async function ensureModel() {
      if ("FaceDetector" in window && !S.faceDet) { try { S.faceDet = new window.FaceDetector({ fastMode: true, maxDetectedFaces: 5 }); } catch (_) { S.faceDet = null; } }
      if (S.model || S.modelState === "loading") return;
      S.modelState = "loading"; info("Tanıma modeli yükleniyor…", 6000);
      try {
        if (!window.tf) await loadScript(CDN.tf);
        if (!window.cocoSsd) await loadScript(CDN.coco);
        S.model = await window.cocoSsd.load({ base: "lite_mobilenet_v2" });
        S.modelState = "ready"; info("Tanıma hazır", 1500);
      } catch (e) {
        S.modelState = "error";
        info("Tanıma modeli yüklenemedi (internet gerekli). ANALİZ düğmesi yine çalışır.", 5000);
      }
    }
    async function ensureBarcode() {
      if (S.barcode) return;
      if ("BarcodeDetector" in window) {
        try {
          const fm = window.BarcodeDetector.getSupportedFormats ? await window.BarcodeDetector.getSupportedFormats() : ["qr_code"];
          S.barcode = { kind: "native", det: new window.BarcodeDetector({ formats: fm.length ? fm : ["qr_code"] }) };
          return;
        } catch (_) {}
      }
      try { if (!window.jsQR) await loadScript(CDN.jsqr); S.barcode = { kind: "jsqr" }; }
      catch (_) { info("QR okuyucu yüklenemedi (internet gerekli).", 4000); }
    }

    // ------------------------------------------------------------ çizim
    function size() {
      const W = cv.clientWidth || innerWidth, H = cv.clientHeight || innerHeight, D = Math.min(1.5, devicePixelRatio || 1);
      if (W !== S.W || H !== S.H || D !== S.D) {
        S.W = W; S.H = H; S.D = D; cv.width = Math.round(W * D); cv.height = Math.round(H * D); S.bg = null;
      }
      ctx.setTransform(S.D, 0, 0, S.D, 0, 0);
    }
    function mirrorOn() { if (S.facing === "user") { ctx.translate(S.W, 0); ctx.scale(-1, 1); } }
    /** Video koordinatı → ekran koordinatı. */
    function toScreen(x, y, cr) {
      let sx = (x - cr.sx) * cr.scale, sy = (y - cr.sy) * cr.scale;
      if (S.facing === "user") sx = S.W - sx;
      return [sx, sy];
    }
    function frame(now) {
      if (!S.open) return;
      S.raf = requestAnimationFrame(frame);
      if (document.hidden) return;
      const heavy = S.mode !== "hud" && S.mode !== "tanima" && S.mode !== "qr";
      const fps = opts.lowPower && opts.lowPower() ? 20 : (heavy ? 30 : 45);
      if (S.last && now - S.last < 1000 / fps - 2) return;
      S.last = now; S.seed++;
      size();
      const vw = video.videoWidth, vh = video.videoHeight, W = S.W, H = S.H;
      ctx.fillStyle = "#05070A"; ctx.fillRect(0, 0, W, H);
      if (!vw || !vh) { drawHud(now, null); return; }
      const cr = coverRect(vw, vh, W, H, digitalZoom());
      if (heavy) {
        const ww = opts.lowPower && opts.lowPower() ? 200 : 300, wh = Math.max(2, Math.round(ww * H / W));
        if (work.width !== ww || work.height !== wh) { work.width = ww; work.height = wh; S.bg = null; }
        wctx.drawImage(video, cr.sx, cr.sy, cr.sw, cr.sh, 0, 0, ww, wh);
        const img = wctx.getImageData(0, 0, ww, wh), d = img.data;
        if (S.mode === "gece") S.gain = nightVision(d, ww, S.seed);
        else if (S.mode === "termal") { const h = thermal(d, lut); S.hot = { x: h.index % ww, y: (h.index / ww) | 0, v: h.value, ww, wh }; }
        else if (S.mode === "tarama") { S.lum = luminance(d, S.lum); sobel(d, S.lum, ww, wh); }
        else if (S.mode === "hareket") {
          S.lum = luminance(d, S.lum);
          if (!S.bg || S.bg.length !== S.lum.length) S.bg = new Float32Array(S.lum.length);
          const thr = [40, 28, 18][Math.max(0, Math.min(2, saved.motionSens - 1))];
          S.motion = Object.assign(motion(d, S.lum, S.bg, ww, wh, thr), { ww, wh });
          motionAlarm(now);
        }
        wctx.putImageData(img, 0, 0);
        ctx.save(); mirrorOn(); ctx.imageSmoothingEnabled = true; ctx.drawImage(work, 0, 0, W, H); ctx.restore();
      } else {
        ctx.save(); mirrorOn(); ctx.drawImage(video, cr.sx, cr.sy, cr.sw, cr.sh, 0, 0, W, H); ctx.restore();
        if (S.mode === "tanima") detect(now);
        if (S.mode === "qr") scanQr(now, cr);
      }
      drawHud(now, cr);
    }

    function detect(now) {
      if (S.detBusy || now - S.lastDet < 280) return;
      S.detBusy = true; S.lastDet = now;
      const jobs = [];
      if (S.model) jobs.push(S.model.detect(video, 12, 0.45).then((r) => { S.dets = r; }).catch(() => {}));
      if (S.faceDet) jobs.push(S.faceDet.detect(video).then((r) => { S.faces = r.map((f) => f.boundingBox); }).catch(() => { S.faceDet = null; }));
      Promise.all(jobs).finally(() => { S.detBusy = false; announce(); });
    }
    function announce() {
      if (!saved.announce || !S.dets.length) return;
      const counts = {};
      S.dets.forEach((d) => { counts[d.class] = (counts[d.class] || 0) + 1; });
      const now = Date.now(), fresh = [];
      for (const c in counts) {
        if (!S.announced[c] || now - S.announced[c] > 20000) fresh.push((counts[c] > 1 ? counts[c] + " " : "") + (COCO_TR[c] || c));
        S.announced[c] = now;
      }
      if (fresh.length && !(opts.isSpeaking && opts.isSpeaking())) say(fresh.slice(0, 3).join(", ") + " algılandı.");
    }
    function scanQr(now, cr) {
      if (S.qrBusy || now - S.lastQr < 250 || !S.barcode) return;
      S.qrBusy = true; S.lastQr = now;
      const done = (val, pts) => {
        S.qrBusy = false;
        if (!val) { if (S.qr && now - S.qr.t > 1500) S.qr = null; return; }
        const isNew = !S.qr || S.qr.val !== val;
        S.qr = { val, pts, t: now };
        if (isNew) showQr(val);
      };
      if (S.barcode.kind === "native") {
        S.barcode.det.detect(video).then((r) => {
          const b = r[0]; if (!b) return done(null);
          done(b.rawValue, (b.cornerPoints || []).map((p) => toScreen(p.x, p.y, cr)));
        }).catch(() => done(null));
      } else {
        const ww = 480, wh = Math.round(ww * S.H / S.W);
        if (work.width !== ww || work.height !== wh) { work.width = ww; work.height = wh; }
        wctx.drawImage(video, cr.sx, cr.sy, cr.sw, cr.sh, 0, 0, ww, wh);
        const img = wctx.getImageData(0, 0, ww, wh);
        const r = window.jsQR(img.data, ww, wh, { inversionAttempts: "dontInvert" });
        if (!r) return done(null);
        const L = r.location, k = S.W / ww;
        done(r.data, [L.topLeftCorner, L.topRightCorner, L.bottomRightCorner, L.bottomLeftCorner].map((p) => {
          const x = p.x * k; return [S.facing === "user" ? S.W - x : x, p.y * k];
        }));
      }
    }
    function showQr(val) {
      if (navigator.vibrate) navigator.vibrate([10, 40, 10]);
      const box = $("camQr"), url = /^https?:\/\//i.test(val);
      $("camQrText").textContent = val;
      $("camQrOpen").hidden = !url;
      $("camQrOpen").onclick = () => window.open(val, "_blank", "noopener");
      $("camQrCopy").onclick = () => { navigator.clipboard && navigator.clipboard.writeText(val).then(() => info("Kopyalandı")); };
      box.hidden = false;
      say(url ? "Bir bağlantı okundu efendim." : "Kod okundu: " + val.slice(0, 80));
      opts.log && opts.log("QR: " + val);
    }
    function motionAlarm(now) {
      const m = S.motion; if (!m || now < S.armedAt) return;
      if (m.ratio > 0.01 && now - S.alarmAt > 4000) {
        S.alarmAt = now;
        if (navigator.vibrate) navigator.vibrate([200, 80, 200]);
        beep();
        info("HAREKET ALGILANDI · %" + (m.ratio * 100).toFixed(1), 2500);
        opts.log && opts.log("Kamera: hareket algılandı (%" + (m.ratio * 100).toFixed(1) + ")");
        if (saved.motionPhoto) photo(true);
      }
    }
    let actx = null;
    function beep() {
      try {
        actx = actx || new (window.AudioContext || window.webkitAudioContext)();
        const o = actx.createOscillator(), g = actx.createGain();
        o.frequency.value = 880; o.type = "square"; g.gain.value = 0.06;
        o.connect(g); g.connect(actx.destination); o.start(); o.stop(actx.currentTime + 0.18);
      } catch (_) {}
    }

    // ------------------------------------------------------------ HUD katmanı
    function corners(x, y, w, h, l) {
      ctx.beginPath();
      ctx.moveTo(x, y + l); ctx.lineTo(x, y); ctx.lineTo(x + l, y);
      ctx.moveTo(x + w - l, y); ctx.lineTo(x + w, y); ctx.lineTo(x + w, y + l);
      ctx.moveTo(x + w, y + h - l); ctx.lineTo(x + w, y + h); ctx.lineTo(x + w - l, y + h);
      ctx.moveTo(x + l, y + h); ctx.lineTo(x, y + h); ctx.lineTo(x, y + h - l);
      ctx.stroke();
    }
    function text(t, x, y, a, sz, align, color) {
      ctx.font = `600 ${sz || 11}px Rajdhani, "Segoe UI", Roboto, sans-serif`;
      ctx.textAlign = align || "left"; ctx.textBaseline = "middle";
      ctx.fillStyle = color || tc(a == null ? .85 : a); ctx.fillText(t, x, y);
    }
    function drawHud(now, cr) {
      const W = S.W, H = S.H, t = now / 1000, top = (opts.safeTop ? opts.safeTop() : 0) + 112, bot = H - (opts.safeBottom ? opts.safeBottom() : 0) - 252;
      ctx.lineWidth = 1.5; ctx.strokeStyle = tc(.55);
      corners(14, top - 56, W - 28, bot - top + 76, 22);
      // vinyet
      const g = ctx.createRadialGradient(W / 2, H / 2, Math.min(W, H) * .35, W / 2, H / 2, Math.max(W, H) * .75);
      g.addColorStop(0, "rgba(0,0,0,0)"); g.addColorStop(1, S.mode === "gece" ? "rgba(0,0,0,.75)" : "rgba(0,0,0,.45)");
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      // pusula şeridi
      if (S.heading !== null) {
        const cx = W / 2, y = top - 14, span = Math.min(W * .6, 300), dirs = { 0: "K", 45: "KD", 90: "D", 135: "GD", 180: "G", 225: "GB", 270: "B", 315: "KB" };
        ctx.save(); ctx.beginPath(); ctx.rect(cx - span / 2, y - 14, span, 30); ctx.clip();
        for (let a = -90; a <= 90; a += 5) {
          const deg = Math.round((S.heading + a + 360) / 5) * 5 % 360, x = cx + (a - ((S.heading % 5) + 5) % 5) * span / 180;
          ctx.strokeStyle = tc(deg % 45 === 0 ? .9 : .35);
          ctx.beginPath(); ctx.moveTo(x, y + 8); ctx.lineTo(x, y + (deg % 45 === 0 ? -2 : 3)); ctx.stroke();
          if (deg % 45 === 0) text(dirs[deg], x, y - 8, .9, 11, "center");
        }
        ctx.restore();
        text(Math.round(S.heading) + "°", cx, y + 20, .95, 11, "center");
        ctx.fillStyle = tc(.95); ctx.beginPath(); ctx.moveTo(cx, y + 10); ctx.lineTo(cx - 4, y + 15); ctx.lineTo(cx + 4, y + 15); ctx.fill();
      }
      // üst bilgi
      const clock = new Date().toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      text("J.A.R.V.I.S · " + MODE_NAME[S.mode], 26, top - 42, .9, 12);
      text(clock, W - 26, top - 42, .8, 12, "right");
      const z = S.zoom.toFixed(1) + "x";
      text("ZOOM " + z + (S.torch ? " · FENER" : "") + (S.facing === "user" ? " · ÖN" : ""), 26, bot + 6, .7, 10);
      if (S.rec) {
        const s = Math.floor((now - S.recStart) / 1000);
        ctx.fillStyle = `rgba(255,70,80,${.6 + .4 * Math.sin(t * 6)})`; ctx.beginPath(); ctx.arc(W - 34, bot + 6, 5, 0, 6.283); ctx.fill();
        text("KAYIT " + String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0"), W - 44, bot + 6, 1, 11, "right", "rgba(255,120,130,.95)");
      }
      // nişangâh + ufuk
      const cx = W / 2, cy = (top + bot) / 2, r = Math.min(W, H) * .09;
      if (S.mode !== "qr") {
        ctx.save(); ctx.translate(cx, cy);
        ctx.strokeStyle = tc(.75); ctx.lineWidth = 1.5;
        const rot = t * .6;
        for (let i = 0; i < 4; i++) { ctx.beginPath(); ctx.arc(0, 0, r, rot + i * 1.5708 + .2, rot + i * 1.5708 + 1.2); ctx.stroke(); }
        ctx.strokeStyle = tc(.4); ctx.lineWidth = 1;
        ctx.beginPath(); ctx.arc(0, 0, r * 1.35, 0, 6.283); ctx.stroke();
        for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { ctx.beginPath(); ctx.moveTo(dx * r * .35, dy * r * .35); ctx.lineTo(dx * r * .7, dy * r * .7); ctx.stroke(); }
        ctx.fillStyle = tc(.95); ctx.beginPath(); ctx.arc(0, 0, 2, 0, 6.283); ctx.fill();
        // ufuk (telefon eğimi)
        ctx.rotate(-S.tiltX * Math.PI / 180);
        ctx.strokeStyle = Math.abs(S.tiltX) < 1.5 ? "rgba(120,255,170,.9)" : tc(.55);
        ctx.beginPath(); ctx.moveTo(-r * 2.6, 0); ctx.lineTo(-r * 1.6, 0); ctx.moveTo(r * 1.6, 0); ctx.lineTo(r * 2.6, 0); ctx.stroke();
        ctx.restore();
        text((S.tiltX >= 0 ? "+" : "") + S.tiltX.toFixed(0) + "°", cx + r * 2.7, cy, .6, 10);
      }
      if (!cr) { text("KAMERA BAŞLATILIYOR…", cx, cy + r * 2, .8, 13, "center"); return; }
      // moda özgü
      if (S.mode === "gece") text("KAZANÇ x" + S.gain.toFixed(1), W - 26, bot + 6, .8, 10, "right");
      if (S.mode === "termal") {
        const bw = Math.min(160, W * .4), bx = W - 26 - bw, by = bot - 14;
        const grd = ctx.createLinearGradient(bx, 0, bx + bw, 0);
        for (let i = 0; i <= 10; i++) { const k = Math.round(i * 25.5); grd.addColorStop(i / 10, `rgb(${lut[k * 3]},${lut[k * 3 + 1]},${lut[k * 3 + 2]})`); }
        ctx.fillStyle = grd; ctx.fillRect(bx, by, bw, 6);
        text("SOĞUK", bx, by + 16, .7, 9); text("SICAK", bx + bw, by + 16, .7, 9, "right");
        if (S.hot) {
          let x = S.hot.x * W / S.hot.ww, y = S.hot.y * H / S.hot.wh; if (S.facing === "user") x = W - x;
          ctx.strokeStyle = "rgba(255,255,255,.9)"; ctx.lineWidth = 1.5;
          ctx.beginPath(); ctx.arc(x, y, 12, 0, 6.283); ctx.moveTo(x - 18, y); ctx.lineTo(x - 6, y); ctx.moveTo(x + 6, y); ctx.lineTo(x + 18, y); ctx.stroke();
          text("EN SICAK BÖLGE", x + 16, y - 14, 1, 10, "left", "rgba(255,255,255,.9)");
        }
        text("parlaklığa dayalı görsel efekt · gerçek ısı ölçmez", 26, bot + 22, .5, 9);
      }
      if (S.mode === "tarama") {
        const y = top + ((t * 0.35) % 1) * (bot - top);
        const sg = ctx.createLinearGradient(0, y - 30, 0, y);
        sg.addColorStop(0, tc(0)); sg.addColorStop(1, tc(.35));
        ctx.fillStyle = sg; ctx.fillRect(14, y - 30, W - 28, 30);
        ctx.strokeStyle = tc(.9); ctx.beginPath(); ctx.moveTo(14, y); ctx.lineTo(W - 14, y); ctx.stroke();
      }
      if (S.mode === "hareket" && S.motion) {
        const m = S.motion, armed = performance.now() >= S.armedAt;
        text((armed ? "NÖBETTE" : "KURULUYOR…") + " · HAREKET %" + (m.ratio * 100).toFixed(1), W - 26, bot + 6, .9, 10, "right", m.ratio > .01 ? "rgba(255,110,120,.95)" : undefined);
        if (m.box) {
          let x0 = m.box[0] * W / m.ww, x1 = (m.box[2] + 1) * W / m.ww; const y0 = m.box[1] * H / m.wh, y1 = (m.box[3] + 1) * H / m.wh;
          if (S.facing === "user") { const a = W - x1; x1 = W - x0; x0 = a; }
          ctx.strokeStyle = "rgba(255,90,100,.9)"; ctx.lineWidth = 2; corners(x0, y0, x1 - x0, y1 - y0, 14);
        }
      }
      if (S.mode === "tanima") {
        if (S.modelState === "loading") text("MODEL YÜKLENİYOR…", cx, cy + r * 2, .85, 12, "center");
        ctx.lineWidth = 2;
        for (const d of S.dets) {
          const [x, y, w, h] = d.bbox; let [ax, ay] = toScreen(x, y, cr); let [bx, by] = toScreen(x + w, y + h, cr);
          if (ax > bx) { const k = ax; ax = bx; bx = k; }
          ctx.strokeStyle = d.class === "person" ? "rgba(255,200,80,.95)" : tc(.95);
          corners(ax, ay, bx - ax, by - ay, Math.min(18, (bx - ax) / 3));
          const lbl = (COCO_TR[d.class] || d.class).toLocaleUpperCase("tr-TR") + " " + Math.round(d.score * 100) + "%";
          ctx.font = '600 11px Rajdhani, "Segoe UI", sans-serif';
          const tw = ctx.measureText(lbl).width + 10;
          ctx.fillStyle = "rgba(5,7,10,.7)"; ctx.fillRect(ax, ay - 18, tw, 16);
          text(lbl, ax + 5, ay - 10, 1, 11, "left", d.class === "person" ? "rgba(255,210,110,1)" : undefined);
        }
        for (const f of S.faces) {
          let [ax, ay] = toScreen(f.x, f.y, cr); let [bx, by] = toScreen(f.x + f.width, f.y + f.height, cr);
          if (ax > bx) { const k = ax; ax = bx; bx = k; }
          ctx.strokeStyle = "rgba(255,255,255,.9)"; ctx.beginPath(); ctx.ellipse((ax + bx) / 2, (ay + by) / 2, (bx - ax) / 2, (by - ay) / 1.7, 0, 0, 6.283); ctx.stroke();
          text("YÜZ", ax, ay - 8, 1, 10, "left", "rgba(255,255,255,.9)");
        }
        const people = S.dets.filter((d) => d.class === "person").length;
        text("NESNE " + S.dets.length + " · İNSAN " + people + (S.faces.length ? " · YÜZ " + S.faces.length : ""), W - 26, bot + 6, .9, 10, "right");
      }
      if (S.mode === "qr") {
        const s = Math.min(W, H) * .62, x = cx - s / 2, y = cy - s / 2;
        ctx.strokeStyle = tc(.9); ctx.lineWidth = 2.5; corners(x, y, s, s, 26);
        const ly = y + ((t * .6) % 1) * s; ctx.strokeStyle = "rgba(255,80,90,.7)"; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.moveTo(x + 8, ly); ctx.lineTo(x + s - 8, ly); ctx.stroke();
        if (S.qr && S.qr.pts && S.qr.pts.length >= 4) {
          ctx.strokeStyle = "rgba(120,255,170,.95)"; ctx.lineWidth = 3; ctx.beginPath();
          S.qr.pts.forEach((p, i) => (i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]))); ctx.closePath(); ctx.stroke();
        }
        text(S.barcode ? "KODU ÇERÇEVEYE GETİRİN" : "OKUYUCU YÜKLENİYOR…", cx, y + s + 18, .85, 12, "center");
      }
    }

    // ------------------------------------------------------------ yön sensörü
    function onOrient(e) {
      let h = null;
      if (typeof e.webkitCompassHeading === "number") h = e.webkitCompassHeading;
      else if (e.absolute && typeof e.alpha === "number") h = (360 - e.alpha) % 360;
      if (h !== null) S.heading = S.heading === null ? h : S.heading + ((((h - S.heading) % 360) + 540) % 360 - 180) * 0.2;
      if (typeof e.gamma === "number") {
        const ang = (screen.orientation && screen.orientation.angle) || 0;
        S.tiltX = ang ? (e.beta || 0) * (ang === 90 ? -1 : 1) : (e.gamma || 0);
      }
    }
    function orientationOn() {
      const D = window.DeviceOrientationEvent;
      if (D && typeof D.requestPermission === "function") D.requestPermission().catch(() => {});
      window.addEventListener("deviceorientationabsolute", onOrient);
      window.addEventListener("deviceorientation", onOrient);
    }
    function orientationOff() {
      window.removeEventListener("deviceorientationabsolute", onOrient);
      window.removeEventListener("deviceorientation", onOrient);
    }

    // ------------------------------------------------------------ fotoğraf / video
    function stamp() { const d = new Date(), p = (n) => String(n).padStart(2, "0"); return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`; }
    function saveBlob(blob, name) {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a"); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
      if (S.lastShot) URL.revokeObjectURL(S.lastShot.url);
      S.lastShot = { url, blob, name };
      const th = $("camThumb");
      if (blob.type.startsWith("image/")) th.style.backgroundImage = `url("${url}")`; else th.style.backgroundImage = "";
      th.classList.toggle("vid", !blob.type.startsWith("image/"));
      th.hidden = false;
    }
    function photo(silent) {
      if (!S.open) return;
      cv.toBlob((b) => {
        if (!b) return;
        saveBlob(b, "jarvis-" + stamp() + ".jpg");
        if (!silent) { flash(); info("Fotoğraf kaydedildi"); }
      }, "image/jpeg", 0.92);
    }
    function flash() { const f = $("camFlash"); f.classList.remove("go"); void f.offsetWidth; f.classList.add("go"); if (navigator.vibrate) navigator.vibrate(15); }
    async function startRec() {
      if (S.rec || !S.open) return;
      if (!window.MediaRecorder || !cv.captureStream) { note("Bu tarayıcı video kaydını desteklemiyor."); return; }
      const st = cv.captureStream(30);
      try { const mic = await navigator.mediaDevices.getUserMedia({ audio: true }); mic.getAudioTracks().forEach((t) => st.addTrack(t)); } catch (_) {}
      const types = ["video/mp4;codecs=avc1", "video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"];
      const mime = types.find((t) => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t)) || "";
      const rec = new MediaRecorder(st, mime ? { mimeType: mime, videoBitsPerSecond: 5e6 } : undefined);
      S.recChunks = [];
      rec.ondataavailable = (e) => { if (e.data && e.data.size) S.recChunks.push(e.data); };
      rec.onstop = () => {
        st.getAudioTracks().forEach((t) => t.stop());
        const type = rec.mimeType || "video/webm";
        saveBlob(new Blob(S.recChunks, { type }), "jarvis-" + stamp() + (type.includes("mp4") ? ".mp4" : ".webm"));
        info("Video kaydedildi");
      };
      rec.start(1000); S.rec = rec; S.recStart = performance.now();
      $("camRec").classList.add("on"); info("Kayıt başladı");
    }
    function stopRec() {
      if (!S.rec) return;
      try { S.rec.stop(); } catch (_) {}
      S.rec = null; $("camRec").classList.remove("on");
    }

    // ------------------------------------------------------------ yapay zekâ analizi
    function grabJpeg(maxSide) {
      const vw = video.videoWidth, vh = video.videoHeight;
      if (!vw) return null;
      const cr = coverRect(vw, vh, S.W, S.H, digitalZoom());
      const k = Math.min(1, (maxSide || 1024) / Math.max(cr.sw, cr.sh));
      const c = document.createElement("canvas"); c.width = Math.round(cr.sw * k); c.height = Math.round(cr.sh * k);
      const g = c.getContext("2d");
      if (S.facing === "user") { g.translate(c.width, 0); g.scale(-1, 1); }
      g.drawImage(video, cr.sx, cr.sy, cr.sw, cr.sh, 0, 0, c.width, c.height);
      return c.toDataURL("image/jpeg", 0.85).split(",")[1];
    }
    async function analyze(question, kind) {
      if (!S.open) { if (!(await open())) return; }
      for (let i = 0; i < 30 && !video.videoWidth; i++) await new Promise((r) => setTimeout(r, 100));
      if (S.busyAsk) return;
      const b64 = grabJpeg(1024);
      if (!b64) { note("Görüntü henüz hazır değil."); return; }
      flash();
      let q = (question || "").trim();
      if (kind === "read") q = q || "Görüntüdeki tüm yazıları aynen oku. Yabancı dildeyse Türkçe anlamını da kısaca söyle.";
      if (!q) q = "Bu görüntüde ne görüyorsun? Önemli ayrıntılarla kısaca anlat.";
      const extra = S.mode === "tanima" && S.dets.length ? "\n(Yerel tanıma: " + S.dets.map((d) => COCO_TR[d.class] || d.class).join(", ") + ")" : "";
      S.busyAsk = true; $("camAsk").classList.add("busy"); info("Analiz ediliyor… (ilk soruda model yüklenirken bir dakika sürebilir)", 300000);
      try {
        const answer = await opts.ask(q + extra, b64);
        info(answer, Math.max(5000, answer.length * 70));
      } catch (e) {
        info("Analiz yapılamadı: " + (e.message || e), 6000);
      } finally { S.busyAsk = false; $("camAsk").classList.remove("busy"); }
    }

    /** Sesli / yazılı komut. Kamera komutu değilse false döner. */
    function handle(cmd) {
      if (!cmd) return false;
      switch (cmd.action) {
        case "open": open(cmd.mode || undefined); return true;
        case "close": close(); return true;
        case "mode": setMode(cmd.mode); return true;
        case "photo": if (!S.open) open().then(() => setTimeout(() => photo(), 900)); else photo(); return true;
        case "rec": if (!S.open) open().then(() => setTimeout(startRec, 900)); else startRec(); return true;
        case "stoprec": stopRec(); return true;
        case "torch": if (!S.open) open().then(() => torch(cmd.on)); else torch(cmd.on); return true;
        case "flip": flip(cmd.to); return true;
        case "read": analyze(cmd.question, "read"); return true;
        case "analyze": analyze(cmd.question); return true;
      }
      return false;
    }

    // ------------------------------------------------------------ düğmeler / hareketler
    function bind() {
      const bar = $("camModes");
      bar.innerHTML = MODES.map((m) => `<button type="button" data-cm="${m}">${MODE_SHORT[m]}</button>`).join("");
      bar.querySelectorAll("button").forEach((b) => (b.onclick = () => setMode(b.dataset.cm)));
      $("camClose").onclick = close;
      $("camFlip").onclick = () => flip();
      $("camTorch").onclick = () => torch();
      $("camShot").onclick = () => photo();
      $("camRec").onclick = () => (S.rec ? stopRec() : startRec());
      $("camAsk").onclick = () => analyze();
      $("camRead").onclick = () => analyze("", "read");
      $("camTalk").onclick = () => opts.listen && opts.listen();
      $("camZoom").oninput = (e) => setZoom(+e.target.value);
      $("camQrClose").onclick = () => { $("camQr").hidden = true; S.qr = null; };
      $("camThumb").onclick = async () => {
        const s = S.lastShot; if (!s) return;
        try {
          const f = new File([s.blob], s.name, { type: s.blob.type });
          if (navigator.canShare && navigator.canShare({ files: [f] })) { await navigator.share({ files: [f], title: "JARVIS" }); return; }
        } catch (_) {}
        window.open(s.url, "_blank");
      };
      $("camAnnounce").checked = !!saved.announce;
      $("camAnnounce").onchange = (e) => { saved.announce = e.target.checked; store.set(saved); };
      $("camSens").value = saved.motionSens;
      $("camSens").oninput = (e) => { saved.motionSens = +e.target.value; store.set(saved); S.bg = null; };
      $("camMotionPhoto").checked = !!saved.motionPhoto;
      $("camMotionPhoto").onchange = (e) => { saved.motionPhoto = e.target.checked; store.set(saved); };
      // iki parmakla yakınlaştırma, yatay kaydırma ile mod değiştirme, çift dokunma ile fotoğraf
      const pts = new Map(); let pinch0 = 0, zoom0 = 1, sw = null, lastTap = 0;
      cv.addEventListener("pointerdown", (e) => {
        pts.set(e.pointerId, [e.clientX, e.clientY]);
        if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch0 = Math.hypot(a[0] - b[0], a[1] - b[1]); zoom0 = S.zoom; sw = null; }
        else sw = { x: e.clientX, y: e.clientY, t: performance.now() };
      });
      cv.addEventListener("pointermove", (e) => {
        if (!pts.has(e.pointerId)) return;
        pts.set(e.pointerId, [e.clientX, e.clientY]);
        if (pts.size === 2 && pinch0) { const [a, b] = [...pts.values()]; setZoom(zoom0 * Math.hypot(a[0] - b[0], a[1] - b[1]) / pinch0); }
      });
      const up = (e) => {
        pts.delete(e.pointerId);
        if (pts.size < 2) pinch0 = 0;
        if (!sw || e.type === "pointercancel") { sw = null; return; }
        const dx = e.clientX - sw.x, dy = e.clientY - sw.y, quick = performance.now() - sw.t < 600;
        if (quick && Math.abs(dx) > 70 && Math.abs(dx) > Math.abs(dy) * 1.5) {
          const i = MODES.indexOf(S.mode); setMode(MODES[(i + (dx < 0 ? 1 : MODES.length - 1)) % MODES.length]);
        } else if (quick && dy > 110 && Math.abs(dy) > Math.abs(dx) * 1.5) close();
        else if (Math.hypot(dx, dy) < 12) {
          const now = performance.now();
          if (now - lastTap < 300) { lastTap = 0; photo(); } else lastTap = now;
        }
        sw = null;
      };
      cv.addEventListener("pointerup", up); cv.addEventListener("pointercancel", up);
      document.addEventListener("keydown", (e) => {
        if (!S.open || /^(INPUT|TEXTAREA)$/.test((e.target && e.target.tagName) || "")) return;
        if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
        else if (e.key === "ArrowRight") setMode(MODES[(MODES.indexOf(S.mode) + 1) % MODES.length]);
        else if (e.key === "ArrowLeft") setMode(MODES[(MODES.indexOf(S.mode) + MODES.length - 1) % MODES.length]);
        else if (e.key === "Enter" || e.key === "p" || e.key === "P") photo();
      }, true);
    }
    bind();

    return {
      open, close, setMode, handle, analyze, photo, flip, torch,
      isOpen: () => S.open, mode: () => S.mode, MODES,
    };
  }

  return { create, MODES, MODE_NAME, COCO_TR, coverRect, thermalLut, thermal, nightVision, sobel, motion, luminance, parseCameraCommand };
});
