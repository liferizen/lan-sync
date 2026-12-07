const $ = (id) => document.getElementById(id);

function esc(s) {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function fmtBytes(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

async function refresh() {
  const d = await fetch("/api/state").then((r) => r.json());
  $("tcpInfo").textContent = `TCP: ${d.lan_ip}:${d.tcp_port}`;
  $("pinInfo").textContent = `PIN: ${d.pin}`;
  $("filesBody").innerHTML = (d.files || []).map((f) => `
    <tr>
      <td><a href="/dl/${encodeURIComponent(f.path)}">${esc(f.path)}</a></td>
      <td>${fmtBytes(f.size)}</td>
      <td>${f.chunks}</td>
      <td>${esc(f.hash)}</td>
    </tr>`).join("") || "<tr><td colspan='4'>пусто</td></tr>";

  $("eventsBody").innerHTML = (d.events || []).map((ev) => `
    <tr>
      <td>${esc(ev.direction)}</td>
      <td>${esc(ev.peer)}</td>
      <td>${ev.files_synced}</td>
      <td>${fmtBytes(ev.bytes_net)}</td>
      <td>${fmtBytes(ev.bytes_reused)}</td>
      <td>${ev.duration_ms} ms</td>
    </tr>`).join("") || "<tr><td colspan='6'>синхронизаций не было</td></tr>";
}

$("uploadBtn").onclick = async () => {
  const files = $("fileInput").files;
  if (!files.length) return;
  $("upStatus").textContent = "загрузка...";
  for (const f of files) {
    await fetch("/api/upload", {
      method: "POST",
      headers: { "X-File-Name": encodeURIComponent(f.name) },
      body: f,
    });
  }
  $("fileInput").value = "";
  $("upStatus").textContent = "готово";
  await refresh();
};

$("refreshBtn").onclick = refresh;
refresh();
setInterval(refresh, 3000);
