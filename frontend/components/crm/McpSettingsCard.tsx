"use client";

import { useState, useEffect } from "react";
import { useTranslations } from "next-intl";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { CheckCircle2, Copy, Loader2, Server, Wrench } from "lucide-react";
import { toast } from "sonner";

const MCP_TOOLS = [
  { name: "list_leads", desc: "Elenca i lead con filtri" },
  { name: "get_lead", desc: "Dettaglio lead + attività" },
  { name: "create_lead", desc: "Crea un nuovo lead" },
  { name: "update_lead", desc: "Aggiorna un lead" },
  { name: "delete_lead", desc: "Cancellazione logica lead" },
  { name: "list_deals", desc: "Elenca i deal" },
  { name: "get_deal", desc: "Dettaglio deal" },
  { name: "create_deal", desc: "Crea un nuovo deal" },
  { name: "update_deal", desc: "Aggiorna un deal" },
  { name: "delete_deal", desc: "Cancellazione logica deal" },
  { name: "list_tasks", desc: "Elenca i task" },
  { name: "get_task", desc: "Dettaglio task" },
  { name: "create_task", desc: "Crea un nuovo task" },
  { name: "update_task", desc: "Aggiorna un task" },
  { name: "complete_task", desc: "Segna task come completato" },
  { name: "delete_task", desc: "Cancellazione logica task" },
  { name: "list_activities", desc: "Attività di un lead" },
  { name: "create_activity", desc: "Aggiungi attività a un lead" },
  { name: "list_users", desc: "Utenti del team CRM" },
  { name: "crm_search", desc: "Ricerca globale CRM" },
  { name: "crm_stats", desc: "Statistiche aggregate" },
];

export function McpSettingsCard() {
  const t = useTranslations("settings.mcp");
  const [checking, setChecking] = useState(false);
  const [online, setOnline] = useState<boolean | null>(null);

  async function checkConnection() {
    setChecking(true);
    try {
      const res = await fetch("/api/health", { signal: AbortSignal.timeout(3000) });
      setOnline(res.ok);
    } catch {
      setOnline(false);
    } finally {
      setChecking(false);
    }
  }

  useEffect(() => {
    checkConnection();
  }, []);

  function copyConfig() {
    const config = `{
  "mcpServers": {
    "crm-aichain": {
      "command": "node",
      "args": ["C:/Users/fredh/projects/CRM/mcp-server/index.js"],
      "env": {
        "MONGODB_URI": "mongodb://localhost:27017",
        "MONGODB_DB_NAME": "crm-aichain-db"
      }
    }
  }
}`;
    navigator.clipboard.writeText(config);
    toast.success(t("copied"));
  }

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-2">
          <Server className="h-5 w-5 text-primary" />
          <CardTitle>{t("title")}</CardTitle>
        </div>
        <CardDescription>{t("subtitle")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Stato connessione */}
        <div className="flex items-center justify-between rounded-lg border px-4 py-3">
          <div className="flex items-center gap-3">
            <div className={`h-2.5 w-2.5 rounded-full ${online ? "bg-success" : online === false ? "bg-destructive" : "bg-warning"}`} />
            <div>
              <p className="text-sm font-medium">crm-aichain</p>
              <p className="text-xs text-muted-foreground">
                MCP Server v2.0.0 · {MCP_TOOLS.length} tool
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Badge variant={online ? "secondary" : "destructive"}>
              {checking ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : online ? (
                t("connected")
              ) : (
                t("disconnected")
              )}
            </Badge>
            <Button variant="outline" size="sm" onClick={checkConnection} disabled={checking}>
              {t("refresh")}
            </Button>
          </div>
        </div>

        {/* Configurazione */}
        <div className="rounded-lg border">
          <div className="flex items-center justify-between px-4 py-2.5 border-b">
            <p className="text-sm font-medium">{t("configTitle")}</p>
            <Button variant="ghost" size="sm" onClick={copyConfig}>
              <Copy className="h-3.5 w-3.5 mr-1" />
              {t("copyConfig")}
            </Button>
          </div>
          <pre className="px-4 py-3 text-xs text-muted-foreground overflow-x-auto">
{`{
  "mcpServers": {
    "crm-aichain": {
      "command": "node",
      "args": [".../CRM/mcp-server/index.js"],
      "env": { "MONGODB_URI": "mongodb://localhost:27017" }
    }
  }
}`}
          </pre>
        </div>

        <Separator />

        {/* Tool disponibili */}
        <div>
          <div className="flex items-center gap-2 mb-3">
            <Wrench className="h-4 w-4 text-muted-foreground" />
            <p className="text-sm font-medium">{t("toolsTitle")}</p>
          </div>
          <div className="grid gap-1.5 sm:grid-cols-2">
            {MCP_TOOLS.map((tool) => (
              <div
                key={tool.name}
                className="flex items-center gap-2 rounded-md border px-3 py-1.5 text-xs"
              >
                <CheckCircle2 className="h-3 w-3 text-success shrink-0" />
                <span className="font-mono font-medium">{tool.name}</span>
                <span className="text-muted-foreground truncate">{tool.desc}</span>
              </div>
            ))}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
