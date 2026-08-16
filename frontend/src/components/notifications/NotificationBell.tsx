"use client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { formatDistanceToNow } from "date-fns";
import { notificationsApi } from "@hokimiyat/shared/api";
import type { Notification } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import { useRouter } from "next/navigation";

export function NotificationBell() {
  const qc = useQueryClient();
  const router = useRouter();

  const { data } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => notificationsApi.list({ page_size: 20 }).then((r) => r.data),
    refetchInterval: 30_000,
  });

  const notifications: Notification[] = data?.items ?? [];
  const unread = notifications.filter((n) => !n.is_read).length;

  const markAll = useMutation({
    mutationFn: () => notificationsApi.markAllRead(),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" className="relative">
          <MSIcon name="notifications" className="h-5 w-5" />
          {unread > 0 && (
            <span className="absolute top-1 right-1 w-4 h-4 bg-destructive text-destructive-foreground text-[10px] font-bold rounded-full flex items-center justify-center">
              {unread > 9 ? "9+" : unread}
            </span>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80 p-0">
        <div className="flex items-center justify-between px-4 py-3 border-b">
          <h3 className="text-sm font-semibold">Bildirishnomalar</h3>
          {unread > 0 && (
            <Button
              variant="ghost"
              size="icon"
              className="h-7 w-7"
              title="Barchasini o'qildi deb belgilash"
              onClick={() => markAll.mutate()}
            >
              <MSIcon name="done_all" className="h-4 w-4" />
            </Button>
          )}
        </div>

        <div className="max-h-80 overflow-y-auto divide-y">
          {notifications.length === 0 ? (
            <p className="text-center text-muted-foreground text-sm py-8">Bildirishnomalar yo'q</p>
          ) : (
            notifications.map((n) => (
              <button
                type="button"
                key={n.id}
                className={cn("block w-full px-4 py-3 text-left", n.is_read ? "opacity-60" : "bg-primary/5", typeof n.data?.url === "string" && "cursor-pointer hover:bg-muted")}
                onClick={async () => {
                  if (!n.is_read) await notificationsApi.markRead(n.id);
                  qc.invalidateQueries({ queryKey: ["notifications"] });
                  if (typeof n.data?.url === "string") router.push(n.data.url);
                }}
              >
                <p className="text-sm font-medium leading-snug">{n.title}</p>
                <p className="text-xs text-muted-foreground mt-0.5 leading-snug">{n.body}</p>
                <p className="text-[10px] text-muted-foreground mt-1">
                  {formatDistanceToNow(new Date(n.created_at), { addSuffix: true })}
                </p>
              </button>
            ))
          )}
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
