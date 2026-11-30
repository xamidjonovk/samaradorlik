"use client";

import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import { aiCommandCenterApi } from "@hokimiyat/shared/api";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Skeleton } from "@/components/ui/skeleton";
import { MSIcon } from "@/components/ui/ms-icon";

type ForwardedMessage = { action_id: string; case_id: string; case_title: string; text: string; answered: boolean; reply_count: number };

export default function AiCouncilReplyPage() {
  const { actionId } = useParams<{ actionId: string }>();
  const router = useRouter();
  const [answer, setAnswer] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const message = useQuery({
    queryKey: ["ai-forwarded-message", actionId],
    queryFn: () => aiCommandCenterApi.forwardedMessage(actionId).then((response) => response.data as ForwardedMessage),
    enabled: Boolean(actionId),
  });
  const reply = useMutation({
    mutationFn: () => aiCommandCenterApi.replyToForwardedMessage(actionId, answer.trim()),
    onSuccess: () => { setSent(true); setAnswer(""); message.refetch(); },
    onError: (cause) => setError((cause as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? "Javobni yuborib bo‘lmadi"),
  });

  if (message.isLoading) return <main className="mx-auto max-w-2xl p-5"><Skeleton className="h-80 w-full"/></main>;
  if (message.isError || !message.data) return <main className="mx-auto max-w-2xl p-5"><p role="alert" className="rounded-xl border border-destructive/30 p-5 text-destructive">Xabar topilmadi yoki u sizga yo‘naltirilmagan.</p></main>;

  return (
    <main className="mx-auto flex min-h-[calc(100dvh-4rem)] max-w-2xl items-center p-4">
      <section className="w-full overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
        <header className="flex items-center gap-3 border-b border-border bg-muted/45 p-4">
          <span className="flex h-10 w-10 items-center justify-center rounded-full bg-primary text-primary-foreground"><MSIcon name="forum" className="h-5 w-5"/></span>
          <div><p className="font-bold">AI Kengashdan xabar</p><p className="text-xs text-muted-foreground">{message.data.case_title}</p></div>
        </header>
        <div className="space-y-4 bg-muted/20 p-4 sm:p-6">
          <div className="max-w-[88%] rounded-2xl rounded-bl-sm border border-border bg-card px-4 py-3 text-sm leading-6 shadow-sm">{message.data.text}</div>
          {sent || message.data.answered ? <div className="rounded-xl bg-emerald-500/10 p-4 text-sm text-foreground"><b>{message.data.reply_count || 1} ta javob Kengash guruhiga yuborildi.</b> Agentlar javoblarni tahlil qilib, guruhdagi xulosani yangilaydi.</div> : null}
          <div className="ml-auto max-w-[92%] rounded-2xl rounded-br-sm bg-primary/10 p-3">
              <Textarea value={answer} onChange={(event) => setAnswer(event.target.value)} rows={5} placeholder="Javobingizni yozing…" className="border-0 bg-background/80"/>
              {error ? <p role="alert" className="mt-2 text-xs text-destructive">{error}</p> : null}
              <div className="mt-3 flex justify-end"><Button loading={reply.isPending} disabled={!answer.trim()} onClick={() => reply.mutate()}><MSIcon name="send" className="mr-1 h-4 w-4"/>Kengash guruhiga javob berish</Button></div>
          </div>
        </div>
        <footer className="border-t border-border p-3"><Button variant="ghost" onClick={() => router.push("/dashboard")}>Bosh sahifaga qaytish</Button></footer>
      </section>
    </main>
  );
}
