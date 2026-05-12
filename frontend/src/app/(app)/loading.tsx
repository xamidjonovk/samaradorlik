import { MSIcon } from "@/components/ui/ms-icon";

export default function AppLoading() {
  return (
    <div className="flex flex-1 items-center justify-center min-h-[calc(100vh-3.5rem)] py-16">
      <div className="flex flex-col items-center gap-3 text-muted-foreground">
        <MSIcon
          name="progress_activity"
          className="h-8 w-8 animate-spin text-primary"
        />
        <span className="text-sm">Yuklanmoqda…</span>
      </div>
    </div>
  );
}
