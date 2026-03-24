const $ = (id) => document.getElementById(id);

const els = {
  logFile: $("logFile"),
  lines: $("lines"),
  query: $("query"),
  refresh: $("refresh"),
  auto: $("auto"),
  interval: $("interval"),
  meta: $("meta"),
  status: $("status"),
  tbody: $("tbody"),
};

let timer = null;

function rowClass(text) {
  const u = text.toUpperCase();
  if (u.includes("ERROR")) return "row-error";
  if (u.includes("WARN")) return "row-warn";
  if (u.includes("INFO")) return "row-info";
  return "";
}

function setStatus(msg, isError) {
  els.status.textContent = msg;
  els.status.classList.toggle("error", Boolean(isError));
}

function stopAuto() {
  if (timer) {
    clearInterval(timer);
    timer = null;
  }
}

function startAuto() {
  stopAuto();
  if (!els.auto.checked) return;
  const sec = Math.max(1, Number(els.interval.value) || 3);
  timer = setInterval(() => loadLogs(), sec * 1000);
}

async function loadLogFileList() {
  setStatus("加载文件列表…", false);
  els.logFile.replaceChildren();

  try {
    const res = await fetch("/api/logs/files");
    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      const err = data.error || res.statusText || "请求失败";
      setStatus(err, true);
      els.meta.textContent = data.path ? `路径: ${data.path}` : "";
      return false;
    }

    const files = data.files || [];
    if (files.length === 0) {
      setStatus("logs 目录下没有 .log 文件", true);
      els.meta.textContent = data.dir ? `目录: ${data.dir}` : "";
      return false;
    }

    const frag = document.createDocumentFragment();
    for (const f of files) {
      const opt = document.createElement("option");
      opt.value = f.name;
      opt.textContent = f.name;
      frag.append(opt);
    }
    els.logFile.append(frag);
    setStatus("", false);
    els.meta.textContent = `logs: ${data.dir}`;
    return true;
  } catch (e) {
    setStatus(fetchErrorHint(e), true);
    els.meta.textContent = "";
    return false;
  }
}

function fetchErrorHint(e) {
  const m = e && e.message ? String(e.message) : String(e);
  if (m === "Failed to fetch" || m === "NetworkError when attempting to fetch resource.") {
    return (
      "无法连接后端：请先运行 run.bat 或 py -3 backend/server.py；" +
      "浏览器地址端口须与终端一致（默认 3000）；请用 http://127.0.0.1:端口/ 打开，不要双击本地 HTML（file://）。"
    );
  }
  return m;
}

async function loadLogs() {
  const name = els.logFile.value;
  if (!name) {
    setStatus("请先选择日志文件", true);
    els.tbody.replaceChildren();
    return;
  }

  const lines = Math.max(1, Number(els.lines.value) || 200);
  const q = els.query.value.trim();
  const params = new URLSearchParams({ lines: String(lines), file: name });
  if (q) params.set("q", q);

  setStatus("加载中…", false);
  els.tbody.replaceChildren();

  try {
    const res = await fetch(`/api/logs?${params.toString()}`);
    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      const err = data.error || res.statusText || "请求失败";
      setStatus(err, true);
      els.meta.textContent = "";
      return;
    }

    setStatus("", false);
    const label = data.source || data.path;
    els.meta.textContent = `${label} · 总行数 ${data.totalLines} · 本次返回 ${data.returned}`;

    const frag = document.createDocumentFragment();
    for (const row of data.lines || []) {
      const tr = document.createElement("tr");
      tr.className = rowClass(row.text);
      const tdN = document.createElement("td");
      tdN.className = "col-line";
      tdN.textContent = String(row.n);
      const tdT = document.createElement("td");
      tdT.className = "col-text";
      tdT.textContent = row.text;
      tr.append(tdN, tdT);
      frag.append(tr);
    }
    els.tbody.append(frag);
  } catch (e) {
    setStatus(fetchErrorHint(e), true);
    els.meta.textContent = "";
  }
}

els.logFile.addEventListener("change", () => loadLogs());
els.refresh.addEventListener("click", () => loadLogs());
els.auto.addEventListener("change", () => {
  startAuto();
  if (els.auto.checked) loadLogs();
});
els.interval.addEventListener("change", startAuto);

(async () => {
  const ok = await loadLogFileList();
  if (ok) {
    await loadLogs();
    startAuto();
  }
})();
