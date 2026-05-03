"use client";
import { useEffect, useRef, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { formatDistanceToNow } from "date-fns";
import { uz } from "date-fns/locale";
import { tasksApi } from "@hokimiyat/shared/api";
import type { TaskComment, TaskCommentList, WsEvent } from "@hokimiyat/shared/types";
import { wsClient } from "@/lib/ws";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 50;

export function CommentThread({
  taskId,
  meId,
}: {
  taskId: string;
  meId: string | null;
}) {
  const qc = useQueryClient();
  const queryKey = ["task", taskId, "comments"] as const;
  const [draft, setDraft] = useState("");
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const listRef = useRef<HTMLDivElement | null>(null);
  const lastSeenIdRef = useRef<string | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: [...queryKey, page],
    queryFn: () =>
      tasksApi
        .listComments(taskId, { page: 1, page_size: PAGE_SIZE * page })
        .then((r) => r.data as TaskCommentList),
  });

  const comments = data?.data ?? [];
  const total = data?.total ?? 0;
  const hasOlder = comments.length < total;

  // projects-2jnn.3: subscribe to per-task WS channel; refetch on remote
  // create so other participants see new comments live. Author's optimistic
  // insert lands first via the mutation success path — invalidation is a
  // no-op churn (server already echoes the same row).
  useEffect(() => {
    wsClient.subscribeTask(taskId);
    const off = wsClient.on("task.comment_created", (e: WsEvent) => {
      const evTaskId = (e.data as { task_id?: string })?.task_id;
      if (evTaskId !== taskId) return;
      qc.invalidateQueries({ queryKey });
    });
    return () => {
      off();
      wsClient.unsubscribeTask(taskId);
    };
    // queryKey is stable per taskId; safe to omit.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [taskId, qc]);

  // Auto-scroll to bottom on initial load and when a new last-comment id
  // appears (own optimistic insert, mutation success, or WS-driven refetch).
  useEffect(() => {
    if (comments.length === 0) return;
    const last = comments[comments.length - 1];
    if (last.id === lastSeenIdRef.current) return;
    lastSeenIdRef.current = last.id;
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [comments]);

  const createMutation = useMutation({
    mutationFn: async (content: string) => {
      const res = await tasksApi.createComment(taskId, content);
      return res.data as TaskComment;
    },
    onMutate: async (content: string) => {
      await qc.cancelQueries({ queryKey });
      const prev = qc.getQueriesData<TaskCommentList>({ queryKey });
      const tempId = `tmp-${Date.now()}`;
      const optimistic: TaskComment = {
        id: tempId,
        task_id: taskId,
        user_id: meId ?? "",
        author: { id: meId ?? "", full_name: "…" },
        content,
        created_at: new Date().toISOString(),
      };
      qc.setQueriesData<TaskCommentList>({ queryKey }, (old) => {
        if (!old) return old;
        return {
          ...old,
          total: old.total + 1,
          data: [...old.data, optimistic],
        };
      });
      return { prev, tempId };
    },
    onError: (err, _content, ctx) => {
      if (ctx?.prev) {
        for (const [k, v] of ctx.prev) qc.setQueryData(k, v);
      }
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Izoh yuborilmadi";
      setSubmitError(detail);
    },
    onSuccess: () => {
      setDraft("");
      setSubmitError(null);
      qc.invalidateQueries({ queryKey });
    },
  });

  function onSubmit() {
    const content = draft.trim();
    if (!content || createMutation.isPending) return;
    setSubmitError(null);
    createMutation.mutate(content);
  }

  return (
    <section className="flex flex-col h-full min-h-0 gap-3">
      <div
        ref={listRef}
        className="flex-1 overflow-y-auto pr-1 space-y-2 min-h-[120px]"
      >
        {hasOlder && (
          <div className="text-center">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setPage((p) => p + 1)}
            >
              Eskilarni ko'rish ({total - comments.length})
            </Button>
          </div>
        )}
        {isLoading && (
          <>
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </>
        )}
        {isError && (
          <p className="text-xs text-destructive">Izohlarni yuklab bo'lmadi.</p>
        )}
        {!isLoading && comments.length === 0 && (
          <p className="text-xs text-muted-foreground text-center py-6">
            Izohlar yo'q. Birinchi bo'lib yozing.
          </p>
        )}
        {comments.map((c) => {
          const isMine = !!meId && c.author.id === meId;
          const isPending = c.id.startsWith("tmp-");
          const initial = (c.author.full_name?.[0] ?? "?").toUpperCase();
          return (
            <div
              key={c.id}
              className={cn(
                "flex items-start gap-2",
                isMine ? "flex-row-reverse" : "",
              )}
            >
              <div
                className={cn(
                  "w-7 h-7 rounded-full text-white text-xs font-semibold flex items-center justify-center shrink-0",
                  isMine ? "bg-primary" : "bg-blue-500",
                )}
                aria-hidden
              >
                {initial}
              </div>
              <div
                className={cn(
                  "rounded-md border px-3 py-2 text-xs space-y-1 max-w-[80%]",
                  isMine ? "bg-primary/10 border-primary/30" : "bg-muted/30",
                  isPending && "opacity-60",
                )}
              >
                <div
                  className={cn(
                    "flex items-center gap-2 text-[11px] text-muted-foreground",
                    isMine ? "flex-row-reverse" : "",
                  )}
                >
                  <span className="font-medium text-foreground truncate">
                    {c.author.full_name}
                  </span>
                  <span title={new Date(c.created_at).toLocaleString("uz-UZ")}>
                    {formatDistanceToNow(new Date(c.created_at), {
                      addSuffix: true,
                      locale: uz,
                    })}
                  </span>
                </div>
                <p className="whitespace-pre-wrap break-words">{c.content}</p>
              </div>
            </div>
          );
        })}
      </div>

      <div className="space-y-2 border-t pt-3">
        <Textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          rows={2}
          placeholder="Izoh yozing…"
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
              e.preventDefault();
              onSubmit();
            }
          }}
          disabled={createMutation.isPending}
        />
        {submitError && (
          <p className="text-xs text-destructive">{submitError}</p>
        )}
        <div className="flex items-center justify-between gap-2">
          <span className="text-[10px] text-muted-foreground">
            Ctrl/⌘ + Enter — yuborish
          </span>
          <Button
            type="button"
            size="sm"
            disabled={!draft.trim() || createMutation.isPending}
            onClick={onSubmit}
          >
            Yuborish
          </Button>
        </div>
      </div>
    </section>
  );
}
