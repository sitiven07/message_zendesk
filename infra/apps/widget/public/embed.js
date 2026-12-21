/*!
 * Wuala Support · embed.js (U2, FR-08). Instalación:
 *   <script src="https://<widget>/embed.js" data-widget="wk_…" async></script>
 * Sin dependencias. Crea el lanzador en un Shadow DOM cerrado y el iframe al primer clic.
 * Solo acepta mensajes del origen del widget y de su propio iframe (BR-EM-02).
 */
(function () {
  "use strict";
  var w = window;
  var d = document;
  if (w.WualaSupport && w.WualaSupport.loaded) return;

  var SRC = "wuala-support";
  var ICONS = {
    chat: "M4 4h16v12H7l-3 3z",
    help: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm-1 15h2v-2h-2zm0-4h2V7h-2z",
    headset: "M12 3a8 8 0 0 0-8 8v6a2 2 0 0 0 2 2h2v-7H6v-1a6 6 0 0 1 12 0v1h-2v7h2a2 2 0 0 0 2-2v-6a8 8 0 0 0-8-8z",
    sparkles: "M12 2l2 6 6 2-6 2-2 6-2-6-6-2 6-2zM19 15l1 3 3 1-3 1-1 3-1-3-3-1 3-1z",
  };
  var script =
    d.currentScript ||
    (function () {
      var all = d.querySelectorAll("script[data-widget]");
      return all[all.length - 1];
    })();
  var handlers = {};
  var st = { open: false, ready: false, frame: null, panel: null, launcher: null, badge: null, queue: [], cfg: null };
  var api = {
    loaded: true,
    open: function () {
      show(true);
    },
    close: function () {
      show(false);
    },
    identify: function (data) {
      var clean = {};
      ["name", "email", "external_id"].forEach(function (k) {
        if (data && typeof data[k] === "string") clean[k] = data[k].slice(0, 120);
      });
      send("identify", clean);
    },
    on: function (event, fn) {
      (handlers[event] = handlers[event] || []).push(fn);
    },
  };
  w.WualaSupport = api;

  var key = script && script.getAttribute("data-widget");
  if (!key || !/^wk_[a-z2-7]{16}$/.test(key)) {
    console.warn("[WualaSupport] data-widget no es válido");
    return;
  }
  var base = new URL(script.src, location.href).origin;
  var storeKey = "ws:" + key + ":open";

  function emit(event, data) {
    (handlers[event] || []).forEach(function (fn) {
      try {
        fn(data);
      } catch (e) {
        console.warn("[WualaSupport]", e);
      }
    });
  }

  function remember(open) {
    try {
      if (open) localStorage.setItem(storeKey, "1");
      else localStorage.removeItem(storeKey);
    } catch {
      /* almacenamiento bloqueado (modo privado): se ignora */
    }
  }

  function post(type, data) {
    st.frame.contentWindow.postMessage({ source: SRC, v: 1, type: type, data: data || {} }, base);
  }

  function send(type, data) {
    if (st.ready) post(type, data);
    else st.queue.push([type, data]);
  }

  function setUnread(n) {
    st.badge.textContent = n > 9 ? "9+" : String(n);
    st.badge.hidden = !n;
  }

  function createFrame() {
    var f = d.createElement("iframe");
    f.src = base + "/embed/frame/" + key + "/?host=" + encodeURIComponent(location.origin);
    f.title = st.cfg.texts.title;
    f.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms allow-popups");
    f.setAttribute("allow", "clipboard-write");
    st.panel.appendChild(f);
    st.frame = f;
  }

  function show(open) {
    if (!st.cfg || open === st.open) return;
    st.open = open;
    if (open && !st.frame) createFrame();
    st.panel.hidden = !open;
    st.launcher.setAttribute("aria-expanded", String(open));
    remember(open);
    if (open) {
      setUnread(0);
      if (st.ready) post("open");
      st.frame.focus();
    } else {
      if (st.ready) post("close");
      st.launcher.focus();
    }
    emit(open ? "open" : "close");
  }

  function onMessage(e) {
    if (!st.frame || e.origin !== base || e.source !== st.frame.contentWindow) return;
    var m = e.data;
    if (!m || m.source !== SRC || m.v !== 1) return;
    if (m.type === "ready") {
      st.ready = true;
      st.queue.splice(0).forEach(function (q) {
        post(q[0], q[1]);
      });
      if (st.open) post("open");
    } else if (m.type === "unread" && !st.open) {
      var n = Number(m.data && m.data.count) || 0;
      setUnread(n);
      emit("unread", n);
    } else if (m.type === "close") {
      show(false);
    }
  }

  function css(t) {
    var side = t.position === "bottom-left" ? "left" : "right";
    return (
      ":host{all:initial}" +
      ".l{position:fixed;" +
      side +
      ":24px;bottom:24px;width:60px;height:60px;border:0;border-radius:50%;cursor:pointer;" +
      "background:" +
      t.primary +
      ";color:" +
      t.on_primary +
      ";box-shadow:0 10px 30px rgba(0,0,0,.25);" +
      "z-index:2147483000;display:grid;place-items:center;transition:transform .15s}" +
      ".l:hover{transform:scale(1.06)}.l:focus-visible{outline:2px solid " +
      t.text +
      ";outline-offset:3px}" +
      ".l svg{width:28px;height:28px;fill:currentColor}" +
      ".b{position:absolute;top:-4px;" +
      side +
      ":-4px;min-width:20px;height:20px;border-radius:10px;" +
      "background:#d93025;color:#fff;font:600 12px/20px system-ui,sans-serif;text-align:center;padding:0 5px}" +
      ".p{position:fixed;" +
      side +
      ":24px;bottom:96px;width:380px;height:min(600px,calc(100vh - 120px));" +
      "border-radius:" +
      t.radius +
      "px;overflow:hidden;box-shadow:0 24px 60px rgba(0,0,0,.25);z-index:2147483000;" +
      "background:" +
      t.background +
      "}" +
      ".p[hidden],.b[hidden]{display:none}.p iframe{width:100%;height:100%;border:0}" +
      "@media (max-width:639px){.p{inset:0;width:auto;height:auto;border-radius:0}}" +
      "@media (prefers-reduced-motion:reduce){.l{transition:none}}"
    );
  }

  function mount(cfg) {
    st.cfg = cfg;
    var host = d.createElement("div");
    host.setAttribute("data-wuala-support", "");
    var root = host.attachShadow({ mode: "closed" });
    var style = d.createElement("style");
    style.textContent = css(cfg.theme);
    var btn = d.createElement("button");
    btn.className = "l";
    btn.type = "button";
    btn.setAttribute("aria-label", cfg.texts.launcher_label);
    btn.setAttribute("aria-expanded", "false");
    btn.innerHTML =
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' +
      (ICONS[cfg.theme.launcher_icon] || ICONS.chat) +
      '"/></svg>';
    var badge = d.createElement("span");
    badge.className = "b";
    badge.hidden = true;
    badge.setAttribute("aria-live", "polite");
    btn.appendChild(badge);
    btn.addEventListener("click", function () {
      show(!st.open);
    });
    var panel = d.createElement("div");
    panel.className = "p";
    panel.hidden = true;
    root.append(style, panel, btn);
    st.launcher = btn;
    st.badge = badge;
    st.panel = panel;
    (d.body || d.documentElement).appendChild(host);
    w.addEventListener("message", onMessage);
    d.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && st.open) show(false);
    });
    var restore = false;
    try {
      restore = localStorage.getItem(storeKey) === "1";
    } catch {
      restore = false;
    }
    if (restore) show(true);
  }

  fetch(base + "/api/v1/widget/" + key + "/config", { credentials: "omit" })
    .then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    })
    .then(mount)
    .catch(function (e) {
      console.warn("[WualaSupport] widget no disponible:", e.message);
    });
})();
