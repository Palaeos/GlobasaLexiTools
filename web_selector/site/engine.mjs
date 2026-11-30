// The web Word Selector's engine: Pyodide running word_selection/ on the shard backend.
// Shared by the browser worker (worker.js) and the Node smoke test (test/smoke.mjs); the
// caller supplies how files are fetched:
//   fetchFile(rel)      async -> Uint8Array | null   (startup: manifest, whole files)
//   fetchFileSync(rel)  sync  -> Uint8Array | null   (shards, during a request)
// Synchronous fetches: the pipeline discovers the keys it needs as it goes (a word's entry
// names its etymon, whose descendants name more words ...), so a request cannot list its
// shards up front; the worker answers Python's lookups with synchronous XHR instead
// (allowed in workers), cached by the browser and by an LRU of decoded shards in Python.

export const REPO = "/home/pyodide/repo";

export async function startEngine({ loadPyodide, indexURL, wheels, pyZip, fetchFile, fetchFileSync,
                                    onProgress = () => {}, onStatus = () => {} }) {
  onStatus("Loading Python (Pyodide)");
  // a fixed hash seed: set iteration order then matches CPython's parity runs (PYTHONHASHSEED=0);
  // some contrast orderings still follow it (word_selection/contrasts.py, native too)
  const pyodide = await loadPyodide({ indexURL, env: { PYTHONHASHSEED: "0", HOME: "/home/pyodide" } });
  onStatus("Loading Python packages");
  await pyodide.loadPackage(wheels, { messageCallback: () => {} });
  pyodide.FS.mkdirTree(REPO);
  pyodide.unpackArchive(pyZip, "zip", { extractDir: REPO });
  onStatus("Loading the shard manifest");
  const manifestBytes = await fetchFile("manifest.json");
  if (!manifestBytes) throw new Error("shard manifest not found (web_selector/build_shards.py, shards.json)");
  const manifest = JSON.parse(new TextDecoder().decode(manifestBytes));
  pyodide.runPython(`
import os, sys
os.environ["WS_BACKEND"] = "shards"
os.environ["GLOBASA_FAST"] = "0"
os.chdir(${JSON.stringify(REPO)})
sys.path.insert(0, ${JSON.stringify(REPO)})
import ws_worker
`);
  const ws = pyodide.globals.get("ws_worker");
  onStatus("Loading the word list, Doxo passages and tables");
  const fsFiles = Object.entries(manifest.fs_files || {});
  const got = await Promise.all(fsFiles.map(([, path]) => fetchFile(path)));
  fsFiles.forEach(([rel, path], i) => {
    if (!got[i]) throw new Error(`missing shipped file ${path}`);
    ws.write_fs(rel, got[i]);
  });
  ws.install(fetchFileSync, (stage) => onProgress(String(stage)));
  onStatus("Ready");
  return {
    pyodide, manifest,
    // -> {status, body}; status 0: body names a resource to load before asking again
    handle(method, path, args) {
      const r = ws.handle(method, path, JSON.stringify(args || {})).toJs();
      return { status: r[0], body: r[1] };
    },
    setMecab(parse) { ws.set_mecab(parse); },
    stats() { return JSON.parse(ws.stats()); },
  };
}
