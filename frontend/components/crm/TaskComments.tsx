"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Loader2, MessageSquare, Send } from "lucide-react";

interface TaskComment {
  text: string;
  userId: string;
  createdAt: string;
}

interface TaskCommentsProps {
  leadId: string;
  taskId: string;
  taskTitle?: string;
}

export function TaskComments({ leadId, taskId, taskTitle }: TaskCommentsProps) {
  const t = useTranslations("taskComments");
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const [isExpanded, setIsExpanded] = useState(false);

  const { data: comments = [], isLoading } = useQuery({
    queryKey: ["task-comments", leadId, taskId],
    queryFn: () =>
      apiFetch(`/api/v1/leads/${leadId}/tasks/${taskId}/comments`) as Promise<TaskComment[]>,
  });

  const addComment = useMutation({
    mutationFn: (body: { text: string }) =>
      apiFetch(`/api/v1/leads/${leadId}/tasks/${taskId}/comments`, {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      setText("");
      queryClient.invalidateQueries({ queryKey: ["task-comments", leadId, taskId] });
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    addComment.mutate({ text: text.trim() });
  };

  return (
    <div className="mt-2">
      <button
        type="button"
        onClick={() => setIsExpanded(!isExpanded)}
        className="flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
      >
        <MessageSquare className="h-3 w-3" />
        {comments.length > 0 ? (
          <span>{t("count", { count: comments.length })}</span>
        ) : (
          <span>{t("add")}</span>
        )}
      </button>

      {isExpanded && (
        <div className="mt-2 space-y-2">
          {/* Lista commenti */}
          {isLoading ? (
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <Loader2 className="h-3 w-3 animate-spin" /> {t("loading")}
            </div>
          ) : comments.length > 0 ? (
            <div className="space-y-1.5">
              {comments.map((c, i) => (
                <div key={i} className="flex items-start gap-2 rounded-md bg-muted/30 px-2.5 py-1.5">
                  <Avatar className="h-5 w-5 shrink-0">
                    <AvatarFallback className="text-[8px]">
                      {c.userId?.charAt(0)?.toUpperCase() || "?"}
                    </AvatarFallback>
                  </Avatar>
                  <div className="min-w-0 flex-1">
                    <p className="text-xs">{c.text}</p>
                    <p className="text-xs text-muted-foreground/60">
                      {c.createdAt ? new Date(c.createdAt).toLocaleString() : ""}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          ) : null}

          {/* Form aggiunta */}
          <form onSubmit={handleSubmit} className="flex items-start gap-2">
            <Textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={t("placeholder")}
              className="min-h-[40px] text-xs"
              rows={1}
            />
            <Button
              type="submit"
              size="sm"
              variant="ghost"
              disabled={!text.trim() || addComment.isPending}
              className="shrink-0 h-8 w-8 p-0"
            >
              {addComment.isPending ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <Send className="h-3 w-3" />
              )}
            </Button>
          </form>
        </div>
      )}
    </div>
  );
}
