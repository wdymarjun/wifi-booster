/* ==========================================================================
   Wi-Fi Boost Guard — Scroll-Story Motion + Live Telemetry Controller
   ========================================================================== */

const calmMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/* --------------------------------------------------------------------------
   Animation 1: Blur-in Reveal Fallback (DESIGN.md Section 5.1)
   Uses CSS scroll-driven view-timeline when supported; otherwise attaches
   an IntersectionObserver that slowly unblurs & settles elements over 1.15s.
   -------------------------------------------------------------------------- */
if (!calmMotion && !CSS.supports("animation-timeline: view()")) {
  const revealObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          revealObserver.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.16 }
  );
  document.querySelectorAll(".reveal, .reveal-media").forEach((el) => {
    el.classList.add("js-reveal");
    revealObserver.observe(el);
  });

  /* Background stage photos smoothly transition in and out as sections enter/leave */
  const bgObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        entry.target.classList.toggle("in", entry.isIntersecting);
      });
    },
    { threshold: 0.08 }
  );
  document.querySelectorAll(".bg-photo").forEach((img) => {
    img.classList.add("js-bg-photo");
    bgObserver.observe(img);
  });
}

/* --------------------------------------------------------------------------
   Animation 2: Word-by-Word Scroll Illumination (DESIGN.md Section 5.3)
   Splits .light paragraphs into word spans and raises opacity from 0.18 -> 1
   as the paragraph moves from 85% down the viewport up to 35% down.
   -------------------------------------------------------------------------- */
document.querySelectorAll(".light").forEach((paragraph) => {
  if (calmMotion) return;
  const words = paragraph.textContent.trim().split(/\s+/);
  paragraph.replaceChildren(
    ...words.flatMap((word) => {
      const span = document.createElement("span");
      span.textContent = word;
      span.style.opacity = "0.18";
      return [span, " "];
    })
  );
  const spans = paragraph.querySelectorAll("span");
  const update = () => {
    const top = paragraph.getBoundingClientRect().top;
    const progress = Math.min(
      1,
      Math.max(0, (window.innerHeight * 0.85 - top) / (window.innerHeight * 0.5))
    );
    spans.forEach((span, idx) => {
      span.style.opacity = idx < progress * spans.length ? "1" : "0.18";
    });
  };
  let ticking = false;
  window.addEventListener(
    "scroll",
    () => {
      if (!ticking) {
        ticking = true;
        requestAnimationFrame(() => {
          update();
          ticking = false;
        });
      }
    },
    { passive: true }
  );
  update();
});

/* --------------------------------------------------------------------------
   Animation 3: Staggered Scroll-Up Closing Signature ("ARJUN SINGH")
   Splits .sig-name into individually staggered characters that rise smoothly
   from blurred depth into crisp alignment when scrolled into view.
   -------------------------------------------------------------------------- */
const sigFooter = document.querySelector(".closing-signature");
const sigName = document.querySelector(".sig-name");
if (sigFooter && sigName) {
  if (!calmMotion) {
    sigFooter.classList.add("js-sig-ready");
    const rawName = sigName.textContent.trim();
    let delayIdx = 0;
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
        span.style.transitionDelay = `${0.16 + delayIdx * 0.045}s`;
        delayIdx += 1;
        return span;
      })
    );
    const sigObserver = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          sigFooter.classList.toggle("in", entry.isIntersecting);
        });
      },
      { threshold: 0.22 }
    );
    sigObserver.observe(sigFooter);
  }
}

/* --------------------------------------------------------------------------
   Live API & Interactive Controls
   -------------------------------------------------------------------------- */
let formLoaded = false;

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
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body !== null) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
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
    document.getElementById("navAdmin").textContent = boost.is_admin ? "Admin Ready" : "Limited Mode";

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

    document.getElementById("toggleGrid").innerHTML = TOGGLE_DEFS.map(([k, title, desc]) => {
      const checked = cfg.boost_options[k] ? "checked" : "";
      return `<label class="toggle-item">
        <div><span>${title}</span><small>${desc}</small></div>
        <input type="checkbox" ${checked} onchange="toggleOption('${k}', this.checked)" />
      </label>`;
    }).join("");

    document.getElementById("fgInfo").textContent = `Active foreground window: ${det.foreground_name || "Unknown"}`;
    const blockedSet = new Set(boost.blocked_apps.map((x) => x.toLowerCase()));
    const prioSet = new Set(boost.prioritized_apps.map((x) => x.toLowerCase()));
    const allApps = [...det.gaming_apps, ...det.video_apps, ...det.background_hogs, ...det.other_network_apps];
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

    renderChips("chipsGaming", "gaming_apps", cfg.gaming_apps);
    renderChips("chipsVideo", "video_apps", cfg.video_apps);
    renderChips("chipsHogs", "background_hogs", [...cfg.background_hogs, ...cfg.manual_blocked_apps]);
    renderChips("chipsWhitelist", "whitelist_apps", cfg.whitelist_apps);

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

    document.getElementById("logBox").innerHTML = boost.actions_log.length
      ? boost.actions_log.map((l) => `<div>${l}</div>`).join("")
      : "Monitoring initialized. Waiting for events.";
  } catch (err) {
    console.error(err);
  }
}

refresh();
setInterval(refresh, 2000);
