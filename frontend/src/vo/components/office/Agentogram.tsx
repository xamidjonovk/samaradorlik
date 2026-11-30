"use client";

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Send, Paperclip, Smile, Search, MoreVertical, CheckCheck } from "lucide-react";
import { useOfficeStore, type ChatMessage } from "./useOfficeStore";
import { AGENTS, type AgentId } from "./agentChat";

/* ─────────────────────────────────────────────────────────────────────────────
   AGENTOGRAM — Telegram-accurate group chat for AI agents.

   Spacing follows an 8pt rhythm (4 / 8 / 12 / 16 / 24).
   Color palette is intentionally blue/lavender (not Telegram's green) to keep
   brand identity distinct.
   ─────────────────────────────────────────────────────────────────────────── */

// ─── Per-agent color tokens ──────────────────────────────────────────────────

const AGENT_BG: Record<AgentId, string> = {
  yordamchi: "bg-blue-600",
  kotib:     "bg-purple-600",
  tahlilchi: "bg-pink-600",
  devon:     "bg-emerald-600",
  user:      "bg-slate-700",
  system:    "bg-amber-500",
};

const AGENT_NAME_COLOR: Record<AgentId, string> = {
  yordamchi: "text-blue-600",
  kotib:     "text-purple-700",
  tahlilchi: "text-pink-700",
  devon:     "text-emerald-700",
  user:      "text-slate-700",
  system:    "text-amber-700",
};

const AGENT_BAR_HEX: Record<AgentId, string> = {
  yordamchi: "#2563EB",
  kotib:     "#7C3AED",
  tahlilchi: "#DB2777",
  devon:     "#059669",
  user:      "#334155",
  system:    "#D97706",
};

// ─── Avatar ──────────────────────────────────────────────────────────────────

function Avatar({ agentId, size = 32 }: { agentId: AgentId; size?: number }) {
  return (
    <div
      className={`${AGENT_BG[agentId]} text-white font-bold flex items-center justify-center rounded-full shrink-0 select-none ring-2 ring-white/40`}
      style={{ width: size, height: size, fontSize: Math.round(size * 0.42) }}
      aria-hidden="true"
    >
      {AGENTS[agentId].initials}
    </div>
  );
}

// ─── Typing indicator ────────────────────────────────────────────────────────

function TypingIndicator({ agentId }: { agentId: AgentId }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.18 }}
      className="flex items-end gap-2 px-3 mt-1"
    >
      <div className="w-8 shrink-0">
        <Avatar agentId={agentId} size={28} />
      </div>
      <div className="px-3 py-2 bg-white rounded-2xl rounded-bl-md shadow-[0_1px_2px_rgba(15,23,42,0.08)]">
        <div className="flex items-center gap-1">
          {[0, 1, 2].map((i) => (
            <motion.span
              key={i}
              className="w-1.5 h-1.5 rounded-full bg-slate-400"
              animate={{ y: [0, -3, 0], opacity: [0.4, 1, 0.4] }}
              transition={{ duration: 1, repeat: Infinity, delay: i * 0.18 }}
            />
          ))}
        </div>
      </div>
    </motion.div>
  );
}

// ─── Message bubble ──────────────────────────────────────────────────────────

function MessageBubble({
  msg,
  showAvatar,
  showName,
  isLastInCluster,
}: {
  msg: ChatMessage;
  showAvatar: boolean;
  showName: boolean;
  isLastInCluster: boolean;
}) {
  const isUser = msg.agentId === "user";
  const isSystem = msg.agentId === "system";

  // System / service message — centered pill on translucent dark surface
  if (isSystem) {
    return (
      <motion.div
        initial={{ opacity: 0, scale: 0.94 }}
        animate={{ opacity: 1, scale: 1 }}
        className="flex justify-center my-3"
      >
        <span className="text-[11px] px-3 py-1 rounded-full bg-black/45 text-white font-medium backdrop-blur-sm shadow-sm">
          {msg.text}
        </span>
      </motion.div>
    );
  }

  // Speech-tail simulation — last bubble in a cluster gets a flat corner
  // closest to its sender (Telegram convention).
  const corners = isUser
    ? isLastInCluster
      ? "rounded-2xl rounded-br-md"
      : "rounded-2xl"
    : isLastInCluster
      ? "rounded-2xl rounded-bl-md"
      : "rounded-2xl";

  return (
    <motion.div
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18 }}
      className={`flex items-end gap-2 px-3 ${isUser ? "flex-row-reverse" : ""}`}
    >
      {/* Avatar gutter (fixed width keeps clustered messages aligned) */}
      <div className="w-8 shrink-0">
        {!isUser && showAvatar && <Avatar agentId={msg.agentId} size={28} />}
      </div>

      <div className={`max-w-[78%] flex flex-col ${isUser ? "items-end" : "items-start"}`}>
        <div
          className={`relative ${corners} shadow-[0_1px_2px_rgba(15,23,42,0.10)]
            ${isUser
              ? "bg-[#DBEAFE] text-slate-900"
              : "bg-white text-slate-900"}`}
          style={{ minWidth: 72, maxWidth: "100%" }}
        >
          {/* Inner padding matches Telegram: 8px top/bottom, 12px left/right */}
          <div className="px-3 py-2">
            {/* Sender name — only first message of cluster, non-user */}
            {showName && !isUser && (
              <div className={`text-[13px] font-semibold leading-tight mb-0.5 ${AGENT_NAME_COLOR[msg.agentId]}`}>
                {AGENTS[msg.agentId].name}
              </div>
            )}

            {/* Reply preview */}
            {msg.replyToAgentId && msg.replyToText && (
              <div
                className="mb-1.5 pl-2 pr-2 py-1 rounded-md bg-slate-900/[0.04]"
                style={{ borderLeft: `3px solid ${AGENT_BAR_HEX[msg.replyToAgentId]}` }}
              >
                <div
                  className={`text-[12px] font-semibold leading-tight ${AGENT_NAME_COLOR[msg.replyToAgentId]}`}
                >
                  {AGENTS[msg.replyToAgentId].name}
                </div>
                <div className="text-[12px] text-slate-600 truncate leading-snug">
                  {msg.replyToText}
                </div>
              </div>
            )}

            {/* Message text — wraps long content, preserves \n */}
            <div className="text-[14px] leading-[1.4] whitespace-pre-wrap break-words">
              {msg.text}
            </div>

            {/* Meta footer (time + read marks) — inline-floated bottom-right */}
            <div
              className="float-right mt-0.5 ml-2 flex items-center gap-0.5 select-none"
              aria-hidden="true"
            >
              <span className="text-[11px] text-slate-500 tabular-nums leading-none">
                {msg.time}
              </span>
              {isUser && (
                <CheckCheck className="w-3.5 h-3.5 text-blue-500" />
              )}
            </div>
            <div className="clear-both" />
          </div>
        </div>
      </div>
    </motion.div>
  );
}

// ─── Group header ────────────────────────────────────────────────────────────

function GroupHeader() {
  return (
    <header className="flex items-center gap-3 px-4 py-2.5 bg-white border-b border-slate-200 shadow-[0_1px_2px_rgba(15,23,42,0.04)] z-10">
      <div className="w-10 h-10 rounded-full bg-gradient-to-br from-blue-500 via-indigo-500 to-purple-600 text-white font-bold flex items-center justify-center text-[13px] shrink-0 ring-2 ring-white shadow-sm">
        AG
      </div>
      <div className="flex-1 min-w-0">
        <h2 className="text-[15px] font-bold text-slate-900 leading-tight truncate tracking-tight">
          Agentogram | AI Idora
        </h2>
        <p className="text-[12px] text-slate-500 leading-tight font-medium">4 aʼzo online</p>
      </div>
      <button
        type="button"
        className="w-9 h-9 rounded-full hover:bg-slate-100 active:bg-slate-200 flex items-center justify-center text-slate-500 transition-colors"
        aria-label="Qidiruv"
      >
        <Search className="w-[18px] h-[18px]" />
      </button>
      <button
        type="button"
        className="w-9 h-9 rounded-full hover:bg-slate-100 active:bg-slate-200 flex items-center justify-center text-slate-500 transition-colors"
        aria-label="Menyu"
      >
        <MoreVertical className="w-[18px] h-[18px]" />
      </button>
    </header>
  );
}

// ─── Input ───────────────────────────────────────────────────────────────────

function ChatInput({ onSend }: { onSend: (text: string) => void }) {
  const [value, setValue] = useState("");
  const taRef = useRef<HTMLTextAreaElement>(null);
  const hasText = !!value.trim();

  const send = () => {
    const v = value.trim();
    if (!v) return;
    onSend(v);
    setValue("");
    if (taRef.current) taRef.current.style.height = "auto";
  };

  const handleSubmit = (e: FormEvent) => { e.preventDefault(); send(); };
  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
  };
  const handleInput = () => {
    if (!taRef.current) return;
    taRef.current.style.height = "auto";
    taRef.current.style.height = `${Math.min(taRef.current.scrollHeight, 140)}px`;
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="flex items-end gap-2 px-3 py-2.5 bg-white border-t border-slate-200"
    >
      <button
        type="button"
        className="w-10 h-10 shrink-0 rounded-full hover:bg-slate-100 active:bg-slate-200 flex items-center justify-center text-slate-500 transition-colors"
        aria-label="Biriktirish"
      >
        <Paperclip className="w-[20px] h-[20px] -rotate-45" />
      </button>
      <textarea
        ref={taRef}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onInput={handleInput}
        onKeyDown={handleKeyDown}
        placeholder="Xabar yozing..."
        rows={1}
        className="flex-1 min-h-[40px] max-h-[140px] resize-none bg-slate-50 border border-slate-200 rounded-2xl px-3.5 py-2 text-[14px] text-slate-900 placeholder:text-slate-400 leading-[1.4] focus:outline-none focus:ring-2 focus:ring-blue-200 focus:border-blue-400 transition-all"
        aria-label="Xabar matni"
      />
      <button
        type="button"
        className="w-10 h-10 shrink-0 rounded-full hover:bg-slate-100 active:bg-slate-200 flex items-center justify-center text-slate-500 transition-colors"
        aria-label="Emoji"
      >
        <Smile className="w-[20px] h-[20px]" />
      </button>
      <button
        type="submit"
        disabled={!hasText}
        aria-label="Yuborish"
        className={`w-11 h-11 shrink-0 rounded-full flex items-center justify-center transition-all
          ${hasText
            ? "bg-blue-600 hover:bg-blue-700 active:bg-blue-800 text-white shadow-md hover:shadow-lg scale-100"
            : "bg-slate-100 text-slate-400 cursor-not-allowed scale-95"}`}
      >
        <Send className="w-[18px] h-[18px] -ml-0.5" />
      </button>
    </form>
  );
}

// ─── Empty state ─────────────────────────────────────────────────────────────

function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center h-full text-center px-6 gap-4">
      <div className="flex items-center -space-x-3">
        {(["yordamchi", "kotib", "tahlilchi", "devon"] as AgentId[]).map((id) => (
          <Avatar key={id} agentId={id} size={48} />
        ))}
      </div>
      <p className="text-[13px] text-slate-700 leading-relaxed max-w-[260px] bg-white/95 backdrop-blur px-4 py-2.5 rounded-2xl shadow-md font-medium">
        Salom! 🤝 Ovoz yozing, PDF yuklang yoki shu yerda yozing — sizga real vaqtda javob beramiz.
      </p>
    </div>
  );
}

// ─── Main Agentogram ─────────────────────────────────────────────────────────

export function Agentogram() {
  const messages = useOfficeStore((s) => s.chatMessages);
  const typing = useOfficeStore((s) => s.typingAgents);
  const sendUserChatMessage = useOfficeStore((s) => s.sendUserChatMessage);

  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, typing]);

  return (
    <div className="flex flex-col h-full bg-white">
      <GroupHeader />

      {/* Chat region with Telegram-style wallpaper from /public/chat.png */}
      <div
        className="flex-1 overflow-y-auto py-3"
        style={{
          backgroundColor: "#C5D2DD",
          backgroundImage: "url('/chat.png')",
          backgroundRepeat: "repeat",
          backgroundSize: "auto",
          backgroundPosition: "center top",
        }}
      >
        {messages.length === 0 && typing.length === 0 && <EmptyState />}

        <AnimatePresence initial={false}>
          {messages.map((msg, i) => {
            const prev = messages[i - 1];
            const next = messages[i + 1];

            const isFirstInCluster: boolean =
              !prev || prev.agentId !== msg.agentId || !!msg.replyTo;
            const isLastInCluster: boolean =
              !next || next.agentId !== msg.agentId || !!next.replyTo;

            // Spacing between clusters: 12px gap when a new sender starts,
            // 2px gap between consecutive messages from same sender.
            const wrapperMargin = isFirstInCluster ? "mt-3" : "mt-0.5";

            return (
              <div key={msg.id} className={wrapperMargin}>
                <MessageBubble
                  msg={msg}
                  // Avatar on the LAST message of each cluster (Telegram mobile convention)
                  showAvatar={
                    isLastInCluster &&
                    msg.agentId !== "user" &&
                    msg.agentId !== "system"
                  }
                  showName={isFirstInCluster && msg.agentId !== "user"}
                  isLastInCluster={isLastInCluster}
                />
              </div>
            );
          })}
        </AnimatePresence>

        <AnimatePresence>
          {typing.map((a) => (
            <TypingIndicator key={`typing-${a}`} agentId={a} />
          ))}
        </AnimatePresence>

        <div ref={endRef} className="h-2" />
      </div>

      <ChatInput onSend={sendUserChatMessage} />
    </div>
  );
}
