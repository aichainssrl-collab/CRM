#!/usr/bin/env node
/**
 * MCP server per AiChain CRM — accesso completo (admin).
 * Espone leads, deals, task, attività e utenti come tool per Claude.
 * Connessione diretta a MongoDB (sviluppo locale, permessi admin).
 */

import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { MongoClient, ObjectId } from "mongodb";
import { z } from "zod";

const MONGODB_URI = process.env.MONGODB_URI || "mongodb://localhost:27017";
const MONGODB_DB = process.env.MONGODB_DB_NAME || "crm-aichain-db";

const client = new MongoClient(MONGODB_URI);
let db;

async function connect() {
  await client.connect();
  db = client.db(MONGODB_DB);
}

function col(name) {
  if (!db) throw new Error("MongoDB non connesso");
  return db.collection(name);
}

function cleanDoc(doc) {
  if (!doc) return null;
  const { _id, deletedAt, ...rest } = doc;
  return { id: String(_id), ...rest };
}

function cleanDocs(docs) {
  return docs.map(cleanDoc);
}

function now() {
  return new Date();
}

// CRM-16: date relative — "+3d", "+7d", "+1w", "+2h", "+30m"
function parseDate(value) {
  if (!value) return null;
  if (value instanceof Date) return value;
  const s = String(value).trim();
  const m = s.match(/^\+(\d+)([mhdw])$/i);
  if (m) {
    const n = parseInt(m[1], 10);
    const unit = m[2].toLowerCase();
    const ms = { m: 60000, h: 3600000, d: 86400000, w: 604800000 }[unit] || 0;
    return new Date(Date.now() + n * ms);
  }
  const d = new Date(s.length === 10 ? s + "T09:00:00Z" : s);
  return isNaN(d) ? null : d;
}

function result(data) {
  return { content: [{ type: "text", text: JSON.stringify(data, null, 2) }] };
}

function notFound(kind, id) {
  return { content: [{ type: "text", text: `${kind} ${id} non trovato.` }], isError: true };
}

// ── Zod schemas ─────────────────────────────────────────────────────

const leadCreate = {
  firstName: z.string().describe("Nome"),
  lastName: z.string().describe("Cognome"),
  email: z.string().email().describe("Email (unica)"),
  phone: z.string().optional().describe("Telefono"),
  companyName: z.string().optional().describe("Nome azienda"),
  companySize: z.string().optional().describe("Dimensione azienda"),
  industry: z.string().optional().describe("Settore"),
  roleTitle: z.string().optional().describe("Ruolo / job title"),
  roleSeniority: z.string().optional().describe("Seniority (junior, mid, senior, c_level)"),
  source: z.string().optional().describe("Origine (es. website, referral, linkedin)"),
  status: z.string().optional().describe("Stato (new, contacted, qualified, proposal, won, lost)"),
  pipelineStage: z.string().optional().describe("Fase pipeline"),
  leadScore: z.number().optional().describe("Punteggio lead (0-100)"),
  isQualified: z.boolean().optional().describe("Se il lead è qualificato"),
  budgetRange: z.string().optional().describe("Range di budget"),
  timeline: z.string().optional().describe("Timeline decisione"),
  painPoints: z.array(z.string()).optional().describe("Pain points"),
  notes: z.string().optional().describe("Note"),
  tags: z.array(z.string()).optional().describe("Tag"),
  assignedTo: z.string().optional().describe("UID utente assegnatario"),
};

const leadUpdate = {
  id: z.string().describe("ID del lead"),
  firstName: z.string().optional(),
  lastName: z.string().optional(),
  email: z.string().email().optional(),
  phone: z.string().optional(),
  companyName: z.string().optional(),
  companySize: z.string().optional(),
  industry: z.string().optional(),
  roleTitle: z.string().optional(),
  roleSeniority: z.string().optional(),
  source: z.string().optional(),
  status: z.string().optional(),
  pipelineStage: z.string().optional(),
  leadScore: z.number().optional(),
  isQualified: z.boolean().optional(),
  budgetRange: z.string().optional(),
  timeline: z.string().optional(),
  painPoints: z.array(z.string()).optional(),
  notes: z.string().optional(),
  tags: z.array(z.string()).optional(),
  assignedTo: z.string().optional(),
  lostReason: z.string().optional(),
};

const dealCreate = {
  title: z.string().describe("Titolo deal"),
  leadId: z.string().optional().describe("ID lead collegato"),
  value: z.number().optional().describe("Valore economico"),
  currency: z.string().optional().describe("Valuta (default EUR)"),
  stage: z.enum(["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"]).optional().describe("Fase = colonna della pipeline (new, contacted, qualified, proposal, negotiation, won, lost). Default new"),
  probability: z.number().min(0).max(100).optional().describe("Probabilità chiusura (%)"),
  expectedClose: z.string().optional().describe("Data chiusura prevista (ISO), campo letto dalla pipeline"),
  assignedTo: z.string().optional().describe("UID utente assegnatario"),
  notes: z.string().optional().describe("Note"),
  tags: z.array(z.string()).optional().describe("Tag"),
};

const dealUpdate = {
  id: z.string().describe("ID del deal"),
  title: z.string().optional(),
  leadId: z.string().optional(),
  value: z.number().optional(),
  currency: z.string().optional(),
  stage: z.enum(["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"]).optional(),
  probability: z.number().min(0).max(100).optional(),
  expectedClose: z.string().optional(),
  assignedTo: z.string().optional(),
  notes: z.string().optional(),
  tags: z.array(z.string()).optional(),
  lostReason: z.string().optional(),
};

const taskCreate = {
  title: z.string().describe("Titolo task"),
  description: z.string().optional().describe("Descrizione"),
  leadId: z.string().optional().describe("ID lead collegato"),
  dealId: z.string().optional().describe("ID deal collegato"),
  dueDate: z.string().optional().describe("Scadenza (ISO)"),
  priority: z.string().optional().describe("Priorità (low, medium, high)"),
  status: z.string().optional().describe("Stato (open, completed, cancelled)"),
  assignedTo: z.string().optional().describe("UID utente assegnatario"),
  type: z.string().optional().describe("Tipo (call, email, meeting, follow_up, generic)"),
};

const taskUpdate = {
  id: z.string().describe("ID del task"),
  title: z.string().optional(),
  description: z.string().optional(),
  leadId: z.string().optional(),
  dealId: z.string().optional(),
  dueDate: z.string().optional(),
  priority: z.string().optional(),
  status: z.string().optional(),
  assignedTo: z.string().optional(),
  type: z.string().optional(),
};

// ── Server ──────────────────────────────────────────────────────────

const server = new McpServer({
  name: "crm-aichain",
  version: "2.0.0",
});

// ── LEADS: CRUD ─────────────────────────────────────────────────────

server.tool(
  "list_leads",
  "Elenca i lead con filtri per stato, ricerca testuale, punteggio e paginazione.",
  {
    status: z.string().optional().describe("Filtra per stato"),
    pipelineStage: z.string().optional().describe("Filtra per fase pipeline"),
    assignedTo: z.string().optional().describe("Filtra per assegnatario (UID)"),
    search: z.string().optional().describe("Ricerca testuale su nome, email, azienda, telefono"),
    score: z.enum(["high", "medium", "low"]).optional().describe("Filtra per fascia punteggio (high≥60, medium 30-59, low<30)"),
    limit: z.number().min(1).max(500).default(20).describe("Numero max risultati"),
    skip: z.number().min(0).default(0).describe("Paginazione: risultati da saltare"),
  },
  async ({ status, pipelineStage, assignedTo, search, score, limit, skip }) => {
    const filter = { deletedAt: null };
    if (status) filter.status = status;
    if (pipelineStage) filter.pipelineStage = pipelineStage;
    if (assignedTo) filter.assignedTo = assignedTo;
    if (score === "high") filter.leadScore = { $gte: 60 };
    else if (score === "medium") filter.leadScore = { $gte: 30, $lt: 60 };
    else if (score === "low") filter.leadScore = { $lt: 30 };
    if (search) {
      const r = { $regex: search, $options: "i" };
      filter.$or = [{ firstName: r }, { lastName: r }, { email: r }, { companyName: r }, { phone: r }, { industry: r }];
    }
    const docs = await col("leads").find(filter).sort({ createdAt: -1 }).skip(skip).limit(limit).toArray();
    const total = await col("leads").countDocuments(filter);
    return result({ total, count: docs.length, skip, leads: cleanDocs(docs) });
  }
);

server.tool(
  "get_lead",
  "Recupera un lead per ID, incluse le attività collegate.",
  { id: z.string().describe("ID del lead") },
  async ({ id }) => {
    const doc = await col("leads").findOne({ _id: id, deletedAt: null });
    if (!doc) return notFound("Lead", id);
    const activities = await col("activities").find({ leadId: id }).sort({ createdAt: -1 }).limit(20).toArray();
    return result({ ...cleanDoc(doc), activities: cleanDocs(activities) });
  }
);

server.tool(
  "create_lead",
  "Crea un nuovo lead. Email deve essere unica.",
  leadCreate,
  async (data) => {
    const existing = await col("leads").findOne({ email: data.email, deletedAt: null });
    if (existing) return { content: [{ type: "text", text: `Esiste già un lead con email ${data.email} (id: ${existing._id}).` }], isError: true };
    const doc = {
      _id: crypto.randomUUID(),
      ...data,
      deletedAt: null,
      createdAt: now(),
      updatedAt: now(),
      activityCount: 0,
      taskCount: 0,
    };
    await col("leads").insertOne(doc);
    return result({ created: true, lead: cleanDoc(doc) });
  }
);

server.tool(
  "update_lead",
  "Aggiorna un lead esistente. Solo i campi forniti vengono modificati.",
  leadUpdate,
  async ({ id, ...fields }) => {
    const update = { ...fields, updatedAt: now() };
    Object.keys(update).forEach((k) => update[k] === undefined && delete update[k]);
    const res = await col("leads").updateOne({ _id: id, deletedAt: null }, { $set: update });
    if (res.matchedCount === 0) return notFound("Lead", id);
    const doc = await col("leads").findOne({ _id: id });
    return result({ updated: true, lead: cleanDoc(doc) });
  }
);

server.tool(
  "delete_lead",
  "Cancellazione logica di un lead (soft delete).",
  { id: z.string().describe("ID del lead") },
  async ({ id }) => {
    const res = await col("leads").updateOne({ _id: id, deletedAt: null }, { $set: { deletedAt: now(), updatedAt: now() } });
    if (res.matchedCount === 0) return notFound("Lead", id);
    return result({ deleted: true, id });
  }
);

// ── DEALS: CRUD ─────────────────────────────────────────────────────

server.tool(
  "list_deals",
  "Elenca i deal con filtri per fase, lead collegato e assegnatario.",
  {
    stage: z.string().optional().describe("Fase (new, contacted, qualified, proposal, won, lost)"),
    leadId: z.string().optional().describe("Filtra per lead collegato"),
    assignedTo: z.string().optional().describe("Filtra per assegnatario"),
    search: z.string().optional().describe("Ricerca testuale sul titolo"),
    limit: z.number().min(1).max(100).default(20).describe("Numero max risultati"),
    skip: z.number().min(0).default(0).describe("Paginazione"),
  },
  async ({ stage, leadId, assignedTo, search, limit, skip }) => {
    const filter = { deletedAt: null };
    if (stage) filter.stage = stage;
    if (leadId) filter.leadId = leadId;
    if (assignedTo) filter.assignedTo = assignedTo;
    if (search) filter.title = { $regex: search, $options: "i" };
    const docs = await col("deals").find(filter).sort({ createdAt: -1 }).skip(skip).limit(limit).toArray();
    const total = await col("deals").countDocuments(filter);
    return result({ total, count: docs.length, skip, deals: cleanDocs(docs) });
  }
);

server.tool(
  "get_deal",
  "Recupera un deal per ID.",
  { id: z.string().describe("ID del deal") },
  async ({ id }) => {
    const doc = await col("deals").findOne({ _id: id, deletedAt: null });
    if (!doc) return notFound("Deal", id);
    return result(cleanDoc(doc));
  }
);

server.tool(
  "create_deal",
  "Crea un nuovo deal.",
  dealCreate,
  async (data) => {
    const doc = {
      _id: crypto.randomUUID(),
      currency: data.currency || "EUR",
      ...data,
      stage: data.stage || "new",
      expectedClose: parseDate(data.expectedClose),
      deletedAt: null,
      createdAt: now(),
      updatedAt: now(),
    };
    await col("deals").insertOne(doc);
    return result({ created: true, deal: cleanDoc(doc) });
  }
);

server.tool(
  "update_deal",
  "Aggiorna un deal esistente.",
  dealUpdate,
  async ({ id, ...fields }) => {
    const update = { ...fields, updatedAt: now() };
    if (update.expectedClose) update.expectedClose = parseDate(update.expectedClose);
    Object.keys(update).forEach((k) => update[k] === undefined && delete update[k]);
    const res = await col("deals").updateOne({ _id: id, deletedAt: null }, { $set: update });
    if (res.matchedCount === 0) return notFound("Deal", id);
    const doc = await col("deals").findOne({ _id: id });
    return result({ updated: true, deal: cleanDoc(doc) });
  }
);

server.tool(
  "delete_deal",
  "Cancellazione logica di un deal (soft delete).",
  { id: z.string().describe("ID del deal") },
  async ({ id }) => {
    const res = await col("deals").updateOne({ _id: id, deletedAt: null }, { $set: { deletedAt: now(), updatedAt: now() } });
    if (res.matchedCount === 0) return notFound("Deal", id);
    return result({ deleted: true, id });
  }
);

// ── TASKS: CRUD ─────────────────────────────────────────────────────

server.tool(
  "list_tasks",
  "Elenca i task con filtri per stato, priorità, scadenza e assegnatario.",
  {
    status: z.string().optional().describe("Stato (open, completed, cancelled)"),
    priority: z.string().optional().describe("Priorità (low, medium, high)"),
    assignedTo: z.string().optional().describe("Filtra per assegnatario"),
    leadId: z.string().optional().describe("Filtra per lead collegato"),
    dueBefore: z.string().optional().describe("Solo task con scadenza prima di questa data (ISO)"),
    limit: z.number().min(1).max(200).default(50).describe("Numero max risultati"),
    skip: z.number().min(0).default(0).describe("Paginazione"),
  },
  async ({ status, priority, assignedTo, leadId, dueBefore, limit, skip }) => {
    const filter = { deletedAt: null };
    if (status) filter.status = status;
    if (priority) filter.priority = priority;
    if (assignedTo) filter.assignedTo = assignedTo;
    if (leadId) filter.leadId = leadId;
    if (dueBefore) filter.dueDate = { $lt: new Date(dueBefore) };
    const docs = await col("tasks").find(filter).sort({ dueDate: 1 }).skip(skip).limit(limit).toArray();
    const total = await col("tasks").countDocuments(filter);
    return result({ total, count: docs.length, skip, tasks: cleanDocs(docs) });
  }
);

server.tool(
  "get_task",
  "Recupera un task per ID.",
  { id: z.string().describe("ID del task") },
  async ({ id }) => {
    const doc = await col("tasks").findOne({ _id: id, deletedAt: null });
    if (!doc) return notFound("Task", id);
    return result(cleanDoc(doc));
  }
);

server.tool(
  "create_task",
  "Crea un nuovo task.",
  taskCreate,
  async (data) => {
    const doc = {
      _id: crypto.randomUUID(),
      status: data.status || "open",
      priority: data.priority || "medium",
      ...data,
      // La pagina /crm/tasks mostra solo i task assegnati all'utente loggato
      // e ordina/filtra per dueDate come data vera, non come stringa.
      assignedTo: data.assignedTo || process.env.CRM_DEFAULT_ASSIGNEE || "fFW6zJBJxCYQ77y0vXskwuFQEIH3",
      createdBy: "claude-mcp",
      dueDate: parseDate(data.dueDate),
      deletedAt: null,
      createdAt: now(),
      updatedAt: now(),
    };
    await col("tasks").insertOne(doc);
    // CRM-27: aggiorna taskCount sul lead collegato
    if (doc.leadId) {
      await col("leads").updateOne({ _id: doc.leadId }, { $inc: { taskCount: 1 }, $set: { updatedAt: now() } });
    }
    return result({ created: true, task: cleanDoc(doc) });
  }
);

server.tool(
  "update_task",
  "Aggiorna un task esistente.",
  taskUpdate,
  async ({ id, ...fields }) => {
    const update = { ...fields, updatedAt: now() };
    Object.keys(update).forEach((k) => update[k] === undefined && delete update[k]);
    if (update.dueDate) update.dueDate = parseDate(update.dueDate);
    const res = await col("tasks").updateOne({ _id: id, deletedAt: null }, { $set: update });
    if (res.matchedCount === 0) return notFound("Task", id);
    const doc = await col("tasks").findOne({ _id: id });
    return result({ updated: true, task: cleanDoc(doc) });
  }
);

server.tool(
  "complete_task",
  "Segna un task come completato.",
  { id: z.string().describe("ID del task") },
  async ({ id }) => {
    const res = await col("tasks").updateOne(
      { _id: id, deletedAt: null },
      { $set: { status: "completed", completedAt: now(), updatedAt: now() } }
    );
    if (res.matchedCount === 0) return notFound("Task", id);
    const doc = await col("tasks").findOne({ _id: id });
    return result({ completed: true, task: cleanDoc(doc) });
  }
);

server.tool(
  "delete_task",
  "Cancellazione logica di un task (soft delete).",
  { id: z.string().describe("ID del task") },
  async ({ id }) => {
    const res = await col("tasks").updateOne({ _id: id, deletedAt: null }, { $set: { deletedAt: now(), updatedAt: now() } });
    if (res.matchedCount === 0) return notFound("Task", id);
    return result({ deleted: true, id });
  }
);

// ── ACTIVITIES ──────────────────────────────────────────────────────

server.tool(
  "list_activities",
  "Elenca le attività (note, chiamate, email, meeting) di un lead.",
  {
    leadId: z.string().describe("ID del lead"),
    type: z.string().optional().describe("Tipo (note, call, email, meeting, stage_changed)"),
    limit: z.number().min(1).max(100).default(20).describe("Numero max risultati"),
  },
  async ({ leadId, type, limit }) => {
    const filter = { leadId };
    if (type) filter.type = type;
    const docs = await col("activities").find(filter).sort({ createdAt: -1 }).limit(limit).toArray();
    return result({ count: docs.length, activities: cleanDocs(docs) });
  }
);

server.tool(
  "create_activity",
  "Aggiungi un'attività a un lead (nota, chiamata, email, meeting).",
  {
    leadId: z.string().describe("ID del lead"),
    type: z.string().describe("Tipo (note, call, email, meeting, stage_changed)"),
    title: z.string().describe("Titolo attività"),
    body: z.string().optional().describe("Contenuto / dettaglio"),
    userId: z.string().optional().describe("UID utente che registra l'attività"),
    metadata: z.record(z.string()).optional().describe("Metadati aggiuntivi"),
  },
  async ({ leadId, type, title, body, userId, metadata }) => {
    const lead = await col("leads").findOne({ _id: leadId, deletedAt: null });
    if (!lead) return notFound("Lead", leadId);
    const doc = {
      _id: crypto.randomUUID(),
      leadId,
      type,
      title,
      body: body || "",
      userId: userId || "system",
      metadata: metadata || {},
      createdAt: now(),
      updatedAt: now(),
    };
    await col("activities").insertOne(doc);
    await col("leads").updateOne({ _id: leadId }, { $inc: { activityCount: 1 }, $set: { lastActivityAt: now(), updatedAt: now() } });
    return result({ created: true, activity: cleanDoc(doc) });
  }
);

// ── USERS ───────────────────────────────────────────────────────────

server.tool(
  "list_users",
  "Elenca gli utenti del team CRM.",
  {
    role: z.string().optional().describe("Filtra per ruolo (admin, sales, readonly)"),
  },
  async ({ role }) => {
    const filter = {};
    if (role) filter.role = role;
    const docs = await col("users").find(filter).toArray();
    return result({ count: docs.length, users: cleanDocs(docs) });
  }
);

// ── SEARCH & STATS ──────────────────────────────────────────────────

server.tool(
  "crm_search",
  "Ricerca globale nel CRM: leads, deals e task in una sola chiamata.",
  {
    query: z.string().describe("Testo da cercare"),
    limit: z.number().min(1).max(50).default(10).describe("Risultati per collezione"),
  },
  async ({ query, limit }) => {
    const r = { $regex: query, $options: "i" };
    const [leads, deals, tasks] = await Promise.all([
      col("leads").find({ deletedAt: null, $or: [{ firstName: r }, { lastName: r }, { email: r }, { companyName: r }, { notes: r }, { tags: r }] }).limit(limit).toArray(),
      col("deals").find({ deletedAt: null, $or: [{ title: r }, { notes: r }, { tags: r }] }).limit(limit).toArray(),
      col("tasks").find({ deletedAt: null, $or: [{ title: r }, { description: r }] }).limit(limit).toArray(),
    ]);
    return result({ query, leads: cleanDocs(leads), deals: cleanDocs(deals), tasks: cleanDocs(tasks) });
  }
);

server.tool(
  "crm_stats",
  "Statistiche aggregate: totali e ripartizioni per stato/fase.",
  {},
  async () => {
    const [leadStats, dealStats, taskStats, totalLeads, totalDeals, totalTasks, pipelineValue] = await Promise.all([
      col("leads").aggregate([{ $match: { deletedAt: null } }, { $group: { _id: "$status", count: { $sum: 1 } } }]).toArray(),
      col("deals").aggregate([{ $match: { deletedAt: null } }, { $group: { _id: "$stage", count: { $sum: 1 }, totalValue: { $sum: "$value" } } }]).toArray(),
      col("tasks").aggregate([{ $match: { deletedAt: null } }, { $group: { _id: "$status", count: { $sum: 1 } } }]).toArray(),
      col("leads").countDocuments({ deletedAt: null }),
      col("deals").countDocuments({ deletedAt: null }),
      col("tasks").countDocuments({ deletedAt: null }),
      col("deals").aggregate([{ $match: { deletedAt: null, stage: { $nin: ["lost"] } } }, { $group: { _id: null, total: { $sum: "$value" } } }]).toArray(),
    ]);
    return result({
      totalLeads,
      totalDeals,
      totalTasks,
      openPipelineValue: pipelineValue[0]?.total || 0,
      leadsByStatus: Object.fromEntries(leadStats.map((s) => [s._id ?? "unknown", s.count])),
      dealsByStage: Object.fromEntries(dealStats.map((s) => [s._id ?? "unknown", { count: s.count, totalValue: s.totalValue || 0 }])),
      tasksByStatus: Object.fromEntries(taskStats.map((s) => [s._id ?? "unknown", s.count])),
    });
  }
);

// ── PRODOTTI (CRM-12) ─────────────────────────────────────────────

server.tool(
  "list_products",
  "Elenca i prodotti del catalogo.",
  {
    search: z.string().optional().describe("Ricerca testuale su nome/descrizione"),
    category: z.string().optional().describe("Filtra per categoria"),
    isActive: z.boolean().optional().describe("Solo prodotti attivi"),
    limit: z.number().min(1).max(100).default(50).describe("Numero max risultati"),
  },
  async ({ search, category, isActive, limit }) => {
    const filter = { deletedAt: null };
    if (category) filter.category = category;
    if (isActive !== undefined) filter.isActive = isActive;
    if (search) {
      const r = { $regex: search, $options: "i" };
      filter.$or = [{ name: r }, { description: r }, { sku: r }];
    }
    const docs = await col("products").find(filter).sort({ name: 1 }).limit(limit).toArray();
    return result({ count: docs.length, products: cleanDocs(docs) });
  }
);

server.tool(
  "get_product",
  "Recupera un prodotto per ID.",
  { id: z.string().describe("ID del prodotto") },
  async ({ id }) => {
    const doc = await col("products").findOne({ _id: id, deletedAt: null });
    if (!doc) return notFound("Prodotto", id);
    return result(cleanDoc(doc));
  }
);

server.tool(
  "create_product",
  "Crea un nuovo prodotto nel catalogo.",
  {
    name: z.string().describe("Nome prodotto"),
    description: z.string().optional().describe("Descrizione"),
    category: z.string().optional().describe("Categoria"),
    price: z.number().optional().describe("Prezzo unitario"),
    currency: z.string().optional().describe("Valuta (default EUR)"),
    billingModel: z.string().optional().describe("one_time, recurring, usage"),
    sku: z.string().optional().describe("Codice SKU"),
  },
  async (data) => {
    const doc = {
      _id: crypto.randomUUID(),
      isActive: true,
      ...data,
      deletedAt: null,
      createdAt: now(),
      updatedAt: now(),
    };
    await col("products").insertOne(doc);
    return result({ created: true, product: cleanDoc(doc) });
  }
);

// ── Avvio ───────────────────────────────────────────────────────────

async function main() {
  await connect();
  const transport = new StdioServerTransport();
  await server.connect(transport);
  console.error(`CRM MCP server (admin) connesso a ${MONGODB_URI}/${MONGODB_DB}`);
}

main().catch((err) => {
  console.error("Errore avvio MCP server:", err);
  process.exit(1);
});
