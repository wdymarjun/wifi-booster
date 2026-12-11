/* ==========================================================================
   Wi-Fi Boost Guard — Scroll-Story Motion + Hardware-Adaptive Telemetry UI
   ========================================================================== */

const calmMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const isPerfLite = document.documentElement.classList.contains("perf-lite");
const isCoarsePointer = window.matchMedia("(pointer: coarse)").matches;

/* --------------------------------------------------------------------------
   Animation 1: Reveal Observer (Scroll-Driven or Lightweight GPU Fallback)
   On perf-lite devices or browsers without view-timeline, uses translate3d
   + opacity IntersectionObserver without heavy filter: blur recomposition.
   -------------------------------------------------------------------------- */
if (!calmMotion && (isPerfLite || !CSS.supports("animation-timeline: view()"))) {
  const revealObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          revealObserver.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.12 }
  );
  document.querySelectorAll(".reveal, .reveal-media").forEach((el) => {
    el.classList.add("js-reveal");
    revealObserver.observe(el);
  });

  const bgObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        entry.target.classList.toggle("in", entry.isIntersecting);
      });
    },
    { threshold: 0.05 }
  );
  document.querySelectorAll(".bg-photo").forEach((img) => {
    img.classList.add("js-bg-photo");
    bgObserver.observe(img);
  });
}

/* --------------------------------------------------------------------------
   Animation 2: Word-by-Word Scroll Illumination (Viewport-Gated)
   Only computes scroll progress while the paragraph is visible in viewport.
   -------------------------------------------------------------------------- */
document.querySelectorAll(".light").forEach((paragraph) => {
  if (calmMotion) return;
  const words = paragraph.textContent.trim().split(/\s+/);
  paragraph.replaceChildren(
    ...words.flatMap((word) => {
      const span = document.createElement("span");
      span.textContent = word;
      span.style.opacity = "0.22";
      return [span, " "];
    })
  );
  const spans = paragraph.querySelectorAll("span");
  let visible = false;
  let lastCount = -1;

  const update = () => {
    if (!visible) return;
    const top = paragraph.getBoundingClientRect().top;
    const progress = Math.min(
      1,
      Math.max(0, (window.innerHeight * 0.85 - top) / (window.innerHeight * 0.5))
    );
    const activeCount = Math.round(progress * spans.length);
    if (activeCount === lastCount) return;
    lastCount = activeCount;
    for (let i = 0; i < spans.length; i += 1) {
      spans[i].style.opacity = i < activeCount ? "1" : "0.22";
    }
  };

  const lightIo = new IntersectionObserver(
    (entries) => {
      visible = entries[0].isIntersecting;
      if (visible) update();
    },
    { rootMargin: "120px 0px" }
  );
  lightIo.observe(paragraph);

  let ticking = false;
  window.addEventListener(
    "scroll",
    () => {
      if (!visible || ticking) return;
      ticking = true;
      requestAnimationFrame(() => {
        update();
        ticking = false;
      });
    },
    { passive: true }
  );
});

/* --------------------------------------------------------------------------
   Animation 3: Staggered Scroll-Up Closing Signature ("ARJUN SINGH")
   -------------------------------------------------------------------------- */
const sigFooter = document.querySelector(".closing-signature");
const sigName = document.querySelector(".sig-name");
if (sigFooter && sigName) {
  if (!calmMotion) {
    sigFooter.classList.add("js-sig-ready");
    const rawName = sigName.textContent.trim();
    let delayIdx = 0;
    const staggerStep = isPerfLite ? 0.045 : 0.075;
    sigName.replaceChildren(
      ...[...rawName].map((ch) => {
        if (ch === " ") {
          const sp = document.createElement("span");
          sp.className = "sig-space";
          sp.innerHTML = "&nbsp;";
          return sp;
        }
        const span = document.createElement("span");
        span.className = "sig-char";
        span.textContent = ch;
        span.style.transitionDelay = `${0.16 + delayIdx * staggerStep}s`;
        delayIdx += 1;
        return span;
      })
    );
    const sigObserver = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          const visible = entry.isIntersecting;
          sigFooter.classList.toggle("in", visible);
          if (typeof window.__sigTriggerBurst === "function") {
            window.__sigTriggerBurst(visible);
          }
        });
      },
      { threshold: 0.16 }
    );
    sigObserver.observe(sigFooter);
  }
}

/* --------------------------------------------------------------------------
   Animation 4: Slow 3D Letter-Emitted Signal VFX Canvas (#sigVfx)
   Scales DPR & particle budget automatically for low-end mobile/tablet GPUs.
   -------------------------------------------------------------------------- */
(() => {
  const canvas = document.getElementById("sigVfx");
  if (!canvas || !sigFooter || calmMotion) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  let width = 0;
  let height = 0;
  let rafId = null;
  let active = false;
  let pointerX = 0;
  let pointerY = 0;
  let targetX = 0;
  let targetY = 0;

  const maxParticles = isPerfLite ? 18 : 42;
  const particles = [];
  let charBoxes = [];

  function measureChars() {
    const fRect = sigFooter.getBoundingClientRect();
    const chars = sigFooter.querySelectorAll(".sig-char");
    charBoxes = Array.from(chars).map((el) => {
      const r = el.getBoundingClientRect();
      return {
        x: r.left - fRect.left,
        y: r.top - fRect.top,
        w: Math.max(8, r.width),
        h: Math.max(16, r.height)
      };
    });
  }

  function resize() {
    const rect = sigFooter.getBoundingClientRect();
    const dpr = isPerfLite ? 1 : Math.min(window.devicePixelRatio || 1, 2);
    width = Math.max(280, rect.width);
    height = Math.max(240, rect.height);
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    measureChars();
  }

  function spawnParticle(initial = false) {
    if (!charBoxes.length) measureChars();
    const box = charBoxes.length
      ? charBoxes[Math.floor(Math.random() * charBoxes.length)]
      : { x: width * 0.35, y: height * 0.45, w: width * 0.3, h: 48 };

    const ox = box.x + Math.random() * box.w;
    const oy = box.y + Math.random() * box.h;

    const dxCenter = ox - width * 0.5;
    const dyCenter = oy - height * 0.48;
    const outAngle = Math.atan2(dyCenter, dxCenter) + (Math.random() - 0.5) * 1.9;
    const speed = 0.24 + Math.random() * 0.48;

    const p = {
      ox,
      oy,
      dx: 0,
      dy: 0,
      z: 0.05 + Math.random() * 0.2,
      vx: Math.cos(outAngle) * speed,
      vy: Math.sin(outAngle) * speed * 0.72 - 0.08,
      vz: 0.002 + Math.random() * 0.0042,
      len: 9 + Math.random() * 14,
      alpha: 0.22 + Math.random() * 0.3,
      life: 0,
      maxLife: 165 + Math.random() * 110
    };

    if (initial) {
      p.life = Math.random() * p.maxLife;
      p.dx = p.vx * p.life;
      p.dy = p.vy * p.life;
      p.z += p.vz * p.life;
    }
    return p;
  }

  if (!isCoarsePointer && !isPerfLite) {
    sigFooter.addEventListener(
      "pointermove",
      (e) => {
        const rect = sigFooter.getBoundingClientRect();
        targetX = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
        targetY = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
        sigFooter.style.setProperty("--sig-rx", `${(-targetY * 3.5).toFixed(2)}deg`);
        sigFooter.style.setProperty("--sig-ry", `${(targetX * 4.5).toFixed(2)}deg`);
      },
      { passive: true }
    );

    sigFooter.addEventListener("pointerleave", () => {
      targetX = 0;
      targetY = 0;
      sigFooter.style.setProperty("--sig-rx", "0deg");
      sigFooter.style.setProperty("--sig-ry", "0deg");
    });
  }

  let frameCount = 0;
  function render() {
    if (!active || document.hidden) {
      rafId = null;
      return;
    }
    frameCount += 1;
    if (!isPerfLite && frameCount % 36 === 0) measureChars();
    pointerX += (targetX - pointerX) * 0.04;
    pointerY += (targetY - pointerY) * 0.04;

    ctx.clearRect(0, 0, width, height);

    if (particles.length < maxParticles) {
      particles.push(spawnParticle(false));
    }

    for (let i = 0; i < particles.length; i += 1) {
      const p = particles[i];
      p.life += 1;
      p.dx += p.vx;
      p.dy += p.vy;
      p.z += p.vz;

      if (p.life >= p.maxLife) {
        particles[i] = spawnParticle(false);
        continue;
      }

      const perspective = 1 / Math.max(0.28, 1.25 - p.z * 0.42);
      const sx = p.ox + p.dx * perspective + pointerX * p.z * 24;
      const sy = p.oy + p.dy * perspective + pointerY * p.z * 14;
      const norm = Math.hypot(p.vx, p.vy) || 1;
      const tx = sx - (p.vx / norm) * p.len * perspective;
      const ty = sy - (p.vy / norm) * p.len * perspective;

      const fadeIn = Math.min(1, p.life / 42);
      const fadeOut = Math.max(0, 1 - p.life / p.maxLife);
      const alpha = p.alpha * fadeIn * fadeOut;

      ctx.beginPath();
      ctx.moveTo(tx, ty);
      ctx.lineTo(sx, sy);
      ctx.strokeStyle = `rgba(255, 255, 255, ${alpha.toFixed(3)})`;
      ctx.lineWidth = Math.min(1.5, 0.55 * perspective);
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(sx, sy, Math.min(1.6, 0.65 * perspective), 0, Math.PI * 2);
      ctx.fillStyle = `rgba(255, 255, 255, ${Math.min(0.85, alpha * 1.25).toFixed(3)})`;
      ctx.fill();
    }

    rafId = requestAnimationFrame(render);
  }

  window.__sigTriggerBurst = (isVisible) => {
    active = isVisible;
    if (active) {
      resize();
      if (particles.length === 0) {
        for (let i = 0; i < maxParticles; i += 1) particles.push(spawnParticle(true));
      }
      setTimeout(measureChars, 1100);
      if (!rafId) rafId = requestAnimationFrame(render);
    }
  };

  window.addEventListener("resize", resize, { passive: true });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && active && !rafId) rafId = requestAnimationFrame(render);
  });
  resize();
})();

/* --------------------------------------------------------------------------
   Live API & Interactive Cloud Preview Fallback (With DOM Diffing)
   -------------------------------------------------------------------------- */
let formLoaded = false;
let cloudPreview = false;
let lastToggleSig = "";
let lastAppsSig = "";
let lastChipsSig = "";
let lastLogSig = "";

const demoState = {
  config: {
    mode: "auto",
    aggressiveness: "balanced",
    dns_preset: "cloudflare",
    custom_dns_servers: ["1.1.1.1", "1.0.0.1"],
    thresholds: {
      ping_bad_ms: 85, ping_good_ms: 55, jitter_bad_ms: 25,
      packet_loss_bad_pct: 3, wifi_signal_bad_pct: 45,
      bad_streak_to_boost: 2, good_streak_to_restore: 4, check_interval_sec: 3
    },
    boost_options: {
      pause_windows_updates: true, firewall_block_hogs: true, qos_dscp_priority: true,
      disable_wifi_background_scan: true, max_wifi_performance_power: true,
      adjust_process_priority: true, unlock_multimedia_throttling: true,
      tcp_low_latency_tuning: true, tcp_anti_bufferbloat_autotune: false, switch_fast_dns: false
    },
    gaming_apps: ["VALORANT-Win64-Shipping.exe", "cs2.exe", "GTA5.exe", "Minecraft.exe"],
    video_apps: ["Discord.exe", "obs64.exe", "zoom.exe", "chrome.exe"],
    background_hogs: ["OneDrive.exe", "qbittorrent.exe", "GoogleUpdate.exe", "msedgeupdate.exe"],
    manual_blocked_apps: [],
    whitelist_apps: ["steam.exe", "RiotClientServices.exe", "vgc.exe", "svchost.exe"]
  },
  boost: {
    active: false, profile: "none", aggressiveness: "balanced", is_admin: true,
    blocked_apps: [], prioritized_apps: [], paused_services: [],
    wifi_scan_disabled: false, wifi_max_perf: false, multimedia_unthrottled: false,
    tcp_tuned: false, dns_overridden: [], boost_activations: 2, total_boost_seconds: 48.5,
    actions_log: [
      "[02:30:12] Cloud Preview active — run Start-WiFiBoost.bat locally for real Windows control",
      "[02:28:40] Normal mode restored — all system tweaks & blocks cleared",
      "[02:27:51] QoS DSCP 46 prioritized: VALORANT-Win64-Shipping.exe"
    ]
  },
  history: [],
  last_speed_check: { ok: true, download_mbps: 142.6, bufferbloat_grade: "A", idle_ping_ms: 19.4, loaded_ping_ms: 26.8, bloat_delta_ms: 7.4 },
  last_dns_benchmark: [
    { preset: "cloudflare", label: "Cloudflare", ip: "1.1.1.1", latency_ms: 14.2 },
    { preset: "google", label: "Google", ip: "8.8.8.8", latency_ms: 18.6 },
    { preset: "quad9", label: "Quad9", ip: "9.9.9.9", latency_ms: 24.1 },
    { preset: "opendns", label: "OpenDNS", ip: "208.67.222.222", latency_ms: 29.8 }
  ]
};

function demoTick() {
  const boostOn = demoState.config.mode === "gaming" || demoState.config.mode === "video";
  const basePing = boostOn ? 18 + Math.random() * 7 : 26 + Math.random() * 14;
  const ping = Number(basePing.toFixed(1));
  const gw = Number((2.2 + Math.random() * 2.1).toFixed(1));
  const jitter = Number((boostOn ? 1.4 + Math.random() * 2.1 : 3.2 + Math.random() * 4.5).toFixed(1));
  demoState.history.push({ ts: Date.now() / 1000, ping_ms: ping, gateway_ping_ms: gw, jitter_ms: jitter, rx_mbps: 18.4, tx_mbps: 4.2, quality: "good" });
  if (demoState.history.length > 40) demoState.history.shift();

  demoState.boost.active = boostOn;
  demoState.boost.profile = boostOn ? demoState.config.mode : "none";
  demoState.boost.aggressiveness = demoState.config.aggressiveness;
  demoState.boost.prioritized_apps = boostOn
    ? (demoState.config.mode === "gaming" ? ["VALORANT-Win64-Shipping.exe"] : ["Discord.exe", "obs64.exe"])
    : [];
  demoState.boost.blocked_apps = boostOn && demoState.config.aggressiveness !== "gentle"
    ? ["OneDrive.exe", "GoogleUpdate.exe"]
    : [];
  demoState.boost.paused_services = boostOn ? ["BITS", "DoSvc"] : [];
  demoState.boost.wifi_scan_disabled = boostOn && demoState.config.boost_options.disable_wifi_background_scan;
  demoState.boost.wifi_max_perf = boostOn && demoState.config.boost_options.max_wifi_performance_power;
  demoState.boost.multimedia_unthrottled = boostOn && demoState.config.boost_options.unlock_multimedia_throttling;
  demoState.boost.tcp_tuned = boostOn && demoState.config.boost_options.tcp_low_latency_tuning;

  const pings = demoState.history.map((h) => h.ping_ms);
  const sorted = [...pings].sort((a, b) => a - b);
  return {
    latest_sample: {
      ping_ms: ping, gateway_ip: "192.168.1.1", gateway_ping_ms: gw, jitter_ms: jitter,
      packet_loss_pct: 0, rx_mbps: Number((12 + Math.random() * 14).toFixed(2)), tx_mbps: 3.4,
      quality: "good", bottleneck: "Healthy (Cloud Preview)", reason: "Simulated preview — run locally for live NIC control",
      wifi: { interface: "Wi-Fi", connected: true, ssid: "Wi-Fi 6 Preview", band: "5 GHz", signal_pct: 94, rx_link_mbps: 866.7 }
    },
    history: demoState.history,
    stats: {
      ping_min: sorted[0], ping_avg: Number((pings.reduce((a, b) => a + b, 0) / pings.length).toFixed(1)),
      ping_p95: sorted[Math.max(0, Math.floor(sorted.length * 0.95) - 1)], ping_max: sorted[sorted.length - 1]
    },
    detection: {
      foreground_name: demoState.config.mode === "video" ? "Discord.exe" : "VALORANT-Win64-Shipping.exe",
      recommended_profile: demoState.config.mode === "video" ? "video" : "gaming",
      gaming_apps: [{ name: "VALORANT-Win64-Shipping.exe", category: "gaming", tcp_conns: 4, udp_conns: 8, is_foreground: true, is_whitelisted: false }],
      video_apps: [{ name: "Discord.exe", category: "video", tcp_conns: 3, udp_conns: 5, is_foreground: false, is_whitelisted: false }],
      background_hogs: [
        { name: "OneDrive.exe", category: "hog", tcp_conns: 3, udp_conns: 0, is_foreground: false, is_whitelisted: false },
        { name: "GoogleUpdate.exe", category: "hog", tcp_conns: 1, udp_conns: 0, is_foreground: false, is_whitelisted: false }
      ],
      other_network_apps: [{ name: "steam.exe", category: "other", tcp_conns: 5, udp_conns: 2, is_foreground: false, is_whitelisted: true }]
    },
    boost: demoState.boost,
    config: demoState.config,
    last_speed_check: demoState.last_speed_check,
    last_dns_benchmark: demoState.last_dns_benchmark
  };
}

const TOGGLE_DEFS = [
  ["firewall_block_hogs", "Windows Firewall Hog Blocking", "Outbound block rules for background hogs during Boost"],
  ["qos_dscp_priority", "QoS DSCP Packet Tagging", "Prioritizes Gaming (DSCP 46) and Video (DSCP 34)"],
  ["pause_windows_updates", "Pause Windows Updates / BITS / DoSvc", "Halts background OS download bursts when poor link detected"],
  ["disable_wifi_background_scan", "Lock Wi-Fi Background Scans", "Stops periodic SSID roaming spikes while connected"],
  ["max_wifi_performance_power", "Wi-Fi Adapter Max Performance", "Prevents wireless power-saving sleep latency"],
  ["adjust_process_priority", "CPU Priority Boost & Hog Throttling", "Elevates active foreground app and lowers hogs"],
  ["unlock_multimedia_throttling", "Unlock Multimedia Throttling", "Disables Windows NetworkThrottlingIndex during Boost"],
  ["tcp_low_latency_tuning", "TCP Low-Latency Stack (RSC Off)", "Disables Receive Segment Coalescing micro-batching"],
  ["tcp_anti_bufferbloat_autotune", "TCP Anti-Bufferbloat Auto-Tune", "Caps TCP receive window bursts on congested links"],
  ["switch_fast_dns", "Auto-Switch Fast DNS", "Switches Wi-Fi DNS to your selected preset during Boost"]
];

async function api(path, method = "GET", body = null) {
  if (cloudPreview) {
    if (path === "/api/state") return demoTick();
    if (path === "/api/mode") { demoState.config.mode = body.mode; demoState.boost.actions_log.unshift(`[Preview] Mode set to ${body.mode.toUpperCase()}`); return { ok: true }; }
    if (path === "/api/aggressiveness") { demoState.config.aggressiveness = body.level; demoState.boost.actions_log.unshift(`[Preview] Level set to ${body.level.toUpperCase()}`); return { ok: true }; }
    if (path === "/api/boost_options") { Object.assign(demoState.config.boost_options, body); return { ok: true }; }
    if (path === "/api/restore") { demoState.config.mode = "normal"; demoState.boost.actions_log.unshift("[Preview] Restored normal state"); return { ok: true }; }
    if (path === "/api/dns/config") { demoState.config.dns_preset = body.preset; return { ok: true }; }
    return { ok: true };
  }
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body !== null) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  const ct = res.headers.get("content-type") || "";
  if (!res.ok || !ct.includes("application/json")) {
    throw new Error("Local API unavailable");
  }
  return await res.json();
}

async function setMode(mode) { await api("/api/mode", "POST", { mode }); await refresh(); }
async function setAggressiveness(level) { await api("/api/aggressiveness", "POST", { level }); await refresh(); }
async function restoreAll() { await api("/api/restore", "POST", {}); await refresh(); }
async function flushDns() { await api("/api/dns/flush", "POST", {}); await refresh(); }
async function restoreDns() { await api("/api/dns/restore", "POST", {}); await refresh(); }
async function toggleOption(key, val) { await api("/api/boost_options", "POST", { [key]: val }); await refresh(); }
async function quickApp(app, action) { await api("/api/apps/quick", "POST", { app, action }); await refresh(); }
async function removeApp(listName, app) { await api("/api/apps", "POST", { action: "remove", list: listName, app }); await refresh(); }

async function addCustomApp() {
  const input = document.getElementById("customAppName");
  const list = document.getElementById("customAppList").value;
  const app = input.value.trim();
  if (!app) return;
  await api("/api/apps", "POST", { action: "add", list, app });
  input.value = "";
  await refresh();
}

async function saveThresholds() {
  await api("/api/thresholds", "POST", {
    ping_bad_ms: parseFloat(document.getElementById("tPingBad").value),
    ping_good_ms: parseFloat(document.getElementById("tPingGood").value),
    jitter_bad_ms: parseFloat(document.getElementById("tJitterBad").value),
    packet_loss_bad_pct: parseFloat(document.getElementById("tLossBad").value),
    wifi_signal_bad_pct: parseInt(document.getElementById("tSignalBad").value, 10),
    check_interval_sec: parseFloat(document.getElementById("tInterval").value),
    bad_streak_to_boost: parseInt(document.getElementById("tBadStreak").value, 10),
    good_streak_to_restore: parseInt(document.getElementById("tGoodStreak").value, 10)
  });
  const msg = document.getElementById("saveMsg");
  msg.textContent = "Thresholds saved.";
  setTimeout(() => { msg.textContent = ""; }, 2000);
  await refresh();
}

async function saveDns(applyNow) {
  const preset = document.getElementById("dnsPreset").value;
  const custom = document.getElementById("dnsCustom").value.split(",").map((s) => s.trim()).filter(Boolean);
  await api("/api/dns/config", "POST", { preset, custom_servers: custom, apply_now: applyNow });
  await refresh();
}

async function applyDnsPreset(preset) {
  document.getElementById("dnsPreset").value = preset;
  await api("/api/dns/config", "POST", { preset, apply_now: true });
  await refresh();
}

async function runSpeedCheck() {
  const btn = document.getElementById("btnSpeed");
  btn.disabled = true;
  btn.textContent = "Testing Link & Bufferbloat...";
  try { await api("/api/speedcheck", "POST", {}); }
  finally { btn.disabled = false; btn.textContent = "Run Speed + Bufferbloat"; await refresh(); }
}

async function runDnsBenchmark() {
  const btn = document.getElementById("btnDnsBench");
  btn.disabled = true;
  btn.textContent = "Benchmarking...";
  try { await api("/api/dns/benchmark", "POST", {}); }
  finally { btn.disabled = false; btn.textContent = "Run DNS Benchmark"; await refresh(); }
}

function drawChart(history, badThreshold) {
  const svg = document.getElementById("pingChart");
  if (!svg || !history || history.length === 0) return;
  const w = 640, h = 180, pad = 12;
  const pings = history.map((s) => (s.ping_ms === null ? 250 : s.ping_ms));
  const gws = history.map((s) => (s.gateway_ping_ms === null || s.gateway_ping_ms === undefined ? 0 : s.gateway_ping_ms));
  const maxVal = Math.max(120, badThreshold * 1.4, ...pings, ...gws);
  const step = history.length > 1 ? (w - pad * 2) / (history.length - 1) : 0;

  const toPts = (arr) => arr.map((v, i) => {
    const x = pad + i * step;
    const y = h - pad - (Math.min(v, maxVal) / maxVal) * (h - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");

  const threshY = h - pad - (Math.min(badThreshold, maxVal) / maxVal) * (h - pad * 2);
  svg.innerHTML = `
    <line x1="${pad}" y1="${threshY.toFixed(1)}" x2="${w - pad}" y2="${threshY.toFixed(1)}"
          stroke="rgba(255,255,255,0.22)" stroke-dasharray="4 4" stroke-width="1.25" />
    <polyline fill="none" stroke="#86868b" stroke-width="2" points="${toPts(gws)}" />
    <polyline fill="none" stroke="#ffffff" stroke-width="2.5" points="${toPts(pings)}" />
  `;
}

function renderChips(elId, listName, items) {
  const el = document.getElementById(elId);
  if (!el) return;
  el.innerHTML = items.map((x) =>
    `<span class="chip">${x}<button onclick="removeApp('${listName}','${x.replace(/'/g, "\\'")}')">×</button></span>`
  ).join("") || '<span class="muted-copy" style="font-size:0.8rem">None</span>';
}

async function refresh() {
  try {
    const data = await api("/api/state");
    const sample = data.latest_sample;
    const boost = data.boost;
    const det = data.detection;
    const cfg = data.config;
    const stats = data.stats;

    document.getElementById("adminBanner").style.display = boost.is_admin ? "none" : "block";
    document.getElementById("navAdmin").textContent = cloudPreview
      ? "Cloud Preview"
      : boost.is_admin ? "Admin Ready" : "Limited Mode";

    const modeMap = { auto: "btnAuto", gaming: "btnGaming", video: "btnVideo", normal: "btnNormal" };
    Object.entries(modeMap).forEach(([m, id]) => {
      document.getElementById(id).className = cfg.mode === m ? "btn active" : "btn";
    });

    const agMap = { gentle: "agGentle", balanced: "agBalanced", strict: "agStrict" };
    Object.entries(agMap).forEach(([lvl, id]) => {
      document.getElementById(id).className = cfg.aggressiveness === lvl ? "btn active" : "btn";
    });

    const boostPill = document.getElementById("navBoost");
    boostPill.textContent = boost.active ? `BOOST: ${boost.profile.toUpperCase()}` : "BOOST: STANDBY";
    boostPill.className = boost.active ? "pill solid" : "pill";

    if (sample) {
      const q = sample.quality;
      document.getElementById("navDot").className = q === "poor" ? "status-dot poor" : "status-dot";
      document.getElementById("heroQuality").textContent = `Link: ${q.toUpperCase()}`;
      document.getElementById("heroBottleneck").textContent = sample.bottleneck;
      document.getElementById("heroProfile").textContent = `Target: ${det.recommended_profile.toUpperCase()}`;

      document.getElementById("statPing").innerHTML =
        (sample.ping_ms !== null ? `${sample.ping_ms}<span style="font-size:0.45em"> ms</span>` : "Timeout") + "<sup>1</sup>";
      document.getElementById("statPingSub").textContent =
        `Jitter ${sample.jitter_ms} ms · Loss ${sample.packet_loss_pct}% · ${sample.reason}`;

      document.getElementById("statGw").innerHTML =
        (sample.gateway_ping_ms !== null ? `${sample.gateway_ping_ms}<span style="font-size:0.45em"> ms</span>` : "--") + "<sup>2</sup>";
      document.getElementById("statGwSub").textContent =
        sample.gateway_ip ? `Router ${sample.gateway_ip} · ${sample.bottleneck}` : "Gateway probe pending";

      const w = sample.wifi;
      document.getElementById("statWifi").innerHTML =
        (w.signal_pct !== null ? `${w.signal_pct}<span style="font-size:0.45em">%</span>` : "--") + "<sup>3</sup>";
      document.getElementById("statWifiSub").textContent = w.connected
        ? `${w.ssid || w.interface} (${w.band || "Wi-Fi"}) · Down ${sample.rx_mbps} / Up ${sample.tx_mbps} Mbps`
        : "Wi-Fi disconnected";

      drawChart(data.history, cfg.thresholds.ping_bad_ms);
    }

    if (stats && stats.ping_avg !== null) {
      document.getElementById("statsLine").textContent =
        `min ${stats.ping_min} ms · avg ${stats.ping_avg} ms · p95 ${stats.ping_p95} ms · max ${stats.ping_max} ms`;
    }

    if (data.last_speed_check) {
      const sc = data.last_speed_check;
      document.getElementById("speedOut").textContent = sc.ok
        ? `${sc.download_mbps} Mbps · Grade ${sc.bufferbloat_grade} (Idle ${sc.idle_ping_ms ?? "--"}ms -> Loaded ${sc.loaded_ping_ms ?? "--"}ms)`
        : `Speed test error: ${sc.error}`;
    }

    document.getElementById("bPrioritized").textContent = boost.prioritized_apps.length ? boost.prioritized_apps.join(", ") : "None";
    document.getElementById("bBlocked").textContent = boost.blocked_apps.length ? boost.blocked_apps.join(", ") : "None";
    document.getElementById("bServices").textContent = boost.paused_services.length ? boost.paused_services.join(", ") : "Normal";
    document.getElementById("bWifiTweaks").textContent =
      `Scan ${boost.wifi_scan_disabled ? "Locked" : "Normal"} · Power ${boost.wifi_max_perf ? "Max Perf" : "Default"}`;
    document.getElementById("bStackTweaks").textContent =
      `Multimedia ${boost.multimedia_unthrottled ? "Unlocked" : "Default"} · TCP ${boost.tcp_tuned ? "Tuned" : "Default"} · DNS ${boost.dns_overridden.length ? boost.dns_overridden.join(", ") : "Auto"}`;
    document.getElementById("bSession").textContent = `${boost.boost_activations} boosts (${boost.total_boost_seconds}s active)`;

    // Skip rebuilding DOM for toggles, tables, chips, and logs unless data changed
    const toggleSig = JSON.stringify(cfg.boost_options);
    if (toggleSig !== lastToggleSig) {
      lastToggleSig = toggleSig;
      document.getElementById("toggleGrid").innerHTML = TOGGLE_DEFS.map(([k, title, desc]) => {
        const checked = cfg.boost_options[k] ? "checked" : "";
        return `<label class="toggle-item">
          <div><span>${title}</span><small>${desc}</small></div>
          <input type="checkbox" ${checked} onchange="toggleOption('${k}', this.checked)" />
        </label>`;
      }).join("");
    }

    document.getElementById("fgInfo").textContent = `Active foreground window: ${det.foreground_name || "Unknown"}`;
    const blockedSet = new Set(boost.blocked_apps.map((x) => x.toLowerCase()));
    const prioSet = new Set(boost.prioritized_apps.map((x) => x.toLowerCase()));
    const allApps = [...det.gaming_apps, ...det.video_apps, ...det.background_hogs, ...det.other_network_apps];
    const appsSig = JSON.stringify({ allApps, blocked: boost.blocked_apps, prio: boost.prioritized_apps, active: boost.active });
    if (appsSig !== lastAppsSig) {
      lastAppsSig = appsSig;
      document.getElementById("appsTable").innerHTML = allApps.map((app) => {
        let st = app.is_whitelisted ? "Whitelisted" : "Active";
        if (prioSet.has(app.name.toLowerCase()) || (boost.active && (app.category === "gaming" || app.category === "video"))) st = "Prioritized";
        if (blockedSet.has(app.name.toLowerCase())) st = "Firewall Blocked";
        const esc = app.name.replace(/'/g, "\\'");
        return `<tr>
          <td><strong>${app.name}</strong>${app.is_foreground ? " ★" : ""}</td>
          <td><span class="pill">${app.category.toUpperCase()}</span></td>
          <td>${app.tcp_conns} TCP / ${app.udp_conns} UDP</td>
          <td><span class="pill ${st === "Prioritized" ? "accent" : ""}">${st}</span></td>
          <td>
            <div style="display:flex;gap:0.35rem;flex-wrap:wrap;">
              <button class="btn sm" onclick="quickApp('${esc}','gaming')">Game</button>
              <button class="btn sm" onclick="quickApp('${esc}','video')">Video</button>
              <button class="btn sm" onclick="quickApp('${esc}','whitelist')">Safe</button>
              <button class="btn sm" onclick="quickApp('${esc}','${app.category === "hog" ? "unblock" : "block"}')">${app.category === "hog" ? "Unblock" : "Block"}</button>
            </div>
          </td>
        </tr>`;
      }).join("") || '<tr><td colspan="5" style="color:var(--muted)">No networked processes detected</td></tr>';
    }

    const chipsSig = JSON.stringify([cfg.gaming_apps, cfg.video_apps, cfg.background_hogs, cfg.manual_blocked_apps, cfg.whitelist_apps]);
    if (chipsSig !== lastChipsSig) {
      lastChipsSig = chipsSig;
      renderChips("chipsGaming", "gaming_apps", cfg.gaming_apps);
      renderChips("chipsVideo", "video_apps", cfg.video_apps);
      renderChips("chipsHogs", "background_hogs", [...cfg.background_hogs, ...cfg.manual_blocked_apps]);
      renderChips("chipsWhitelist", "whitelist_apps", cfg.whitelist_apps);
    }

    if (data.last_dns_benchmark) {
      document.getElementById("dnsTable").innerHTML = data.last_dns_benchmark.map((r) =>
        `<tr><td>${r.label}</td><td>${r.ip}</td><td>${r.latency_ms !== null ? r.latency_ms + " ms" : "Timeout"}</td>
         <td><button class="btn sm" onclick="applyDnsPreset('${r.preset}')">Use Now</button></td></tr>`
      ).join("");
    }

    if (!formLoaded) {
      document.getElementById("tPingBad").value = cfg.thresholds.ping_bad_ms;
      document.getElementById("tPingGood").value = cfg.thresholds.ping_good_ms;
      document.getElementById("tJitterBad").value = cfg.thresholds.jitter_bad_ms;
      document.getElementById("tLossBad").value = cfg.thresholds.packet_loss_bad_pct;
      document.getElementById("tSignalBad").value = cfg.thresholds.wifi_signal_bad_pct;
      document.getElementById("tInterval").value = cfg.thresholds.check_interval_sec;
      document.getElementById("tBadStreak").value = cfg.thresholds.bad_streak_to_boost;
      document.getElementById("tGoodStreak").value = cfg.thresholds.good_streak_to_restore;
      document.getElementById("dnsPreset").value = cfg.dns_preset;
      document.getElementById("dnsCustom").value = (cfg.custom_dns_servers || []).join(", ");
      formLoaded = true;
    }

    const logSig = JSON.stringify(boost.actions_log);
    if (logSig !== lastLogSig) {
      lastLogSig = logSig;
      document.getElementById("logBox").innerHTML = boost.actions_log.length
        ? boost.actions_log.map((l) => `<div>${l}</div>`).join("")
        : "Monitoring initialized. Waiting for events.";
    }
  } catch (err) {
    if (!cloudPreview) {
      cloudPreview = true;
      await refresh();
      return;
    }
    console.error(err);
  }
}

refresh();
setInterval(() => {
  if (!document.hidden) refresh();
}, 2000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
});
