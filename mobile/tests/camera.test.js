// JARVIS mobil v3.2 — www/camera.js saf yardımcıların testleri.
// Çalıştır: cd mobile && node --test tests/*.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const C = require("../www/camera.js");

test("coverRect: ekranı dolduran kırpma, yakınlaştırma alanı daraltır", () => {
  const r = C.coverRect(1920, 1080, 400, 800, 1);       // yatay video, dikey ekran
  assert.equal(Math.round(r.sh), 1080);
  assert.equal(Math.round(r.sw), 540);
  assert.equal(Math.round(r.sx), 690);
  const z = C.coverRect(1920, 1080, 400, 800, 2);
  assert.equal(Math.round(z.sw), 270);
  assert.equal(Math.round(z.sx + z.sw / 2), 960);       // merkez korunur
});

test("thermalLut: siyahtan beyaza, 256 renk", () => {
  const lut = C.thermalLut();
  assert.equal(lut.length, 768);
  assert.deepEqual([...lut.slice(0, 3)], [0, 0, 0]);
  assert.deepEqual([...lut.slice(765)], [255, 255, 255]);
});

test("thermal: en parlak pikseli bulur", () => {
  const d = new Uint8ClampedArray([10, 10, 10, 255, 250, 250, 250, 255, 40, 40, 40, 255]);
  const h = C.thermal(d, C.thermalLut());
  assert.equal(h.index, 1);
  assert.ok(h.value > 240);
});

test("nightVision: karanlık görüntüde kazanç artar, yeşil baskın", () => {
  const d = new Uint8ClampedArray(4 * 64).fill(20);
  const gain = C.nightVision(d, 8, 7);
  assert.ok(gain > 3);
  assert.ok(d[1] > d[0] && d[1] > d[2]);
});

test("sobel: düz alanda kenar yok, keskin geçişte var", () => {
  const w = 6, h = 3, d = new Uint8ClampedArray(w * h * 4);
  const lum = new Uint8Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) lum[y * w + x] = x < 3 ? 0 : 255;
  C.sobel(d, lum, w, h);
  const g = (x, y) => d[(y * w + x) * 4 + 1];
  assert.ok(g(2, 1) > 150);
  assert.ok(g(3, 1) > 150);
  assert.ok(g(4, 1) < 60);
  assert.equal(g(0, 0), 0);
});

test("motion: ilk kare arka planı kurar, değişen bölge kutulanır", () => {
  const w = 10, h = 10, bg = new Float32Array(w * h);
  const lum = new Uint8Array(w * h).fill(50);
  let r = C.motion(new Uint8ClampedArray(w * h * 4), lum, bg, w, h);
  assert.equal(r.ratio, 0);
  for (let y = 2; y < 5; y++) for (let x = 6; x < 9; x++) lum[y * w + x] = 200;
  r = C.motion(new Uint8ClampedArray(w * h * 4), lum, bg, w, h);
  assert.equal(r.ratio, 9 / 100);
  assert.deepEqual(r.box, [6, 2, 8, 4]);
});

test("parseCameraCommand: açma, modlar, eylemler", () => {
  const p = C.parseCameraCommand;
  assert.deepEqual(p("Kamerayı aç"), { action: "open", mode: null });
  assert.deepEqual(p("gece görüşünü aç"), { action: "open", mode: "gece" });
  assert.deepEqual(p("termal moda geç", true), { action: "mode", mode: "termal" });
  assert.deepEqual(p("QR kod oku"), { action: "open", mode: "qr" });
  assert.deepEqual(p("nöbet modunu başlat"), { action: "open", mode: "hareket" });
  assert.equal(p("bir fotoğraf çek", true).action, "photo");
  assert.equal(p("video çek", true).action, "rec");
  assert.equal(p("kaydı durdur", true).action, "stoprec");
  assert.deepEqual(p("feneri aç", true), { action: "torch", on: true });
  assert.deepEqual(p("ışığı kapat", true), { action: "torch", on: false });
  assert.equal(p("ön kameraya geç", true).to, "user");
  assert.equal(p("kamerayı kapat", true).action, "close");
  assert.equal(p("kapat", true).action, "close");
});

test("parseCameraCommand: kamera kapalıyken sıradan sorular sohbete gider", () => {
  const p = C.parseCameraCommand;
  assert.equal(p("bu ne demek"), null);
  assert.equal(p("kapat"), null);
  assert.equal(p("merhaba jarvis"), null);
  assert.equal(p("yazıyı oku"), null);
  assert.equal(p("ne görüyorsun?").action, "analyze");
});

test("parseCameraCommand: kamera açıkken her soru görüntü hakkında", () => {
  const r = C.parseCameraCommand("bu bitkinin adı ne", true);
  assert.equal(r.action, "analyze");
  assert.equal(r.question, "bu bitkinin adı ne");
  assert.equal(C.parseCameraCommand("yazıyı oku", true).action, "read");
});
