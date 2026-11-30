// Web Word Selector: the page is word_selector.html unchanged (build.sh copies it); this script,
// loaded before the page's own, answers its fetch("/api/...") calls in the browser:
//   reads  -> the Pyodide worker (worker.js), which calls word_selection/api.py as the server does
//   /api/progress -> the worker's last progress message (the worker is busy during a run)
//   /api/override, /api/save -> IndexedDB (the server appends to .jsonl files) + a file download
//   /api/reddit -> the worker's Markdown, downloaded as a file (the server saves it on disk)
// Saved overrides are merged into every request, as the server merges word_selection_overrides.jsonl.
(function () {
  "use strict";
  var realFetch = window.fetch.bind(window);
  var worker = new Worker("worker.js", { type: "module" });
  var pending = {};
  var nextId = 1;
  var progress = { stage: "", started: 0, running: false };
  var status = { text: "Starting…", ready: false, fatal: "" };

  function banner() {
    var el = document.getElementById("wsWebBanner");
    if (!el) return;
    var s = el.querySelector(".ws-status");
    s.textContent = status.fatal ? "Failed to start: " + status.fatal : status.text;
    s.style.color = status.fatal ? "#a00" : "";
  }

  worker.onmessage = function (e) {
    var m = e.data;
    if (m.type === "reply") {
      var p = pending[m.id];
      delete pending[m.id];
      if (p) p(m);
    } else if (m.type === "progress") {
      progress.stage = m.stage;
    } else if (m.type === "status") {
      status.text = m.text; banner();
    } else if (m.type === "ready") {
      status.ready = true; status.text = "Ready (data built " + (m.manifest.built || "?") + ")"; banner();
    } else if (m.type === "fetches") {
      if (progress.running) progress.stage = progress.stage.replace(/ · \d+ data files$/, "") + " · " + m.n + " data files";
    } else if (m.type === "fatal") {
      status.fatal = m.text; banner();
    }
  };

  function ask(method, path, args) {
    return new Promise(function (resolve) {
      var id = nextId++;
      pending[id] = resolve;
      worker.postMessage({ id: id, method: method, path: path, args: args });
    });
  }

  // -- IndexedDB: overrides and decisions ------------------------------------------------
  var dbPromise = null;
  function db() {
    if (!dbPromise) {
      dbPromise = new Promise(function (resolve, reject) {
        var r = indexedDB.open("word-selector", 1);
        r.onupgradeneeded = function () {
          r.result.createObjectStore("overrides", { autoIncrement: true });
          r.result.createObjectStore("decisions", { autoIncrement: true });
        };
        r.onsuccess = function () { resolve(r.result); };
        r.onerror = function () { reject(r.error); };
      }).catch(function () { return null; });   // private window: nothing is kept
    }
    return dbPromise;
  }
  function addRecord(store, rec) {
    return db().then(function (d) {
      if (!d) return false;
      return new Promise(function (resolve) {
        var t = d.transaction(store, "readwrite");
        t.objectStore(store).add(rec);
        t.oncomplete = function () { resolve(true); };
        t.onerror = function () { resolve(false); };
      });
    });
  }
  function allRecords(store) {
    return db().then(function (d) {
      if (!d) return [];
      return new Promise(function (resolve) {
        var r = d.transaction(store, "readonly").objectStore(store).getAll();
        r.onsuccess = function () { resolve(r.result || []); };
        r.onerror = function () { resolve([]); };
      });
    });
  }
  function savedOverrides() {
    return allRecords("overrides").then(function (rows) {
      var out = {};
      rows.forEach(function (r) { out[r.lang + "\t" + r.word] = r.form; });
      return out;
    });
  }

  function download(name, text, type) {
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: type || "text/markdown" }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }
  function now() { return new Date().toISOString().slice(0, 19); }
  function reply(obj, code) {
    return new Response(JSON.stringify(obj), { status: code || 200, headers: { "Content-Type": "application/json" } });
  }

  var MERGE = { "/api/run": 1, "/api/contrasts": 1, "/api/dossier": 1, "/api/reddit": 1, "/api/check": 1 };

  window.fetch = function (input, init) {
    var url = typeof input === "string" ? input : input.url;
    var u = new URL(url, location.href);
    if (u.origin !== location.origin || u.pathname.indexOf("/api/") < 0) return realFetch(input, init);
    var path = u.pathname.slice(u.pathname.indexOf("/api/"));
    var method = (init && init.method) || "GET";
    var body = init && init.body ? JSON.parse(init.body) : {};
    if (method === "GET") u.searchParams.forEach(function (v, k) { body[k] = v; });

    if (path === "/api/progress") {
      return Promise.resolve(reply({ stage: progress.stage, running: progress.running,
        elapsed: progress.running ? Math.round((Date.now() - progress.started) / 1000) : 0 }));
    }
    if (path === "/api/override") {
      return addRecord("overrides", { lang: body.lang, word: body.word, form: body.form, when: now() })
        .then(function () { return reply({ ok: true }); });
    }
    if (path === "/api/save") {
      var when = now();
      var name = body.form + "_" + when.slice(0, 10) + ".md";
      var rec = { when: when, form: body.form, concept: body.concept, cluster: body.cluster || 0,
                  lexiliasel: body.lexiliasel || "", note: body.note || "", dossier: "downloaded: " + name };
      download(name, body.markdown || "");
      return addRecord("decisions", rec).then(function (ok) {
        return reply({ ok: true, dossier: rec.dossier + (ok ? " (decision kept in this browser)" :
          " (fallback: no browser storage; the decision was not kept)") });
      });
    }
    var merge = MERGE[path] ? savedOverrides() : Promise.resolve(null);
    return merge.then(function (saved) {
      if (saved) body.overrides = Object.assign({}, saved, body.overrides || {});
      var long = path === "/api/run" || path === "/api/contrasts" || path === "/api/dossier";
      if (long) { progress.running = true; progress.started = Date.now(); progress.stage = "Starting"; }
      return ask(method, path, body).then(function (m) {
        if (long) progress.running = false;
        if (path === "/api/reddit" && m.status === 200) {
          var r = JSON.parse(m.body);
          var label = ((body.concept && body.concept.label) || "concept").replace(/[^\w-]+/g, "_").replace(/^_+|_+$/g, "") || "concept";
          var file = label + "_" + now().slice(0, 10) + ".md";
          download(file, r.markdown);
          r.path = "downloaded: " + file;
          return reply(r);
        }
        return new Response(m.body, { status: m.status, headers: { "Content-Type": "application/json" } });
      });
    });
  };

  // decisions and overrides kept in this browser, as the server's .jsonl files
  window.wsExport = function (store) {
    allRecords(store).then(function (rows) {
      download("word_selection_" + store + ".jsonl",
        rows.map(function (r) { return JSON.stringify(r); }).join("\n") + (rows.length ? "\n" : ""),
        "application/x-ndjson");
    });
  };

  document.addEventListener("DOMContentLoaded", function () {
    var el = document.createElement("div");
    el.id = "wsWebBanner";
    el.innerHTML =
      '<b>Browser version</b> · <span class="ws-status"></span>' +
      '<details><summary>What differs from the local Word Selector</summary><ul>' +
      "<li>Field sweep: ja/zh only (fallback: the de/fr gloss tables, 300 and 220 MB, are not shipped to the browser).</li>" +
      "<li>Arabic and Persian vowels: from Wiktionary only (fallback: Camel Morph is not shipped in v1; KaamelDict is GPL and never shipped). Affected words carry the label in their flags.</li>" +
      "<li>Japanese words without a romanization: MeCab IPAdic readings (fallback: cutlet/UniDic cannot run in the browser; 97.7% of LexiliAsel's Japanese etymons give the same Globasa letters).</li>" +
      "<li>Dossier passages: Doxo passages without the copyrighted works the Globasa tools site leaves out.</li>" +
      "<li>Saving: decisions and renderings are kept in this browser (IndexedDB) and dossiers / Reddit posts are downloaded, not written to the repository's files. " +
      '<a href="#" onclick="wsExport(\'decisions\');return false">Export decisions</a> · ' +
      '<a href="#" onclick="wsExport(\'overrides\');return false">Export renderings</a></li>' +
      "<li>Data: Wiktionary (CC BY-SA) shards fetched on demand from Hugging Face; the first run of a concept downloads a few MB.</li>" +
      "</ul></details>";
    el.style.cssText = "font-size:.85rem;padding:.4rem .8rem;background:#fff8e1;border-bottom:1px solid #e0c060";
    document.body.insertBefore(el, document.body.firstChild);
    banner();
  });
})();
