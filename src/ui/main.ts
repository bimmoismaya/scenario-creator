interface Case { type?: string; priority?: string; desc?: string; steps?: string[]; expected?: string[]; platform?: string; notes?: string }
interface Section { title: string; cases?: Case[] }
interface Finding { category?: string; ref?: string; source?: string; confidence?: string; finding?: string; impact?: string; question?: string; cases?: string }
interface Preview {
  statistic?: { total?: number; type?: Counts; priority?: Counts; platform?: Counts };
  skenario?: Section[]; analisa?: Finding[]; peringatan?: unknown[];
}
type Counts = Record<string, number>;
type Tab = "statistic" | "skenario" | "analisa" | "review" | "cek";
type Mode = "read" | "review" | "check" | "generate";
interface Source { id: string; label: string; note: string; type: string; accept?: string; ph?: string; dir?: boolean }
interface JobStatus { state: string; stage?: string; queue_pos?: number; error?: string; preview?: Preview; mode?: Mode; cek?: string; report?: string; review?: string; hardening?: string; pipeline?: { review?: string; harden?: string } }

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const TABS: [Tab, string][] = [["statistic", "Statistic"], ["skenario", "Skenario"], ["analisa", "Analisa"], ["review", "Review & hardening"], ["cek", "Cek otomatis"]];
let timer: number | undefined;
let preview: Preview = {};
let current: Tab = "statistic";
let cekText = "";
let reviewText = "";
let lastJob = "";
const MODE_BTN: Record<Mode, string> = { read: "Baca FSD", review: "Review FSD", check: "Cek Scenario", generate: "Generate skenario" };

// Semua teks dari spec lewat node teks DOM, bukan markup mentah.
function el(tag: string, props?: Record<string, string> | null, ...kids: unknown[]): HTMLElement {
  const e = document.createElement(tag);
  if (props) for (const k in props) { if (k === "class") e.className = props[k]; else e.setAttribute(k, props[k]); }
  for (const k of kids.flat()) if (k != null) e.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return e;
}
const show = (id: string, on: boolean) => $(id).classList.toggle("hidden", !on);
function showErr(id: string, msg: string) { $(id).textContent = msg; show(id, !!msg); }

// Grup isian berulang: 2 baris awal, bisa tambah dan hapus (minimal 1 baris).
const SOURCES: Source[] = [
  { id: "fsd", label: "Dokumen FSD", note: "(.docx atau .pdf, maks 20 MB; minimal satu)", type: "file", accept: ".docx,.pdf" },
  { id: "swagger_url", label: "Link Swagger / API contract", note: "(opsional)", type: "url", ph: "https://..." },
  { id: "figma_url", label: "Link Figma", note: "(memakai kuota Figma MCP)", type: "url", ph: "https://www.figma.com/design/..." },
  { id: "figma_file", label: "File desain Figma", note: "(gambar apa pun, PDF, ZIP, atau RAR; maks 50 MB per file)", type: "file", accept: "image/*,.pdf,.zip,.rar" },
  { id: "git_path", label: "Folder Git lokal", note: "(opsional; pilih folder repo di server, tanpa upload)", type: "text", dir: true },
];
function sourceGroup(s: Source) {
  const root = $(s.id), rows = el("div");
  const renum = () => [...rows.children].forEach((r, i) => {
    (r.firstElementChild as HTMLInputElement).setAttribute("aria-label", `${s.label} ke-${i + 1}`);
    (r.lastElementChild as HTMLButtonElement).disabled = rows.children.length === 1;
  });
  const add = () => {
    const inp = el("input", { type: s.type, name: s.id });
    if (s.dir) { inp.setAttribute("readonly", ""); inp.setAttribute("placeholder", "Belum dipilih"); }
    if (s.accept) inp.setAttribute("accept", s.accept);
    if (s.ph) inp.setAttribute("placeholder", s.ph);
    const del = el("button", { type: "button", class: "ghost" }, "Hapus");
    del.onclick = () => { del.parentElement!.remove(); renum(); };
    const row = el("div", { class: "src-row" }, inp);
    if (s.dir) {
      const pick = el("button", { type: "button", class: "ghost" }, "Pilih folder");
      pick.onclick = () => pickFolder().then(p => { if (p) (inp as HTMLInputElement).value = p; });
      row.append(pick);
    }
    row.append(del); rows.append(row); renum();
  };
  add(); add();
  const more = el("button", { type: "button", class: "ghost src-add" }, "+ Tambah");
  more.onclick = add;
  root.append(el("div", { class: "lbl" }, s.label + " ", el("small", null, s.note)), rows, more);
}
SOURCES.forEach(sourceGroup);
const inputs = (id: string) => [...$(id).querySelectorAll("input")];
const vals = (id: string) => inputs(id).map(i => i.value.trim()).filter(Boolean);
// Folder Git: dipilih dari daftar folder di server (dibatasi GIT_ROOTS), tidak ada file yang diunggah.
interface Dirs { path: string; parent: string; repo: boolean; dirs: { name: string; path: string; repo: boolean }[] }
function pickFolder(): Promise<string> {
  const dlg = $<HTMLDialogElement>("picker");
  let cur = "", parent = "", seq = 0, res: (p: string) => void = () => {};
  const go = async (path: string) => {
    showErr("pk-err", "");
    const me = ++seq;  // respons lama yang datang terlambat diabaikan
    const r = await fetch("/api/git/dirs?path=" + encodeURIComponent(path)).catch(() => null);
    if (me !== seq) return;
    if (!r) return showErr("pk-err", "Server tidak terjangkau.");
    if (r.status === 401) { dlg.close(); res(""); return showLogin(); }
    const j = await r.json().catch(() => null) as (Dirs & { detail?: string }) | null;
    if (me !== seq) return;
    if (!r.ok || !j) return showErr("pk-err", j?.detail || "Folder tidak bisa dibuka.");
    cur = j.path; parent = j.parent;
    $("pk-path").textContent = cur || "Folder induk yang diizinkan";
    $<HTMLButtonElement>("pk-ok").disabled = !j.repo;
    $<HTMLButtonElement>("pk-up").disabled = !cur;
    const list = $("pk-list"); list.replaceChildren();
    if (!j.dirs.length) list.append(el("li", { class: "hint" }, cur ? "Tidak ada subfolder." : "GIT_ROOTS belum diisi di server."));
    for (const d of j.dirs) {
      const b = el("button", { type: "button" }, (d.repo ? "[git] " : "") + d.name);
      b.onclick = () => go(d.path);
      list.append(el("li", null, b));
    }
  };
  return new Promise(resolve => {
    res = resolve;
    $("pk-up").onclick = () => go(parent);
    $("pk-ok").onclick = () => { dlg.close(); res(cur); };
    $("pk-cancel").onclick = () => { dlg.close(); res(""); };
    dlg.oncancel = () => res("");
    dlg.showModal(); go("");
  });
}
const figmaMode = () => document.querySelector<HTMLInputElement>("input[name=figma_mode]:checked")?.value ?? "url";
function setFigmaMode(m: string) { show("figma_url_box", m === "url"); show("figma_file_box", m === "file"); }
document.querySelectorAll("input[name=figma_mode]").forEach(r => r.addEventListener("change", () => setFigmaMode(figmaMode())));
// Kuota Figma MCP dianggap habis bila Figma pernah menolak (dicatat server). Habis: link dinonaktifkan, arahkan ke upload file.
interface Quota { exhausted: boolean; reset: string }
async function loadQuota() {
  const r = await fetch("/api/figma/quota").catch(() => null);
  if (!r || !r.ok) return;
  const q = await r.json() as Quota, box = $("figma_quota"), link = $<HTMLInputElement>("mode_url");
  const reset = new Date(q.reset + "T00:00").toLocaleDateString("id-ID", { day: "numeric", month: "long", year: "numeric" });
  link.disabled = q.exhausted;
  box.className = "quota " + (q.exhausted ? "bad" : "ok");
  box.textContent = q.exhausted
    ? `Kuota Figma MCP habis: Figma menolak permintaan terakhir. Link Figma tidak bisa dipakai sampai sekitar ${reset}. Gunakan Upload file.`
    : "Link Figma memakai kuota Figma MCP yang terbatas per bulan di akun Figma non-premium. Bila kuota habis, peringatan muncul di sini dan Anda perlu Upload file.";
  show("figma_quota", true);
  if (q.exhausted) { $<HTMLInputElement>("mode_file").checked = true; setFigmaMode("file"); }
}
const filesOf = (id: string) => inputs(id).flatMap(i => [...(i.files ?? [])]);
const fsdFiles = () => filesOf("fsd");

function showLogin() { try { sessionStorage.removeItem("in"); } catch (e) {} show("app", false); show("login", true); }
function showApp() { try { sessionStorage.setItem("in", "1"); } catch (e) {} show("login", false); show("app", true); loadQuota(); loadVersion(); }
let signedIn = false; try { signedIn = sessionStorage.getItem("in") === "1"; } catch (e) {}
signedIn ? showApp() : showLogin();

$("loginForm").addEventListener("submit", async ev => {
  ev.preventDefault(); showErr("loginErr", "");
  const r = await fetch("/api/login", { method: "POST", body: new URLSearchParams({ password: $<HTMLInputElement>("password").value }) }).catch(() => null);
  if (!r) return showErr("loginErr", "Server tidak terjangkau.");
  if (r.ok) { $<HTMLInputElement>("password").value = ""; return showApp(); }
  showErr("loginErr", r.status === 429 ? "Terlalu banyak percobaan salah. Coba lagi 5 menit lagi." : "Password salah.");
});

const field = (id: string) => $<HTMLInputElement>(id);
const modeNow = (): Mode => (document.querySelector("input[name=mode]:checked") as HTMLInputElement | null)?.value as Mode ?? "generate";
function setBusy(b: boolean) { const g = $<HTMLButtonElement>("generate"); g.disabled = b; g.textContent = b ? "Sedang diproses..." : MODE_BTN[modeNow()]; }

// Mode aktif hanya bila inputnya ada: Baca/Review/Generate butuh FSD; Cek Scenario butuh ID job Generate.
function updateModes() {
  const hasFsd = fsdFiles().length > 0, hasJob = /^[0-9a-f]{12}$/.test(field("source_job").value.trim());
  const radios = [...document.querySelectorAll<HTMLInputElement>("input[name=mode]")];
  for (const r of radios) r.disabled = r.value === "check" ? !hasJob : !hasFsd;
  if (!radios.some(r => r.checked && !r.disabled)) {
    const first = radios.find(r => !r.disabled);
    if (first) first.checked = true;
  }
  const m = modeNow();
  document.querySelectorAll(".gen-only").forEach(e => e.classList.toggle("hidden", m !== "generate"));
  document.querySelectorAll(".src-only").forEach(e => e.classList.toggle("hidden", m === "check"));
  document.querySelectorAll(".check-only").forEach(e => e.classList.toggle("hidden", m !== "check"));
  setBusy(false);
}
document.querySelectorAll("input[name=mode]").forEach(r => r.addEventListener("change", updateModes));
$("fsd").addEventListener("change", updateModes);
$("fsd").addEventListener("click", () => setTimeout(updateModes));
field("source_job").addEventListener("input", updateModes);
$("form").addEventListener("submit", async ev => {
  ev.preventDefault(); showErr("formErr", ""); show("errPayload", false);
  const mode = modeNow(), fd = new FormData();
  fd.append("mode", mode);
  if (field("fast").checked) fd.append("fast", "1");
  if (mode === "check") {
    const id = field("source_job").value.trim();
    if (!/^[0-9a-f]{12}$/.test(id)) return showErr("formErr", "Isi ID job Generate (12 karakter) yang akan dicek.");
    fd.append("source_job", id);
    return launch(fd);
  }
  const files = fsdFiles();
  if (mode === "generate" && (!field("dev").value || !field("test").value || !field("title").value.trim())) return showErr("formErr", "Sprint dev, sprint testing, dan judul wajib diisi.");
  if (!files.length) return showErr("formErr", "Pilih minimal satu file FSD (.docx atau .pdf).");
  for (const f of files) {
    if (!/\.(docx|pdf)$/i.test(f.name)) return showErr("formErr", "Ekstensi FSD harus .docx atau .pdf: " + f.name);
    if (f.size > 20 * 1024 * 1024) return showErr("formErr", "File FSD lebih dari 20 MB: " + f.name);
  }
  for (const k of ["dev", "test", "title", "environment", "scope_note", "roles"]) fd.append(k, field(k).value.trim());
  const byLink = figmaMode() === "url", figma: File[] = byLink ? [] : filesOf("figma_file");
  for (const f of figma) if (f.size > 50 * 1024 * 1024) return showErr("formErr", "File Figma lebih dari 50 MB: " + f.name);
  for (const k of byLink ? ["swagger_url", "figma_url", "git_path"] : ["swagger_url", "git_path"]) vals(k).forEach(v => fd.append(k, v));
  figma.forEach(f => fd.append("figma_file", f));
  files.forEach(f => fd.append("fsd", f));
  launch(fd);
});

async function launch(fd: FormData) {
  setBusy(true); show("result", false); show("progress", true);
  $("stage").textContent = "Mengunggah..."; $("queue").textContent = "";
  const r = await fetch("/api/generate", { method: "POST", body: fd }).catch(() => null);
  if (!r) return fail("Server tidak terjangkau.");
  if (r.status === 401) { fail(""); return showLogin(); }
  if (!r.ok) {
    const m: Record<number, string> = { 413: "File lebih dari 20 MB.", 422: "Isian belum lengkap atau jenis file salah." };
    const body = await r.text().catch(() => "");
    let json: { detail?: unknown } | null = null;
    try { json = JSON.parse(body); } catch { }
    const d = r.status === 422 ? json?.detail : null;
    return fail(typeof d === "string" ? d : m[r.status] || "Gagal memulai job (HTTP " + r.status + ").", { http: r.status, body: json ?? body.slice(0, 1000) });
  }
  const { job_id } = await r.json() as { job_id: string };
  startClock(); poll(job_id);
}

// Waktu berjalan terus bertambah agar tahap yang lama tidak terlihat macet.
let tick: number | undefined;
function startClock() {
  const t0 = Date.now(); clearInterval(tick);
  const draw = () => { const s = Math.floor((Date.now() - t0) / 1000); $("elapsed").textContent = `Berjalan ${Math.floor(s / 60)} menit ${s % 60} detik`; };
  draw(); tick = window.setInterval(draw, 1000);
}
function fail(msg: string, payload?: unknown) {
  $("errPayload").querySelector("pre")!.textContent = payload ? JSON.stringify(payload, null, 2) : "";
  show("errPayload", !!payload);
  loadQuota(); clearInterval(tick); clearTimeout(timer); setBusy(false); show("progress", false); showErr("formErr", msg);
}

function poll(id: string) {
  clearTimeout(timer);
  fetch("/api/jobs/" + encodeURIComponent(id)).then(async r => {
    if (r.status === 401) { fail(""); return showLogin(); }
    if (!r.ok) return fail("Status job tidak bisa dibaca (HTTP " + r.status + ").", { http: r.status, job_id: id });
    const j = await r.json() as JobStatus;
    if (j.state === "done") { clearInterval(tick); setBusy(false); show("progress", false); loadQuota(); return render(id, j); }
    if (j.state === "failed") return fail("Job gagal: " + (j.error || "alasan tidak diketahui") + ". Hubungi admin bila berulang.", { job_id: id, ...j });
    $("stage").textContent = j.stage || (j.state === "queued" ? "Menunggu antrian" : "Memproses");
    $("queue").textContent = j.state === "queued" && (j.queue_pos ?? 0) > 0 ? "Antrian: " + j.queue_pos + " job di depan Anda" : "";
    timer = window.setTimeout(() => poll(id), 3000);
  }).catch(() => { timer = window.setTimeout(() => poll(id), 3000); });
}

function render(id: string, j: JobStatus) {
  const mode = j.mode ?? "generate";
  lastJob = id; preview = j.preview || {}; cekText = j.cek || "";
  reviewText = reviewMd(j); current = "statistic";
  const gen = mode === "generate";
  $<HTMLAnchorElement>("download").href = "/api/jobs/" + encodeURIComponent(id) + "/download";
  $("download").firstElementChild!.textContent = gen ? "Unduh Excel" : "Unduh laporan (.md)";
  $("job_id_note").textContent = gen ? "ID job: " + id : "";
  show("job_id_note", gen);
  show("tabs", gen);
  drawWarn(); show("result", true);
  if (gen) { drawTabs(); drawPanel(); } else $("panel").replaceChildren(md(j.report || "Laporan kosong."));
  $("result").scrollIntoView({ behavior: "smooth" });
}

// Markdown seperlunya (judul, daftar, tabel, tebal, kode) lewat node DOM, bukan markup mentah.
function inline(t: string): (string | HTMLElement)[] {
  return t.split(/(\*\*[^*]+\*\*|`[^`]+`)/).filter(Boolean).map(p =>
    p.startsWith("**") && p.endsWith("**") && p.length > 4 ? el("b", null, p.slice(2, -2))
    : p.startsWith("`") && p.endsWith("`") && p.length > 2 ? el("code", null, p.slice(1, -1)) : p);
}
function md(text: string): HTMLElement {
  const out = el("div", { class: "md" }), lines = text.replace(/\r/g, "").split("\n");
  let i = 0;
  while (i < lines.length) {
    const ln = lines[i], t = ln.trim();
    let m: RegExpMatchArray | null;
    if (!t) { i++; continue; }
    if ((m = t.match(/^(#{1,4})\s+(.*)$/))) { out.append(el("h" + Math.min(m[1].length + 1, 4), null, inline(m[2]))); i++; continue; }
    if (t.startsWith("|")) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        const cells = lines[i].trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim());
        if (!cells.every(c => /^:?-{2,}:?$/.test(c))) rows.push(cells);
        i++;
      }
      const [head, ...body] = rows;
      out.append(el("div", { class: "tw" }, el("table", null, el("thead", null, el("tr", null, head.map(c => el("th", null, inline(c))))),
        el("tbody", null, body.map(r => el("tr", null, r.map(c => el("td", null, inline(c)))))))));
      continue;
    }
    if (/^([-*]|\d+\.)\s+/.test(t)) {
      const ordered = /^\d+\./.test(t), items: HTMLElement[] = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) { items.push(el("li", null, inline(lines[i].trim().replace(/^([-*]|\d+\.)\s+/, "")))); i++; }
      out.append(el(ordered ? "ol" : "ul", null, items));
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|\||([-*]|\d+\.)\s)/.test(lines[i].trim())) para.push(lines[i++].trim());
    out.append(el("p", null, inline(para.join(" "))));
  }
  return out;
}
function drawWarn() {
  const w = $("warn"), items = (preview.peringatan || []).filter((x): x is string => typeof x === "string");
  w.replaceChildren(); show("warn", items.length > 0);
  if (items.length) w.append(el("b", null, "Peringatan mutu"), el("ul", null, ...items.map(x => el("li", null, x))));
}
function drawTabs() {
  const t = $("tabs"); t.replaceChildren();
  for (const [k, name] of TABS) {
    const n = k === "statistic" || k === "cek" || k === "review" ? "" : " (" + countOf(k) + ")";
    const b = el("button", { type: "button", role: "tab", "aria-selected": String(k === current) }, name + n);
    b.onclick = () => { current = k; drawTabs(); drawPanel(); };
    t.append(b);
  }
}
const countOf = (k: Tab) => k === "skenario" ? (preview.skenario || []).reduce((a, s) => a + (s.cases || []).length, 0) : k === "analisa" ? (preview.analisa || []).length : 0;
const empty = (msg: string) => el("p", { class: "hint" }, msg);

const panels: Record<Tab, () => HTMLElement> = { statistic, skenario, analisa, review, cek };
function drawPanel() { $("panel").replaceChildren(panels[current]()); }

function statistic() {
  const s = preview.statistic || {};
  const box = (title: string, obj?: Counts) => el("div", { class: "stat" }, el("h3", null, title),
    ...Object.entries(obj || {}).map(([k, v]) => el("div", { class: "row" }, el("span", null, k ?? "-"), el("b", null, v))));
  return el("div", { class: "stats" },
    el("div", { class: "stat" }, el("h3", null, "Total test case"), el("div", { class: "n" }, s.total ?? 0)),
    box("Tipe", s.type), box("Prioritas", s.priority), box("Platform", s.platform));
}
function skenario() {
  const secs = preview.skenario || [];
  if (!secs.length) return empty("Tidak ada skenario.");
  const out = el("div");
  for (const s of secs) {
    out.append(el("div", { class: "sec" }, s.title));
    const rows = (s.cases || []).map((c, i) => {
      const warn = /perlu verifikasi/i.test((c.notes || "") + (c.expected || []).join(" "));
      return el("tr", null,
        el("td", null, i + 1), el("td", null, c.type), el("td", null, c.priority),
        el("td", null, c.desc, warn ? el("div", null, el("span", { class: "tag warn" }, "Perlu verifikasi")) : null),
        el("td", null, el("ol", null, (c.steps || []).map(x => el("li", null, x)))),
        el("td", null, el("ol", null, (c.expected || []).map(x => el("li", null, x)))),
        el("td", null, c.platform), el("td", null, c.notes));
    });
    out.append(el("div", { class: "tw" }, el("table", null,
      el("thead", null, el("tr", null, ["No", "Tipe", "Prio", "Deskripsi", "Langkah", "Hasil diharapkan", "Platform", "Notes"].map(h => el("th", null, h)))),
      el("tbody", null, rows))));
  }
  return out;
}
function analisa() {
  const a = preview.analisa || [];
  if (!a.length) return empty("Tidak ada temuan analisa.");
  return el("div", null, a.map(x => el("div", { class: "acard" },
    el("div", null, el("span", { class: "tag" }, x.category), " ", el("span", { class: "k" }, [x.ref, x.source, x.confidence && "keyakinan " + x.confidence].filter(Boolean).join(" | "))),
    el("p", null, x.finding),
    x.impact ? el("p", null, el("span", { class: "k" }, "Dampak: "), x.impact) : null,
    x.question ? el("p", null, el("span", { class: "k" }, "Pertanyaan: "), x.question) : null,
    x.cases ? el("p", { class: "k" }, "Case terkait: " + x.cases) : null)));
}
function reviewMd(j: JobStatus): string {
  const p = j.pipeline || {}, notes: string[] = [];
  if (p.review && p.review !== "ok") notes.push("**Review otomatis:** " + p.review + ".");
  if (p.harden && p.harden !== "ok") notes.push("**Hardening:** " + p.harden + ". Excel yang ditampilkan adalah hasil Generate sebelum hardening.");
  return [...notes, j.hardening ? "# Hardening\n\n" + j.hardening : "", j.review ? "# Review\n\n" + j.review : ""].filter(Boolean).join("\n\n");
}
function review() { return md(reviewText || "Review dan hardening tidak tersedia untuk job ini."); }
function cek() { return md(cekText || "Pemeriksaan otomatis tidak tersedia untuk job ini."); }

updateModes();

// Update aplikasi dari Git: cek versi, konfirmasi, tarik perubahan, tunggu server restart, muat ulang.
interface Upd { commit: string; date: string; subject: string; behind: number; changes: string[]; dirty: boolean; busy?: boolean; boot?: string; updated?: boolean; restarting?: boolean; detail?: string }
const updMsg = (m: string) => { $("updateMsg").textContent = m; show("updateMsg", !!m); };
async function loadVersion() {
  const r = await fetch("/api/update").catch(() => null);
  if (!r || !r.ok) return;
  const u = await r.json() as Upd;
  $("version").textContent = `Versi ${u.commit} (${u.date})` + (u.behind ? ` - ${u.behind} update tersedia` : "");
  show("version", true); show("update", u.behind > 0);  // tombol hanya muncul bila ada update baru
}
setInterval(() => { if (!$("app").classList.contains("hidden")) loadVersion(); }, 10 * 60 * 1000);
$("update").addEventListener("click", async () => {
  const b = $<HTMLButtonElement>("update");
  b.disabled = true; updMsg("Memeriksa update...");
  try {
    const r = await fetch("/api/update").catch(() => null);
    if (!r) return updMsg("Server tidak terjangkau.");
    if (r.status === 401) { updMsg(""); return showLogin(); }
    const u = await r.json() as Upd & { detail?: string };
    if (!r.ok) return updMsg("Cek update gagal: " + (u.detail || "HTTP " + r.status));
    if (!u.behind) { show("update", false); return updMsg(`Sudah versi terbaru (${u.commit}, ${u.date}).`); }
    if (u.busy) return updMsg("Ada job berjalan atau antre. Coba lagi setelah selesai.");
    if (!confirm(`${u.behind} perubahan baru:\n- ${u.changes.join("\n- ")}\n\nServer akan restart sebentar. Lanjut update?`)) return updMsg("");
    updMsg("Memperbarui...");
    const p = await fetch("/api/update", { method: "POST" }).catch(() => null);
    if (!p) return updMsg("Server tidak terjangkau.");
    const res = await p.json() as Upd & { detail?: string };
    if (!p.ok) return updMsg("Update gagal: " + (res.detail || "HTTP " + p.status));
    if (!res.updated) return updMsg("Sudah versi terbaru.");
    updMsg("Update terpasang, server restart...");
    for (let i = 0; i < 60; i++) {  // tunggu proses baru (boot berbeda), maksimal sekitar 2 menit
      await new Promise(ok => setTimeout(ok, 2000));
      const s = await fetch("/api/update").catch(() => null);
      if (!s) continue;
      if (s.status === 401) return location.reload();
      if (s.ok && (await s.json() as Upd).boot !== res.boot) return location.reload();
    }
    updMsg("Server belum kembali. Muat ulang halaman beberapa saat lagi; bila tetap gagal, hubungi admin.");
  } finally { b.disabled = false; }
});
