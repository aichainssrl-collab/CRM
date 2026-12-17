/**
 * Test end-to-end del CRM MCP Server.
 * Esegue ogni tool via JSON-RPC e verifica la risposta.
 */

import { spawn } from "child_process";
import { readFileSync } from "fs";

const PASS = "\x1b[32m✓\x1b[0m";
const FAIL = "\x1b[31m✗\x1b[0m";
let passed = 0;
let failed = 0;
let id = 0;

function log(status, name, detail = "") {
  if (status === "pass") { passed++; console.log(`  ${PASS} ${name} ${detail}`); }
  else { failed++; console.log(`  ${FAIL} ${name} ${detail}`); }
}

function makeRequest(method, params = {}) {
  id++;
  return { jsonrpc: "2.0", id, method, params };
}

// ── Lancia il server MCP come processo figlio ────────────────────────
const server = spawn("node", ["index.js"], {
  cwd: import.meta.dirname,
  stdio: ["pipe", "pipe", "pipe"],
});

let buffer = "";
const pending = new Map();

server.stdout.on("data", (chunk) => {
  buffer += chunk.toString();
  let idx;
  while ((idx = buffer.indexOf("\n")) !== -1) {
    const line = buffer.slice(0, idx).trim();
    buffer = buffer.slice(idx + 1);
    if (!line) continue;
    try {
      const msg = JSON.parse(line);
      if (msg.id && pending.has(msg.id)) {
        pending.get(msg.id)(msg);
        pending.delete(msg.id);
      }
    } catch { /* ignora output non JSON */ }
  }
});

server.stderr.on("data", (d) => process.stderr.write(d));

function call(method, params = {}) {
  return new Promise((resolve, reject) => {
    const req = makeRequest(method, params);
    pending.set(req.id, resolve);
    server.stdin.write(JSON.stringify(req) + "\n");
    setTimeout(() => { pending.delete(req.id); reject(new Error(`Timeout ${method}`)); }, 10000);
  });
}

function callTool(name, args = {}) {
  return call("tools/call", { name, arguments: args });
}

function parseResult(resp) {
  if (resp.error) return { _rpcError: resp.error };
  const isError = resp.result?.isError === true;
  const text = resp.result?.content?.[0]?.text;
  if (!text) return { _error: "nessun contenuto" };
  try {
    const parsed = JSON.parse(text);
    if (isError) parsed._toolError = true;
    return parsed;
  } catch {
    return { _raw: text, _toolError: isError };
  }
}

function isToolError(data) {
  return data._toolError === true || data._rpcError !== undefined;
}

// ── Test ─────────────────────────────────────────────────────────────

async function run() {
  console.log("\n\x1b[1mCRM MCP Server — Test end-to-end\x1b[0m\n");

  // 1. Initialize
  console.log("\x1b[1m1. Protocollo MCP\x1b[0m");
  const init = await call("initialize", {
    protocolVersion: "2024-11-05",
    capabilities: {},
    clientInfo: { name: "mcp-test", version: "1.0" },
  });
  if (init.result?.serverInfo?.name === "crm-aichain") log("pass", "initialize", `server=${init.result.serverInfo.name} v${init.result.serverInfo.version}`);
  else log("fail", "initialize", JSON.stringify(init));

  // Notifica initialized
  server.stdin.write(JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) + "\n");

  // 2. Tools list
  console.log("\x1b[1m2. Catalogo tool\x1b[0m");
  const toolsResp = await call("tools/list");
  const tools = toolsResp.result?.tools || [];
  const expected = [
    "list_leads","get_lead","create_lead","update_lead","delete_lead",
    "list_deals","get_deal","create_deal","update_deal","delete_deal",
    "list_tasks","get_task","create_task","update_task","complete_task","delete_task",
    "list_activities","create_activity","list_users","crm_search","crm_stats",
  ];
  const missing = expected.filter((t) => !tools.find((x) => x.name === t));
  if (missing.length === 0) log("pass", "tools/list", `${tools.length} tool trovati`);
  else log("fail", "tools/list", `mancanti: ${missing.join(", ")}`);

  // 3. crm_stats (partenza)
  console.log("\x1b[1m3. Statistiche iniziali\x1b[0m");
  const stats0 = parseResult(await callTool("crm_stats"));
  if (stats0.totalLeads !== undefined) log("pass", "crm_stats", `leads=${stats0.totalLeads} deals=${stats0.totalDeals} tasks=${stats0.totalTasks}`);
  else log("fail", "crm_stats", JSON.stringify(stats0));

  // 4. list_leads
  console.log("\x1b[1m4. Leads\x1b[0m");
  const leads = parseResult(await callTool("list_leads", { limit: 5 }));
  if (leads.leads !== undefined) log("pass", "list_leads", `${leads.total} lead totali, ${leads.leads.length} restituiti`);
  else log("fail", "list_leads", JSON.stringify(leads).slice(0, 100));

  // 5. create_lead
  const testEmail = `mcp-test-${Date.now()}@test.it`;
  const newLead = parseResult(await callTool("create_lead", {
    firstName: "MCP",
    lastName: "Test",
    email: testEmail,
    companyName: "TestCorp",
    status: "new",
    leadScore: 75,
    tags: ["mcp-test"],
    notes: "Creato dal test MCP",
  }));
  if (newLead.created && newLead.lead?.id) log("pass", "create_lead", `id=${newLead.lead.id}`);
  else log("fail", "create_lead", JSON.stringify(newLead).slice(0, 100));
  const leadId = newLead.lead?.id;

  // 6. get_lead
  if (leadId) {
    const got = parseResult(await callTool("get_lead", { id: leadId }));
    if (got.id === leadId && got.email === testEmail) log("pass", "get_lead", `email=${got.email}`);
    else log("fail", "get_lead", JSON.stringify(got).slice(0, 100));
  }

  // 7. update_lead
  if (leadId) {
    const upd = parseResult(await callTool("update_lead", { id: leadId, status: "qualified", leadScore: 90 }));
    if (upd.updated && upd.lead?.status === "qualified") log("pass", "update_lead", `status=${upd.lead.status} score=${upd.lead.leadScore}`);
    else log("fail", "update_lead", JSON.stringify(upd).slice(0, 100));
  }

  // 8. create_lead duplicato
  const dup = parseResult(await callTool("create_lead", {
    firstName: "Dup", lastName: "Test", email: testEmail,
  }));
  if (isToolError(dup)) log("pass", "create_lead duplicato", "rifiutato correttamente");
  else log("fail", "create_lead duplicato", "avrebbe dovuto fallire");

  // 9. create_deal
  console.log("\x1b[1m5. Deals\x1b[0m");
  const newDeal = parseResult(await callTool("create_deal", {
    title: "Deal MCP Test",
    leadId: leadId,
    value: 15000,
    stage: "proposal",
    probability: 60,
  }));
  if (newDeal.created && newDeal.deal?.id) log("pass", "create_deal", `id=${newDeal.deal.id} val=${newDeal.deal.value}€`);
  else log("fail", "create_deal", JSON.stringify(newDeal).slice(0, 100));
  const dealId = newDeal.deal?.id;

  // 10. list_deals + update
  const deals = parseResult(await callTool("list_deals", { stage: "proposal" }));
  if (deals.deals !== undefined) log("pass", "list_deals", `${deals.total} deal in fase proposal`);
  else log("fail", "list_deals", JSON.stringify(deals).slice(0, 100));

  if (dealId) {
    const updDeal = parseResult(await callTool("update_deal", { id: dealId, stage: "negotiation", probability: 80 }));
    if (updDeal.updated && updDeal.deal?.stage === "negotiation") log("pass", "update_deal", `stage=${updDeal.deal.stage}`);
    else log("fail", "update_deal", JSON.stringify(updDeal).slice(0, 100));
  }

  // 11. create_task
  console.log("\x1b[1m6. Tasks\x1b[0m");
  const newTask = parseResult(await callTool("create_task", {
    title: "Task MCP Test",
    description: "Verifica task dal test",
    leadId: leadId,
    dueDate: "2026-12-20T10:00:00Z",
    priority: "high",
    type: "follow_up",
  }));
  if (newTask.created && newTask.task?.id) log("pass", "create_task", `id=${newTask.task.id}`);
  else log("fail", "create_task", JSON.stringify(newTask).slice(0, 100));
  const taskId = newTask.task?.id;

  // 12. list_tasks
  const tasks = parseResult(await callTool("list_tasks", { status: "open", priority: "high" }));
  if (tasks.tasks !== undefined) log("pass", "list_tasks", `${tasks.total} task aperti alta priorità`);
  else log("fail", "list_tasks", JSON.stringify(tasks).slice(0, 100));

  // 13. complete_task
  if (taskId) {
    const done = parseResult(await callTool("complete_task", { id: taskId }));
    if (done.completed && done.task?.status === "completed") log("pass", "complete_task", `status=${done.task.status}`);
    else log("fail", "complete_task", JSON.stringify(done).slice(0, 100));
  }

  // 14. create_activity
  console.log("\x1b[1m7. Attività\x1b[0m");
  if (leadId) {
    const act = parseResult(await callTool("create_activity", {
      leadId: leadId,
      type: "call",
      title: "Telefonata di test MCP",
      body: "Chiamata effettuata durante il test automatizzato",
    }));
    if (act.created && act.activity?.id) log("pass", "create_activity", `id=${act.activity.id}`);
    else log("fail", "create_activity", JSON.stringify(act).slice(0, 100));

    const acts = parseResult(await callTool("list_activities", { leadId: leadId }));
    if (acts.activities !== undefined && acts.activities.length > 0) log("pass", "list_activities", `${acts.activities.length} attività`);
    else log("fail", "list_activities", JSON.stringify(acts).slice(0, 100));
  }

  // 15. crm_search
  console.log("\x1b[1m8. Ricerca e utenti\x1b[0m");
  const search = parseResult(await callTool("crm_search", { query: "MCP" }));
  if (search.leads !== undefined) log("pass", "crm_search", `leads=${search.leads.length} deals=${search.deals.length} tasks=${search.tasks.length}`);
  else log("fail", "crm_search", JSON.stringify(search).slice(0, 100));

  // 16. list_users
  const users = parseResult(await callTool("list_users", {}));
  if (users.users !== undefined && users.users.length > 0) log("pass", "list_users", `${users.users.length} utenti`);
  else log("fail", "list_users", JSON.stringify(users).slice(0, 100));

  // 17. Cleanup — delete lead, deal, task
  console.log("\x1b[1m9. Cleanup (soft delete)\x1b[0m");
  if (leadId) {
    const dl = parseResult(await callTool("delete_lead", { id: leadId }));
    if (dl.deleted) log("pass", "delete_lead", `id=${leadId}`);
    else log("fail", "delete_lead", JSON.stringify(dl).slice(0, 100));
  }
  if (dealId) {
    const dd = parseResult(await callTool("delete_deal", { id: dealId }));
    if (dd.deleted) log("pass", "delete_deal", `id=${dealId}`);
    else log("fail", "delete_deal", JSON.stringify(dd).slice(0, 100));
  }
  if (taskId) {
    const dt = parseResult(await callTool("delete_task", { id: taskId }));
    if (dt.deleted) log("pass", "delete_task", `id=${taskId}`);
    else log("fail", "delete_task", JSON.stringify(dt).slice(0, 100));
  }

  // 18. Verifica che il lead cancellato non sia più visibile
  if (leadId) {
    const gone = parseResult(await callTool("get_lead", { id: leadId }));
    if (isToolError(gone)) log("pass", "get_lead dopo delete", "non trovato (corretto)");
    else log("fail", "get_lead dopo delete", "dovrebbe essere non trovato");
  }

  // Riepilogo
  console.log(`\n\x1b[1mRisultato: ${passed} passati, ${failed} falliti\x1b[0m\n`);
  server.kill();
  process.exit(failed > 0 ? 1 : 0);
}

run().catch((err) => {
  console.error("Errore test:", err);
  server.kill();
  process.exit(1);
});
