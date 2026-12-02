/* テストプレイ部：言語の切り替え（日本語／English）
   - 文言は日本語で書いたまま。英語のときだけ、画面の文字を辞書で置きかえる
   - 辞書のキーは日本語の文。数字は {n}、人の名前や作品名など変わる所は {x}
   - 人が書いた文（感想・作品説明など）は [data-noi18n] の中に入れて、置きかえない
   - 言語：?lang= → 保存した選択 → ブラウザの言語（ja 以外は英語）
   build.py が、この中の __DICT__ を辞書で置きかえて assets/i18n.js を作る */
(function () {
  "use strict";
  var DICT = __DICT__;
  var KEY = "tpb_lang";
  var lang = "ja";
  try {
    var q = new URLSearchParams(location.search).get("lang");
    if (q === "en" || q === "ja") { localStorage.setItem(KEY, q); lang = q; }
    else {
      var s = localStorage.getItem(KEY);
      if (s === "en" || s === "ja") lang = s;
      else {
        var nl = (navigator.languages && navigator.languages[0]) || navigator.language || "ja";
        lang = /^ja\b/i.test(nl) ? "ja" : "en";
      }
    }
  } catch (e) {
    var nl2 = navigator.language || "ja";
    lang = /^ja\b/i.test(nl2) ? "ja" : "en";
  }

  var JA = /[぀-ヿ㐀-鿿]/;
  var exact = {}, pats = [];
  Object.keys(DICT).forEach(function (k0) {
    var k = k0.replace(/[\s\u3000]+/g, " "); DICT[k] = DICT[k0];
    if (k.indexOf("{x}") >= 0) {
      var src = k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\\\{x\\\}/g, "(.+?)").replace(/\\\{n\\\}/g, "(\\d+(?:\\.\\d+)?)");
      pats.push({ re: new RegExp("^" + src + "$"), en: DICT[k], order: (k.match(/\{[xn]\}/g) || []) });
    } else exact[k] = DICT[k];
  });
  pats.sort(function (a, b) { return b.re.source.length - a.re.source.length });

  function tr(t) {
    if (!t || !JA.test(t)) return null;
    t = t.replace(/[\s\u3000]+/g, " ");
    var nums = [];
    var key = t.replace(/\d+(?:\.\d+)?/g, function (m) { nums.push(m); return "{n}" });
    var en = exact[key];
    if (en != null) { var i = 0; return en.replace(/\{n\}/g, function () { return nums[i++] || "" }) }
    for (var p = 0; p < pats.length; p++) {
      var m = pats[p].re.exec(t);
      if (!m) continue;
      var xs = [], ns = [];
      pats[p].order.forEach(function (o, j) { (o === "{x}" ? xs : ns).push(m[j + 1]) });
      var xi = 0, ni = 0;
      return pats[p].en.replace(/\{x\}|\{n\}/g, function (o) { if (o === "{n}") return ns[ni++] || ""; var x = xs[xi++] || ""; var tx = tr(x); return tx == null ? x : tx });
    }
    return null;
  }
  function T(t) { if (lang !== "en") return t; var r = tr(String(t).trim()); return r == null ? t : r }

  var SKIP = { SCRIPT: 1, STYLE: 1, TEXTAREA: 1, CODE: 1, PRE: 1, NOSCRIPT: 1 };
  var ATTRS = ["placeholder", "title", "aria-label", "alt"];
  function skipEl(el) {
    for (var e = el; e && e.nodeType === 1; e = e.parentNode) {
      if (SKIP[e.tagName] || e.hasAttribute("data-noi18n") || e.isContentEditable) return true;
    }
    return false;
  }
  function doText(n) {
    var v = n.nodeValue; if (!v || !JA.test(v)) return;
    var t = v.trim(); var r = tr(t); if (r == null) { left.push(n); return }
    var lead = v.match(/^\s*/)[0], tail = v.match(/\s*$/)[0];
    n.nodeValue = lead + r + tail;
    done.push(n);
  }
  function doAttrs(el) {
    for (var i = 0; i < ATTRS.length; i++) {
      var a = el.getAttribute(ATTRS[i]); if (!a || !JA.test(a)) continue;
      var r = tr(a.trim()); if (r != null) el.setAttribute(ATTRS[i], r);
    }
    if (el.tagName === "INPUT" && /^(button|submit|reset)$/i.test(el.type) && JA.test(el.value || "")) {
      var r2 = tr(el.value.trim()); if (r2 != null) el.value = r2;
    }
  }
  var done = [], left = [];
  // 日本語は語の間に空白がないので、英語にしたら隣の要素との間に空白を足す（全部置きかえたあとで見る）
  function spacing() {
    var L = done; done = [];
    for (var i = 0; i < L.length; i++) {
      var n = L[i], v = n.nodeValue || "";
      var nx = n.nextSibling, pv = n.previousSibling;
      if (!/\s$/.test(v) && nx && nx.nodeType === 1 && /[A-Za-z0-9,;:)’”]$/.test(v) && /^[A-Za-z0-9(“‘]/.test(nx.textContent || "")) v = v + " ";
      if (!/^\s/.test(v) && pv && pv.nodeType === 1 && /^[A-Za-z0-9(“‘]/.test(v) && /[A-Za-z0-9)’”.,:;!?]$/.test(pv.textContent || "")) v = " " + v;
      if (v !== n.nodeValue) n.nodeValue = v;
    }
  }
  function walk(root) {
    if (!root) return;
    if (root.nodeType === 3) { if (root.parentNode && !skipEl(root.parentNode)) { doText(root); spacing() } return }
    if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
    if (root.nodeType === 1) { if (skipEl(root)) return; doAttrs(root) }
    var tw = document.createTreeWalker(root, 5, {
      acceptNode: function (n) {
        if (n.nodeType === 1) return (SKIP[n.tagName] || n.hasAttribute("data-noi18n") || n.isContentEditable) ? 2 : 1;
        return 1;
      }
    });
    var n, els = [], txt = [];
    while ((n = tw.nextNode())) (n.nodeType === 1 ? els : txt).push(n);
    els.forEach(doAttrs); txt.forEach(doText); spacing();
  }

  window.TPB_LANG = lang;
  window.tpbT = T;
  window.tpbSetLang = function (l) { try { localStorage.setItem(KEY, l) } catch (e) {} var u = new URL(location.href); u.searchParams.delete("lang"); location.replace(u.toString()) };

  // 切り替えボタン（右上の小さいボタン。data-lang-slot があれば、その中に置く）
  function addSwitch() {
    if (document.getElementById("tpbLang")) return;
    var b = document.createElement("button");
    b.id = "tpbLang"; b.type = "button";
    b.setAttribute("data-noi18n", "");
    b.setAttribute("aria-label", lang === "en" ? "日本語に切り替える" : "Switch to English");
    b.textContent = lang === "en" ? "日本語" : "EN";
    b.onclick = function () { window.tpbSetLang(lang === "en" ? "ja" : "en") };
    var slot = document.querySelector("[data-lang-slot]") || document.querySelector("header.bar .bar-r") || document.querySelector("header.bar");
    var feedMe = document.querySelector(".top [data-me]");
    if (slot) { b.className = "i18n-lang i18n-in"; slot.insertBefore(b, slot.firstChild) }
    else if (feedMe) { b.className = "i18n-lang i18n-in i18n-dark"; feedMe.parentNode.insertBefore(b, feedMe) }
    else { b.className = "i18n-lang"; document.body.appendChild(b) }
  }
  var css = ".i18n-lang{all:initial;box-sizing:border-box;position:fixed;top:calc(8px + env(safe-area-inset-top));right:8px;z-index:9000;font:600 12px/1 system-ui,sans-serif;padding:6px 9px;border-radius:999px;border:1px solid rgba(0,0,0,.18);background:rgba(255,253,248,.92);color:#2A241E;cursor:pointer;box-shadow:0 1px 4px rgba(0,0,0,.15)}" +
    ".i18n-lang.i18n-in{position:static;box-shadow:none;margin:0 6px 0 0;flex:none;align-self:center}" +
    ".i18n-lang.i18n-dark{background:rgba(0,0,0,.35);color:#fff;border-color:rgba(255,255,255,.35);font-size:11px;padding:5px 7px}" +
    ".i18n-mt{all:initial;box-sizing:border-box;height:auto;width:auto;position:fixed;left:50%;transform:translateX(-50%);bottom:calc(14px + env(safe-area-inset-bottom));z-index:9000;font:600 13px/1 system-ui,sans-serif;padding:9px 14px;border-radius:999px;border:1px solid rgba(0,0,0,.2);background:#2A241E;color:#FFFDF8;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.25)}" +
    ".i18n-mt.i18n-top{bottom:auto!important;top:calc(64px + env(safe-area-inset-top));font-size:12px;padding:7px 12px;background:rgba(0,0,0,.55);border-color:rgba(255,255,255,.3)}" +
    ".i18n-mt[data-state=busy]{opacity:.8;cursor:progress}.i18n-mt[data-state=err]{opacity:.6;cursor:default}" +
    "html.tpb-wait body{visibility:hidden}";
  var st = document.createElement("style"); st.textContent = css;
  (document.head || document.documentElement).appendChild(st);

  if (lang !== "en") {
    document.addEventListener("DOMContentLoaded", addSwitch);
    return;
  }

  // ---- 英語 ----
  var html = document.documentElement;
  html.lang = "en";
  html.classList.add("tpb-wait");
  var shown = false;
  function show() { if (shown) return; shown = true; html.classList.remove("tpb-wait") }
  setTimeout(show, 1500);

  var oa = window.alert, oc = window.confirm, op = window.prompt;
  window.alert = function (m) { return oa.call(window, T(m)) };
  window.confirm = function (m) { return oc.call(window, T(m)) };
  window.prompt = function (m, d) { return op.call(window, T(m), d) };

  function doTitle() { var r = tr(document.title); if (r != null) document.title = r }
  var queue = [], sched = false;
  function flush() {
    sched = false; var q = queue; queue = [];
    for (var i = 0; i < q.length; i++) walk(q[i]);
    doTitle(); mtSoon();
  }
  var mo = new MutationObserver(function (list) {
    for (var i = 0; i < list.length; i++) {
      var m = list[i];
      if (m.type === "childList") { for (var j = 0; j < m.addedNodes.length; j++) queue.push(m.addedNodes[j]) }
      else if (m.type === "characterData") queue.push(m.target);
      else if (m.type === "attributes") queue.push(m.target);
    }
    if (!sched && queue.length) { sched = true; (window.queueMicrotask || setTimeout)(flush) }
  });
  // ---- 人が書いた文（感想・作品説明など）の翻訳：Chrome に入っている翻訳（Translator API）だけを使う ----
  // 辞書で訳せずに残った日本語を、押したら（2回目からは自動で）端末の中で英訳する。原文に戻すこともできる。
  // Translator API が無いブラウザ（スマホ・Safari など）は、Google 翻訳でページを開く案内にする。
  var MT_KEY = "tpb_mt", mtOn = false, mtBusy = false, translator = null, orig = new Map(), pill = null;
  try { mtOn = localStorage.getItem(MT_KEY) === "1" } catch (e) {}
  var hasTr = typeof self !== "undefined" && "Translator" in self;
  function leftAlive() { left = left.filter(function (n) { return n.isConnected && JA.test(n.nodeValue || "") && !orig.has(n) }); return left.length }
  function setPill(state) {
    if (!pill) {
      pill = document.createElement("button"); pill.type = "button"; pill.id = "tpbMt"; pill.setAttribute("data-noi18n", "");
      pill.className = "i18n-mt" + (document.querySelector(".ftabs") ? " i18n-top" : ""); pill.onclick = onPill; document.body.appendChild(pill);
    }
    pill.dataset.state = state;
    pill.textContent = state === "busy" ? "Translating…" : state === "on" ? "Show original" : state === "err" ? "Translation unavailable" : "🌐 Translate posts";
    pill.title = state === "on" ? "Translated on your device by Chrome" : "Translate Japanese posts and feedback into English";
    pill.hidden = false;
  }
  async function ensureTranslator() {
    if (translator) return translator;
    var a = await self.Translator.availability({ sourceLanguage: "ja", targetLanguage: "en" });
    if (a === "unavailable") throw new Error("unavailable");
    translator = await self.Translator.create({ sourceLanguage: "ja", targetLanguage: "en" });
    return translator;
  }
  // スマホなど：サーバーの翻訳（ためてある訳 → DeepL）。使えなければ Google 翻訳の案内に切りかえる
  var MT_URL = "https://jwrzqaxuvmdbroemenng.supabase.co/functions/v1/translate";
  var MT_PK = "sb_publishable_eEHa90AqCPKyQuo7jjMasA_sGbpPh2u";
  var srvDown = false;
  async function srvTranslate(list) {
    var r = await fetch(MT_URL, { method: "POST", headers: { "Content-Type": "application/json", "apikey": MT_PK }, body: JSON.stringify({ texts: list, target: "en" }) });
    var j = await r.json().catch(function () { return {} });
    if (j.quota || (j.error && j.error !== "too_fast")) srvDown = true;
    return Array.isArray(j.out) ? j.out : [];
  }
  async function mtRunServer() {
    while (leftAlive() && !srvDown) {
      var batch = left.splice(0, 25);
      var vals = batch.map(function (n) { return n.nodeValue });
      var res = await srvTranslate(vals.map(function (v) { return (v || "").trim().slice(0, 1000) }));
      var any = false;
      batch.forEach(function (n, i) {
        var o = res[i]; if (!o || n.nodeValue !== vals[i]) return;
        any = true; orig.set(n, vals[i]);
        n.nodeValue = vals[i].match(/^\s*/)[0] + o + vals[i].match(/\s*$/)[0];
      });
      if (!any) break;
    }
  }
  async function mtRun() {
    if (mtBusy || !leftAlive()) return;
    mtBusy = true; setPill("busy");
    if (!hasTr) {
      try { await mtRunServer() } catch (e) { srvDown = true }
      mtBusy = false;
      if (srvDown && leftAlive()) { mtOn = false; setPill("off"); pill.textContent = "🌐 Translate page (Google)" }
      else setPill(orig.size ? "on" : "off");
      return;
    }
    try {
      var t = await ensureTranslator();
      while (leftAlive()) {
        var batch = left.splice(0, 40);
        await Promise.all(batch.map(async function (n) {
          var v = n.nodeValue; if (!v || !JA.test(v) || orig.has(n)) return;
          try {
            var out = await t.translate(v.trim());
            if (n.nodeValue !== v) return;
            orig.set(n, v);
            n.nodeValue = v.match(/^\s*/)[0] + out + v.match(/\s*$/)[0];
          } catch (e) {}
        }));
      }
      setPill("on");
    } catch (e) { hasTr = false; mtBusy = false; return mtRun() }
    mtBusy = false;
  }
  function mtUndo() {
    orig.forEach(function (v, n) { if (n.isConnected) n.nodeValue = v });
    orig.clear(); mtOn = false; try { localStorage.setItem(MT_KEY, "0") } catch (e) {}
    setPill("off");
  }
  function onPill() {
    if (!hasTr && srvDown) {
      window.open("https://translate.google.com/translate?sl=ja&tl=en&u=" + encodeURIComponent(location.href.split("#")[0]), "_blank", "noopener");
      return;
    }
    if (pill.dataset.state === "on") return mtUndo();
    if (pill.dataset.state === "err") return;
    mtOn = true; try { localStorage.setItem(MT_KEY, "1") } catch (e) {}
    mtRun();
  }
  function mtCheck() {
    if (!leftAlive()) { if (pill && pill.dataset.state !== "on") pill.hidden = true; return }
    if (mtOn && (hasTr || !srvDown)) { mtRun(); return }
    if (!pill || pill.dataset.state !== "on") setPill("off");
    if (!hasTr && srvDown) pill.textContent = "🌐 Translate page (Google)";
  }
  var mtT = 0;
  function mtSoon() { clearTimeout(mtT); mtT = setTimeout(mtCheck, 400) }

  // 英語にしていないページ（規約など）は、上に案内を出す
  function jaOnlyNote() {
    if (!/(privacy|terms|security)\.html$/.test(location.pathname)) return;
    var d = document.createElement("div");
    d.setAttribute("data-noi18n", "");
    d.style.cssText = "background:#FFF4D6;border-bottom:1px solid #E5C77A;color:#2A241E;padding:10px 14px;font:14px/1.5 system-ui,sans-serif;text-align:center";
    var a = document.createElement("a");
    a.href = "https://translate.google.com/translate?sl=ja&tl=en&u=" + encodeURIComponent(location.href.split("?")[0]);
    a.target = "_blank"; a.rel = "noopener"; a.textContent = "Open in Google Translate ↗";
    d.append("This page is only available in Japanese for now. ", a);
    document.body.insertBefore(d, document.body.firstChild);
  }
  function start() {
    walk(document.body); doTitle(); addSwitch(); jaOnlyNote(); show(); mtSoon();
    mo.observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
