/* J.A.R.V.I.S. mobil — v3.2 "KÜRE" ekranı (Claude Duet tasarımı)
 * Siyah zeminde parlayan tel kafes enerji küresi. Uyanınca etrafında turkuaz HUD belirir:
 * bölmeli enerji çubuğu, radar, dalga grafiği, yüzde kadranları (SES · İŞLEM · BEYİN),
 * dönen halkalar, ölçek yayı, sesle oynayan çubuklar, nokta ekolayzer ve tel kafes arazi.
 * hud.js ile aynı arayüz: setState / setLowPower / setLevelSource (+ setBrain, setPaused).
 * Kullanım: const orb = JarvisOrb.create(canvas); orb.setState("listening");
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.JarvisOrb = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  const TEAL = [44, 229, 213], WHITE = [214, 255, 250], DEEP = [8, 70, 72];
  const STATE_TXT = { listening: "DİNLİYOR", thinking: "DÜŞÜNÜYOR", speaking: "KONUŞUYOR", none: "HAZIR" };
  const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${Math.max(0, Math.min(1, a))})`;
  const noise = (a, t) => Math.sin(a * 3 + t * 1.7) * .5 + Math.sin(a * 5 - t * 2.3) * .3 + Math.sin(a * 9 + t * 3.1) * .2;

  function create(canvas, opts) {
    opts = opts || {};
    const ctx = canvas.getContext("2d");
    const reduce = !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
    const idleAfterMs = opts.idleAfterMs || 8000;
    const S = { state: "idle", sub: "none", level: 0, target: 0, wake: 0, t0: performance.now(), lastAct: 0, brain: false, link: "" };
    const P = Array.from({ length: 60 }, () => ({ a: Math.random() * 6.283, r: .9 + Math.random() * .9, s: (.08 + Math.random() * .25) * (Math.random() < .5 ? -1 : 1), z: Math.random() }));
    const BARS = 64, bars = new Float32Array(BARS), EQC = 15, eq = new Float32Array(EQC), WAVE = 48;
    const blips = [[-.55, .55], [.35, .75], [.7, .3]];
    let W = 0, H = 0, TOP = 0, BOT = 0, proc = 0, last = 0, raf = 0;

    const orb = {
      renderer: "canvas", lowPower: false, levelSource: null, paused: false,
      setState(s) {
        S.state = s; S.sub = s === "idle" ? "none" : s;
        S.lastAct = performance.now();
      },
      wake() { S.lastAct = performance.now(); if (S.wake < .05) S.wake = .05; },
      setLowPower(on) { orb.lowPower = !!on; },
      setLevelSource(fn) { orb.levelSource = fn; },
      setBrain(on, text) { S.brain = !!on; S.link = text || ""; },
      setPaused(p) {
        orb.paused = !!p;
        if (!orb.paused && !raf) { last = 0; raf = requestAnimationFrame(frame); }
      },
    };

    function size() {
      const D = Math.min(orb.lowPower ? 1.5 : 2, window.devicePixelRatio || 1);
      W = canvas.clientWidth || innerWidth; H = canvas.clientHeight || innerHeight;
      if (canvas.width !== Math.round(W * D) || canvas.height !== Math.round(H * D)) {
        canvas.width = Math.round(W * D); canvas.height = Math.round(H * D);
      }
      ctx.setTransform(D, 0, 0, D, 0, 0);
      const probe = document.getElementById("safeProbe");
      if (probe) { const sa = getComputedStyle(probe); TOP = parseFloat(sa.paddingTop) || 0; BOT = parseFloat(sa.paddingBottom) || 0; }
    }

    function seg(x1, y1, x2, y2) { ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke(); }
    function corners(x, y, w, h, l) {
      ctx.beginPath();
      ctx.moveTo(x, y + l); ctx.lineTo(x, y); ctx.lineTo(x + l, y);
      ctx.moveTo(x + w - l, y); ctx.lineTo(x + w, y); ctx.lineTo(x + w, y + l);
      ctx.moveTo(x + w, y + h - l); ctx.lineTo(x + w, y + h); ctx.lineTo(x + w - l, y + h);
      ctx.moveTo(x + l, y + h); ctx.lineTo(x, y + h); ctx.lineTo(x, y + h - l);
      ctx.stroke();
    }
    function label(txt, x, y, a, sz, align) {
      ctx.font = `600 ${sz || 10}px Rajdhani, "Segoe UI", Roboto, sans-serif`;
      ctx.textAlign = align || "center"; ctx.textBaseline = "middle";
      ctx.fillStyle = rgba(TEAL, a); ctx.fillText(txt, x, y);
    }
    function drawGrid(a) {
      ctx.lineWidth = 1; ctx.strokeStyle = rgba(TEAL, .045 * a);
      const s = 32; ctx.beginPath();
      for (let x = (W % s) / 2; x < W; x += s) { ctx.moveTo(x, 0); ctx.lineTo(x, H); }
      for (let y = (H % s) / 2; y < H; y += s) { ctx.moveTo(0, y); ctx.lineTo(W, y); }
      ctx.stroke();
      ctx.strokeStyle = rgba(TEAL, .45 * a); ctx.lineWidth = 1.5;
      corners(10, 10 + TOP, W - 20, H - 20 - TOP - BOT, 18);
    }
    function drawTopBar(x, y, w, a, t) {
      const h = 10, n = Math.floor((w - 14) / 7);
      ctx.strokeStyle = rgba(TEAL, .55 * a); ctx.lineWidth = 1;
      ctx.strokeRect(x + .5, y + .5, w - 8, h);
      ctx.fillStyle = rgba(TEAL, .55 * a); ctx.fillRect(x + w - 6, y + 3, 4, h - 5);
      if (S.sub === "thinking") {
        ctx.save(); ctx.beginPath(); ctx.rect(x + 2, y + 2, w - 11, h - 3); ctx.clip();
        ctx.strokeStyle = rgba(TEAL, .7 * a); ctx.lineWidth = 3;
        const off = (t * 40) % 12;
        for (let i = -2; i < w / 12 + 2; i++) seg(x + i * 12 + off, y + h + 2, x + i * 12 + off + 10, y - 2);
        ctx.restore(); return;
      }
      const fill = S.sub === "none" ? 1 : Math.min(1, .15 + S.level * 1.1), on = Math.round(n * fill);
      for (let i = 0; i < n; i++) { ctx.fillStyle = rgba(TEAL, (i < on ? .85 : .12) * a); ctx.fillRect(x + 3 + i * 7, y + 3, 4, h - 5); }
    }
    function drawRadar(x, y, r, a, t) {
      ctx.lineWidth = 1; ctx.strokeStyle = rgba(TEAL, .4 * a);
      for (const k of [1, .66, .33]) { ctx.beginPath(); ctx.arc(x, y, r * k, Math.PI, 0); ctx.stroke(); }
      seg(x - r - 4, y, x + r + 4, y);
      ctx.strokeStyle = rgba(TEAL, .18 * a);
      for (let i = 1; i < 6; i++) { const g = Math.PI + i * Math.PI / 6; seg(x, y, x + Math.cos(g) * r, y + Math.sin(g) * r); }
      const sw = Math.PI + (reduce ? .5 : (Math.sin(t * (S.sub === "thinking" ? 2.4 : .9)) * .5 + .5)) * Math.PI;
      const grd = ctx.createRadialGradient(x, y, 0, x, y, r);
      grd.addColorStop(0, rgba(TEAL, 0)); grd.addColorStop(1, rgba(TEAL, .28 * a));
      ctx.fillStyle = grd; ctx.beginPath(); ctx.moveTo(x, y); ctx.arc(x, y, r, sw - .35, sw); ctx.closePath(); ctx.fill();
      ctx.strokeStyle = rgba(WHITE, .7 * a); ctx.lineWidth = 1.5; seg(x, y, x + Math.cos(sw) * r, y + Math.sin(sw) * r);
      for (const [bx, by] of blips) {
        const g = Math.atan2(-by, bx) + 2 * Math.PI;
        const d = Math.abs(((sw - g) + 9.42) % 6.283 - 3.14);
        ctx.fillStyle = rgba(TEAL, Math.max(.25, 1 - d * 2.2) * a);
        ctx.beginPath(); ctx.arc(x + bx * r, y - by * r, 2.6, 0, 6.283); ctx.fill();
      }
      ctx.fillStyle = rgba(TEAL, .9 * a); ctx.beginPath(); ctx.arc(x, y, 3, 0, 6.283); ctx.fill();
    }
    function drawWave(x, y, w, h, a, t) {
      ctx.strokeStyle = rgba(TEAL, .12 * a); ctx.lineWidth = 1; ctx.beginPath();
      for (let i = 0; i <= 6; i++) { ctx.moveTo(x + i * w / 6, y); ctx.lineTo(x + i * w / 6, y + h); }
      for (let j = 0; j <= 3; j++) { ctx.moveTo(x, y + j * h / 3); ctx.lineTo(x + w, y + j * h / 3); }
      ctx.stroke();
      const amp = h * (.12 + .38 * S.level), sp = S.sub === "thinking" ? 4 : 1.6;
      const fy = (i) => y + h / 2 + Math.sin(i * .32 - t * sp) * amp * (.6 + .4 * Math.sin(i * .11 + t));
      ctx.strokeStyle = rgba(WHITE, .65 * a); ctx.lineWidth = 1.3; ctx.beginPath();
      for (let i = 0; i <= WAVE; i++) { const px = x + i / WAVE * w; i ? ctx.lineTo(px, fy(i)) : ctx.moveTo(px, fy(i)); }
      ctx.stroke();
      ctx.fillStyle = rgba(TEAL, a);
      for (const i of [6, 19, 31, 42]) { ctx.beginPath(); ctx.arc(x + i / WAVE * w, fy(i), 2.8, 0, 6.283); ctx.fill(); }
    }
    function drawDial(x, y, r, v, name, a) {
      ctx.lineWidth = 3; ctx.strokeStyle = rgba(TEAL, .15 * a);
      ctx.beginPath(); ctx.arc(x, y, r, 0, 6.283); ctx.stroke();
      ctx.strokeStyle = rgba(TEAL, .9 * a);
      ctx.beginPath(); ctx.arc(x, y, r, -1.5708, -1.5708 + 6.283 * v); ctx.stroke();
      ctx.lineWidth = 1; ctx.strokeStyle = rgba(TEAL, .35 * a);
      ctx.beginPath(); ctx.arc(x, y, r + 5, 0, 6.283); ctx.stroke();
      label(Math.round(v * 100) + "%", x, y + 1, .95 * a, 10);
      label(name, x, y + r + 13, .6 * a, 9);
    }
    function drawGlobe(R, t, a) {
      const rot = reduce ? .6 : t * (S.sub === "thinking" ? 1.6 : .35), tilt = .38;
      const ct = Math.cos(tilt), st = Math.sin(tilt);
      const proj = (u, f) => {
        const x = R * Math.cos(u) * Math.sin(f + rot), y0 = R * Math.sin(u), z0 = R * Math.cos(u) * Math.cos(f + rot);
        return [x, y0 * ct - z0 * st, y0 * st + z0 * ct];
      };
      ctx.lineWidth = 1;
      const F = new Path2D(), B = new Path2D();
      const strokePath = (pts) => {
        for (let i = 1; i < pts.length; i++) {
          const p = pts[i - 1], q = pts[i], pa = (p[2] + q[2]) > 0 ? F : B;
          pa.moveTo(p[0], p[1]); pa.lineTo(q[0], q[1]);
        }
      };
      for (let k = 0; k < 10; k++) {
        const f = k / 10 * Math.PI, pts = [];
        for (let i = 0; i <= 20; i++) pts.push(proj(-1.5708 + i / 20 * 3.1416, f));
        for (let i = 19; i >= 0; i--) pts.push(proj(-1.5708 + i / 20 * 3.1416, f + Math.PI));
        strokePath(pts);
      }
      for (let j = 1; j < 7; j++) {
        const u = -1.5708 + j / 7 * 3.1416, pts = [];
        for (let i = 0; i <= 28; i++) pts.push(proj(u, i / 28 * 6.283));
        strokePath(pts);
      }
      ctx.strokeStyle = rgba(TEAL, .12 * a); ctx.stroke(B);
      ctx.strokeStyle = rgba(WHITE, .5 * a); ctx.stroke(F);
    }
    function drawDotEq(x, y, w, a, t) {
      const rows = 5, gap = w / (EQC - 1), dr = Math.min(3, gap * .28);
      for (let c = 0; c < EQC; c++) {
        const n = (noise(c * .55, t * 3) + 1) / 2;
        const tgt = S.sub === "none" ? .2 : (S.sub === "thinking" ? (Math.sin(c * .6 - t * 5) * .5 + .5) * .6 : S.level * (.4 + .9 * n));
        eq[c] += (tgt - eq[c]) * .3;
        const lit = Math.round(Math.min(1, eq[c]) * rows);
        for (let r = 0; r < rows; r++) {
          ctx.fillStyle = rgba(TEAL, (r < lit ? .9 : .13) * a);
          ctx.beginPath(); ctx.arc(x + c * gap, y - r * (dr * 2 + 3), dr, 0, 6.283); ctx.fill();
        }
      }
    }
    function drawTerrain(a, t) {
      const hy = H * .80, cx = W / 2, cols = 16, rows = 11, sp = reduce ? 0 : (t * (.6 + S.level * 2)) % 1;
      const amp = 6 + 26 * S.level;
      const P3 = (gx, gz) => {
        const z = gz + 1 - sp, s = 1 / z;
        const h = (Math.sin(gx * .7 + t * .8) + Math.sin((gz - t * 1.2) * .9 + gx * .3)) * amp;
        return [cx + gx * W * .09 * s * 3, hy + (H - hy) * s * 1.2 - h * s, s];
      };
      ctx.lineWidth = 1;
      for (let gz = 0; gz < rows; gz++) {
        ctx.strokeStyle = rgba(TEAL, .22 * a * Math.min(1, 1.6 / (gz + 1 - sp + .2)));
        ctx.beginPath();
        for (let gx = -cols / 2; gx <= cols / 2; gx++) { const [px, py] = P3(gx, gz); gx === -cols / 2 ? ctx.moveTo(px, py) : ctx.lineTo(px, py); }
        ctx.stroke();
      }
      ctx.strokeStyle = rgba(TEAL, .1 * a);
      for (let gx = -cols / 2; gx <= cols / 2; gx++) {
        ctx.beginPath();
        for (let gz = 0; gz < rows; gz++) { const [px, py] = P3(gx, gz); gz ? ctx.lineTo(px, py) : ctx.moveTo(px, py); }
        ctx.stroke();
      }
      const fade = ctx.createLinearGradient(0, hy - 10, 0, H);
      fade.addColorStop(0, "rgba(5,7,10,1)"); fade.addColorStop(.25, "rgba(5,7,10,0)");
      ctx.fillStyle = fade; ctx.fillRect(0, hy - 10, W, H - hy + 10);
    }

    function levelNow(t) {
      if (orb.levelSource) {
        let v = null; try { v = orb.levelSource(S.state); } catch (_) { v = null; }
        if (v !== null && v !== undefined) return Math.max(0, Math.min(1, v));
      }
      if (S.sub === "speaking") return .25 + .55 * Math.abs(Math.sin(t * 11) * Math.sin(t * 6.7 + 1));
      if (S.sub === "listening") return .12 + .3 * Math.abs(Math.sin(t * 5.1) * Math.sin(t * 1.7 + .4));
      if (S.sub === "thinking") return .18 + .1 * Math.sin(t * 6);
      return 0;
    }

    function frame(now) {
      if (orb.paused) { raf = 0; return; }
      raf = requestAnimationFrame(frame);
      if (document.hidden) return;
      const fps = orb.lowPower ? 30 : 60;
      if (last && now - last < 1000 / fps - 2) return;
      last = now;
      size();
      const t = (now - S.t0) / 1000;
      const active = S.sub !== "none" || now - S.lastAct < idleAfterMs;
      S.wake += ((active ? 1 : 0) - S.wake) * .06;
      const w = S.wake;
      S.target = Math.max(S.target, levelNow(t));
      S.level += (S.target - S.level) * .22; S.target *= .9;
      proc = S.sub === "thinking" ? (proc + .006) % 1 : Math.max(0, proc - .02);
      const L = S.level;

      const cx = W / 2, cy = H * .46;
      const base = Math.min(W * .17, H * .085) * (1 + .18 * w);
      const breathe = reduce ? 0 : Math.sin(t * (active ? 2.2 : 1.1)) * (active ? .02 : .05);
      const R = base * (1 + breathe + L * .1);
      const col = S.sub === "thinking" ? WHITE : TEAL;

      ctx.globalCompositeOperation = "source-over";
      ctx.fillStyle = "#05070A"; ctx.fillRect(0, 0, W, H);
      let g = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(W, H) * .7);
      g.addColorStop(0, rgba(col, .06 + .08 * w + .08 * L)); g.addColorStop(.5, rgba(col, .012 + .02 * w)); g.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);

      if (w > .02) {
        drawGrid(w);
        drawTerrain(w, t);
        const m = 22, top = TOP + 24;
        drawTopBar(m, top, W - 2 * m, w, t);
        label("‹  J.A.R.V.I.S  ·  " + STATE_TXT[S.sub] + (S.link ? "  ·  " + S.link : "") + "  ›", W / 2, top + 26, .85 * w, 12);
        const rowY = top + 44, rowH = Math.min(64, H * .08);
        const rr = Math.min(52, (W - 2 * m) * .15);
        drawRadar(m + rr, rowY + rowH, rr, w, t);
        const dr = Math.min(15, W * .038), dg = dr * 2 + 14;
        const dx0 = W - m - dr - 2 * dg;
        drawDial(dx0, rowY + rowH * .45, dr, Math.min(1, L * 1.2), "SES", w);
        drawDial(dx0 + dg, rowY + rowH * .45, dr, S.sub === "thinking" ? proc : (S.sub === "speaking" ? 1 : 0), "İŞLEM", w);
        drawDial(dx0 + 2 * dg, rowY + rowH * .45, dr, S.brain ? 1 : 0, "BEYİN", w);
        const wx = m + rr * 2 + 14, ww = dx0 - dr - 14 - wx;
        if (ww > 50) { ctx.strokeStyle = rgba(TEAL, .3 * w); ctx.lineWidth = 1; corners(wx - 4, rowY - 2, ww + 8, rowH + 6, 6); drawWave(wx, rowY + 2, ww, rowH - 2, w, t); }
      }

      ctx.save(); ctx.translate(cx, cy);
      ctx.globalCompositeOperation = "lighter";
      ctx.lineCap = "round";
      if (w > .02) {
        const r1 = R * 1.5, rot1 = reduce ? 0 : t * .3 * (S.sub === "thinking" ? 3 : 1);
        ctx.lineWidth = 2; ctx.strokeStyle = rgba(col, (.35 + .3 * L) * w);
        for (let i = 0; i < 4; i++) { ctx.beginPath(); ctx.arc(0, 0, r1, rot1 + i * 1.5708, rot1 + i * 1.5708 + 1.2); ctx.stroke(); }
        const r2 = R * 1.72, rot2 = reduce ? 0 : -t * .12;
        ctx.lineWidth = 5; ctx.lineCap = "butt";
        for (let i = 0; i < 36; i++) {
          const a0 = rot2 + i / 36 * 6.283;
          ctx.strokeStyle = rgba(col, ((i % 9 === 0) ? .7 : .22) * w);
          ctx.beginPath(); ctx.arc(0, 0, r2, a0, a0 + .12); ctx.stroke();
        }
        ctx.lineCap = "round";
        const r3 = R * 2.05;
        ctx.lineWidth = 1; ctx.strokeStyle = rgba(TEAL, .4 * w);
        ctx.beginPath(); ctx.arc(0, 0, r3, -1.4, .35); ctx.stroke();
        for (let i = 0; i <= 35; i++) {
          const a0 = -1.4 + i / 35 * 1.75, len = i % 7 === 0 ? 9 : 4;
          seg(Math.cos(a0) * r3, Math.sin(a0) * r3, Math.cos(a0) * (r3 + len), Math.sin(a0) * (r3 + len));
          if (i % 7 === 0) { ctx.save(); ctx.globalCompositeOperation = "source-over"; label(String(10 + i / 7 * 10), Math.cos(a0) * (r3 + 18), Math.sin(a0) * (r3 + 18), .6 * w, 9); ctx.restore(); }
        }
        const ind = -1.4 + Math.min(1, L * 1.3) * 1.75;
        ctx.fillStyle = rgba(WHITE, .9 * w);
        ctx.beginPath(); ctx.moveTo(Math.cos(ind) * (r3 - 2), Math.sin(ind) * (r3 - 2));
        ctx.lineTo(Math.cos(ind - .04) * (r3 - 10), Math.sin(ind - .04) * (r3 - 10)); ctx.lineTo(Math.cos(ind + .04) * (r3 - 10), Math.sin(ind + .04) * (r3 - 10)); ctx.fill();
        ctx.lineWidth = 2; ctx.strokeStyle = rgba(TEAL, .25 * w);
        for (let i = 0; i < 14; i++) { const a0 = 1.9 + i * .1 + (reduce ? 0 : Math.sin(t * .5) * .1); ctx.beginPath(); ctx.arc(0, 0, R * 2.15, a0, a0 + .055); ctx.stroke(); }
        if (!reduce) { ctx.strokeStyle = rgba(WHITE, .45 * w); ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(0, 0, R * 2.32, t * 1.3, t * 1.3 + .4); ctx.stroke(); }
        const br = R * 1.16;
        for (let i = 0; i < BARS; i++) {
          const a0 = i / BARS * 6.283 - 1.5708, n = (noise(a0, t * 2) + 1) / 2;
          bars[i] += ((L * (.4 + .9 * n)) * R * .24 + 1.5 - bars[i]) * .35;
          ctx.strokeStyle = rgba(col, (.3 + .55 * L) * w); ctx.lineWidth = Math.max(1.4, R * .022);
          seg(Math.cos(a0) * br, Math.sin(a0) * br, Math.cos(a0) * (br + bars[i] * w), Math.sin(a0) * (br + bars[i] * w));
        }
        if (S.sub === "thinking") {
          for (let i = 0; i < 12; i++) {
            const a0 = i / 12 * 6.283 + t * 3;
            ctx.fillStyle = rgba(WHITE, .15 + .6 * ((i / 12 + t) % 1));
            ctx.beginPath(); ctx.arc(Math.cos(a0) * R * 1.38, Math.sin(a0) * R * 1.38, 2, 0, 6.283); ctx.fill();
          }
        }
      }
      for (const p of P) {
        if (!reduce) p.a += p.s * .01 * (1 + w + L * 3);
        const rr = R * (p.r + .25 * w);
        ctx.fillStyle = rgba(col, (.1 + .3 * p.z) * (.4 + .6 * w));
        ctx.beginPath(); ctx.arc(Math.cos(p.a) * rr, Math.sin(p.a) * rr * (.55 + .45 * p.z), .6 + p.z * 1.3, 0, 6.283); ctx.fill();
      }
      g = ctx.createRadialGradient(0, 0, R * .5, 0, 0, R * 2);
      g.addColorStop(0, rgba(col, .22 + .2 * w + .3 * L)); g.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, 0, R * 2, 0, 6.283); ctx.fill();
      ctx.beginPath();
      const amp = (reduce ? 0 : .02 + .1 * L) * R;
      for (let i = 0; i <= 96; i++) {
        const a0 = i / 96 * 6.283, rr = R + noise(a0, t * (1 + L * 3)) * amp;
        i ? ctx.lineTo(Math.cos(a0) * rr, Math.sin(a0) * rr) : ctx.moveTo(Math.cos(a0) * rr, Math.sin(a0) * rr);
      }
      g = ctx.createRadialGradient(0, 0, R * .05, 0, 0, R * 1.05);
      g.addColorStop(0, rgba(WHITE, .9)); g.addColorStop(.3, rgba(col, .7 * (.55 + .45 * w)));
      g.addColorStop(.8, rgba(DEEP, .55)); g.addColorStop(1, rgba([3, 20, 22], .25));
      ctx.fillStyle = g; ctx.fill();
      ctx.strokeStyle = rgba(col, .5 + .4 * L); ctx.lineWidth = 1.2; ctx.stroke();
      drawGlobe(R * .92, t, .55 + .45 * w);
      ctx.restore();
      ctx.globalCompositeOperation = "source-over";
      if (w > .02) drawDotEq(cx - Math.min(W * .3, 120), cy + R * 2.55 + 30, Math.min(W * .6, 240), w, t);
    }
    raf = requestAnimationFrame(frame);
    return orb;
  }
  return { create, STATE_TXT };
});
