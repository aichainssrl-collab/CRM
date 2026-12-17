// Import prospect (lista LinkedIn Freddy + studi legali) in crm-aichain-db.
// Replica lo schema di create_lead (mcp-server/index.js) + default del backend (schemas/lead.py).
// Uso: node import_prospect_2026-12-16.cjs [--apply]   (senza --apply = dry run)
// Annullare: db.leads.deleteMany({ importBatch: "prospect-2026-12-16" })
const path = require("path");
const { MongoClient } = require(path.join(__dirname, "../mcp-server/node_modules/mongodb"));
const fs = require("fs");
const crypto = require("crypto");

const APPLY = process.argv.includes("--apply");
const BATCH = "prospect-2026-12-16";
const DIR = "C:/Users/fredh/projects/marketing/Briefing/prospect/";

function parseCsv(text) {
  text = text.replace(/^\uFEFF/, "");
  const rows = []; let row = []; let f = ""; let q = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (q) {
      if (ch === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; }
      else f += ch;
    } else if (ch === '"') q = true;
    else if (ch === ",") { row.push(f); f = ""; }
    else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && text[i + 1] === "\n") i++;
      row.push(f); f = ""; if (row.some((x) => x.trim() !== "")) rows.push(row); row = [];
    } else f += ch;
  }
  if (f !== "" || row.length) { row.push(f); if (row.some((x) => x.trim() !== "")) rows.push(row); }
  const head = rows.shift().map((h) => h.trim());
  return rows.map((r) => Object.fromEntries(head.map((h, i) => [h, (r[i] ?? "").trim()])));
}

const norm = (s) => (s || "").toString().trim().toLowerCase();
const normUrl = (u) => norm(u).replace(/^https?:\/\/([a-z]{2}\.)?(www\.)?/, "").replace(/\/+$/, "").split("?")[0];
const slug = (s) => norm(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40);

function baseDoc(t) {
  return {
    _id: crypto.randomUUID(),
    phone: null, companySize: null, industry: null, roleSeniority: null,
    utm: null, landingPage: null, referrerUrl: null,
    status: "new", pipelineStage: "new", lostReason: null,
    leadScore: 0, isQualified: false, budgetRange: null, timeline: null,
    painPoints: [], customFields: {}, assignedTo: null,
    ...t,
    importBatch: BATCH,
    deletedAt: null, createdAt: t.createdAt, updatedAt: t.createdAt,
    activityCount: 0, taskCount: 0,
  };
}

(async () => {
  const c = new MongoClient("mongodb://localhost:27017");
  await c.connect();
  const leads = c.db("crm-aichain-db").collection("leads");
  const existing = await leads.find({}).toArray();
  const before = existing.length;
  const seenEmail = new Set(), seenLi = new Set(), seenName = new Set();
  const addKeys = (d) => {
    if (d.email && !d.email.includes("@placeholder.aichain")) seenEmail.add(norm(d.email));
    if (d.linkedinUrl) seenLi.add(normUrl(d.linkedinUrl));
    if (d.lastName || d.firstName) seenName.add([norm(d.firstName), norm(d.lastName), norm(d.companyName)].join("|"));
  };
  existing.forEach(addKeys);
  const isDup = (d) =>
    (d.email && !d.email.includes("@placeholder.aichain") && seenEmail.has(norm(d.email))) ||
    (d.linkedinUrl && seenLi.has(normUrl(d.linkedinUrl))) ||
    ((d.firstName || d.lastName) && seenName.has([norm(d.firstName), norm(d.lastName), norm(d.companyName)].join("|")));

  const now = new Date();
  const toInsert = [];
  const stats = { A: { rows: 0, ins: 0, dup: 0, seg: {} }, B: { rows: 0, ins: 0, dup: 0, seg: {} } };

  // Lista A — LinkedIn
  const A = parseCsv(fs.readFileSync(DIR + "prospect_linkedin_freddy_2026-12-16.csv", "utf8"));
  A.forEach((r, i) => {
    stats.A.rows++;
    const seg = r.segmento || "Altro";
    const d = baseDoc({
      firstName: r.first_name || null,
      lastName: r.last_name || null,
      email: `linkedin-${slug(r.last_name || r.company || "prospect")}-${i + 2}@placeholder.aichain`,
      linkedinUrl: r.linkedin_url || null,
      companyName: r.company || null,
      roleTitle: r.position || null,
      source: "LinkedIn – Freddy List",
      tags: [seg, "prospect-linkedin"],
      notes: `Prospect LinkedIn (lista Freddy 16/12/2026). Segmento: ${seg}. Località: ${r.location || "-"}. Email da trovare.`,
      customFields: { location: r.location || null, segmento: seg },
      createdAt: now,
    });
    if (isDup(d)) { stats.A.dup++; return; }
    addKeys(d); toInsert.push(d); stats.A.ins++; stats.A.seg[seg] = (stats.A.seg[seg] || 0) + 1;
  });

  // Lista B — studi legali
  const B = parseCsv(fs.readFileSync(DIR + "prospect_studi_legali_2026-05-12.csv", "utf8"));
  B.forEach((r, i) => {
    stats.B.rows++;
    const seg = r.tipologia || "Legale";
    const email = norm(r.email);
    const d = baseDoc({
      firstName: "Studio",
      lastName: null,
      email: email || `studio-${slug(r.nome)}-${i + 2}@placeholder.aichain`,
      linkedinUrl: r.linkedin || null,
      companyName: r.nome || null,
      industry: "Studio legale",
      roleTitle: null,
      source: "Lista studi legali (mag 2026)",
      tags: [seg, "prospect-studi-legali"],
      notes: [`Città: ${r.citta || "-"}`, `Sito: ${r.sito || "-"}`, r.note].filter(Boolean).join(". "),
      customFields: { citta: r.citta || null, sito: r.sito || null, segmento: seg },
      createdAt: now,
    });
    if (isDup(d)) { stats.B.dup++; return; }
    addKeys(d); toInsert.push(d); stats.B.ins++; stats.B.seg[seg] = (stats.B.seg[seg] || 0) + 1;
  });

  console.log(JSON.stringify({ apply: APPLY, before, stats, toInsert: toInsert.length, sample: [toInsert[0], toInsert[toInsert.length - 1]] }, null, 2));
  if (APPLY && toInsert.length) {
    const res = await leads.insertMany(toInsert, { ordered: true });
    console.log("inserted", res.insertedCount, "after", await leads.countDocuments({}), "batch", await leads.countDocuments({ importBatch: BATCH }));
  }
  await c.close();
})().catch((e) => { console.error(e); process.exit(1); });
