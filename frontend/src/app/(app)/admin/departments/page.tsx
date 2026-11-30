"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { departmentsApi } from "@hokimiyat/shared/api";
import type {
  Department,
  DepartmentTreeNode,
} from "@hokimiyat/shared/types";

import { useHasPermission } from "@/hooks/use-permissions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";

interface FlatRow {
  node: DepartmentTreeNode;
  depth: number;
  hasChildren: boolean;
}

function flatten(
  nodes: DepartmentTreeNode[],
  expanded: Set<string>,
  depth = 0,
): FlatRow[] {
  const out: FlatRow[] = [];
  for (const n of nodes) {
    const hasChildren = (n.children?.length ?? 0) > 0;
    out.push({ node: n, depth, hasChildren });
    if (hasChildren && expanded.has(n.id)) {
      out.push(...flatten(n.children, expanded, depth + 1));
    }
  }
  return out;
}

function descendantIds(node: DepartmentTreeNode, acc: Set<string>) {
  acc.add(node.id);
  for (const c of node.children ?? []) descendantIds(c, acc);
}

function findNode(
  nodes: DepartmentTreeNode[],
  id: string,
): DepartmentTreeNode | null {
  for (const n of nodes) {
    if (n.id === id) return n;
    const sub = findNode(n.children ?? [], id);
    if (sub) return sub;
  }
  return null;
}

function flattenAll(
  nodes: DepartmentTreeNode[],
  depth = 0,
): Array<{ id: string; name: string; depth: number }> {
  const out: Array<{ id: string; name: string; depth: number }> = [];
  for (const n of nodes) {
    out.push({ id: n.id, name: n.name, depth });
    out.push(...flattenAll(n.children ?? [], depth + 1));
  }
  return out;
}

export default function AdminDepartmentsPage() {
  const isAdmin = useHasPermission("admin:departments");

  const qc = useQueryClient();
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [createOpen, setCreateOpen] = useState(false);
  const [createParentId, setCreateParentId] = useState<string | null>(null);
  const [editTarget, setEditTarget] = useState<DepartmentTreeNode | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DepartmentTreeNode | null>(
    null,
  );

  const { data: tree, isLoading } = useQuery({
    queryKey: ["departments", "tree"],
    queryFn: () =>
      departmentsApi.tree().then((r) => r.data as DepartmentTreeNode[]),
  });

  const rows = useMemo(
    () => (tree ? flatten(tree, expanded) : []),
    [tree, expanded],
  );

  const toggleExpand = (id: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const refetch = () =>
    qc.invalidateQueries({ queryKey: ["departments"] });

  if (!isAdmin) {
    return (
      <div className="p-6">
        <p className="text-sm text-muted-foreground">
          Faqat super admin uchun.
        </p>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 max-w-5xl">
      <div className="flex items-center gap-2 flex-wrap">
        <Link href="/admin">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1 min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold">Bo&apos;limlar</h1>
          <p className="text-xs text-muted-foreground">
            Bo&apos;lim va ichki bo&apos;limlar (sub-departments) ierarxiyasini
            boshqarish
          </p>
        </div>
        <Button
          onClick={() => {
            setCreateParentId(null);
            setCreateOpen(true);
          }}
        >
          <MSIcon name="add" className="h-4 w-4 mr-1" />
          Yangi bo&apos;lim
        </Button>
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <Card className="p-8 text-center">
          <MSIcon name="business" className="h-8 w-8 mx-auto text-muted-foreground mb-2" />
          <p className="text-sm text-muted-foreground mb-3">
            Hali bo&apos;lim yaratilmagan
          </p>
          <Button
            onClick={() => {
              setCreateParentId(null);
              setCreateOpen(true);
            }}
          >
            <MSIcon name="add" className="h-4 w-4 mr-1" />
            Birinchi bo&apos;limni yaratish
          </Button>
        </Card>
      ) : (
        <Card className="overflow-hidden">
          <div className="divide-y">
            {rows.map(({ node, depth, hasChildren }) => (
              <div
                key={node.id}
                className="p-3 flex items-center gap-2 hover:bg-muted/30"
                style={{ paddingLeft: `${12 + depth * 20}px` }}
              >
                {hasChildren ? (
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-6 w-6"
                    onClick={() => toggleExpand(node.id)}
                    aria-label={expanded.has(node.id) ? "Yopish" : "Ochish"}
                  >
                    {expanded.has(node.id) ? (
                      <MSIcon name="expand_more" className="h-3.5 w-3.5" />
                    ) : (
                      <MSIcon name="chevron_right" className="h-3.5 w-3.5" />
                    )}
                  </Button>
                ) : (
                  <span className="inline-block w-6" />
                )}
                <MSIcon name="business" className="h-4 w-4 text-muted-foreground shrink-0" />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <p className="font-medium text-sm truncate">{node.name}</p>
                    {node.code && (
                      <Badge variant="secondary" className="text-[10px]">
                        {node.code}
                      </Badge>
                    )}
                    {hasChildren && (
                      <Badge variant="outline" className="text-[10px]">
                        {node.children.length} ichki
                      </Badge>
                    )}
                  </div>
                  <p className="text-[11px] text-muted-foreground flex items-center gap-1">
                    <MSIcon name="group" className="h-3 w-3" />
                    {node.member_count ?? 0} a&apos;zo
                  </p>
                </div>
                <DepartmentRowMenu
                  onAddChild={() => {
                    setCreateParentId(node.id);
                    setCreateOpen(true);
                    setExpanded((prev) => new Set(prev).add(node.id));
                  }}
                  onEdit={() => setEditTarget(node)}
                  onDelete={() => setDeleteTarget(node)}
                />
              </div>
            ))}
          </div>
        </Card>
      )}

      <CreateDepartmentDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        parentId={createParentId}
        tree={tree ?? []}
        onCreated={refetch}
      />

      <EditDepartmentDialog
        target={editTarget}
        tree={tree ?? []}
        onClose={() => setEditTarget(null)}
        onUpdated={refetch}
      />

      <DeleteDepartmentDialog
        target={deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onDeleted={refetch}
      />
    </div>
  );
}

function DepartmentRowMenu({
  onAddChild,
  onEdit,
  onDelete,
}: {
  onAddChild: () => void;
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon">
          <MSIcon name="more_horiz" className="h-4 w-4" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-48">
        <DropdownMenuItem onClick={onAddChild}>
          <MSIcon name="add" className="h-4 w-4 mr-2" />
          Ichki bo&apos;lim qo&apos;shish
        </DropdownMenuItem>
        <DropdownMenuItem onClick={onEdit}>
          <MSIcon name="edit" className="h-4 w-4 mr-2" />
          Tahrirlash
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          onClick={onDelete}
          className="text-red-600 focus:text-red-600"
        >
          <MSIcon name="delete" className="h-4 w-4 mr-2" />
          O&apos;chirish
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function CreateDepartmentDialog({
  open,
  onOpenChange,
  parentId,
  tree,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  parentId: string | null;
  tree: DepartmentTreeNode[];
  onCreated: () => void;
}) {
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [selectedParent, setSelectedParent] = useState<string>("none");
  const [err, setErr] = useState<string | null>(null);

  const flatOptions = useMemo(() => flattenAll(tree), [tree]);

  const reset = () => {
    setName("");
    setCode("");
    setSelectedParent(parentId ?? "none");
    setErr(null);
  };

  const create = useMutation({
    mutationFn: () =>
      departmentsApi.create({
        name: name.trim(),
        code: code.trim() || null,
        parent_id:
          selectedParent === "none" ? null : selectedParent,
      }),
    onSuccess: () => {
      onCreated();
      reset();
      onOpenChange(false);
    },
    onError: (e: unknown) => {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Xatolik yuz berdi";
      setErr(detail);
    },
  });

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        onOpenChange(v);
        if (v) {
          setSelectedParent(parentId ?? "none");
          setErr(null);
        } else {
          reset();
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Yangi bo&apos;lim</DialogTitle>
          <DialogDescription>
            Bo&apos;lim yarating. Ichki bo&apos;lim sifatida qo&apos;shish uchun
            parent tanlang.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1">
            <Label>Nomi</Label>
            <Input value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label>Kod (ixtiyoriy)</Label>
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="masalan: HR, IT"
            />
          </div>
          <div className="space-y-1">
            <Label>Parent bo&apos;lim</Label>
            <Select
              value={selectedParent}
              onValueChange={setSelectedParent}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="none">— Yo&apos;q (root) —</SelectItem>
                {flatOptions.map((o) => (
                  <SelectItem key={o.id} value={o.id}>
                    {" ".repeat(o.depth * 2)}
                    {o.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {err && <p className="text-xs text-red-600">{err}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button
            loading={create.isPending}
            disabled={!name.trim()}
            onClick={() => create.mutate()}
          >
            {create.isPending ? "Yaratilmoqda…" : "Yaratish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function EditDepartmentDialog({
  target,
  tree,
  onClose,
  onUpdated,
}: {
  target: DepartmentTreeNode | null;
  tree: DepartmentTreeNode[];
  onClose: () => void;
  onUpdated: () => void;
}) {
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [parentId, setParentId] = useState<string>("none");
  const [err, setErr] = useState<string | null>(null);

  const blocked = useMemo(() => {
    if (!target) return new Set<string>();
    const node = findNode(tree, target.id);
    if (!node) return new Set<string>();
    const acc = new Set<string>();
    descendantIds(node, acc);
    return acc;
  }, [target, tree]);

  const flatOptions = useMemo(() => flattenAll(tree), [tree]);

  useEffect(() => {
    if (target) {
      setName(target.name);
      setCode(target.code ?? "");
      setParentId(target.parent_id ?? "none");
      setErr(null);
    }
  }, [target]);

  const update = useMutation({
    mutationFn: () =>
      departmentsApi.update(target!.id, {
        name: name.trim(),
        code: code.trim() || null,
        parent_id: parentId === "none" ? null : parentId,
      }),
    onSuccess: () => {
      onUpdated();
      onClose();
    },
    onError: (e: unknown) => {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Xatolik yuz berdi";
      setErr(detail);
    },
  });

  return (
    <Dialog open={!!target} onOpenChange={(v) => !v && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Bo&apos;limni tahrirlash</DialogTitle>
          <DialogDescription>
            Nomi, kod yoki parent bo&apos;limni o&apos;zgartiring.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1">
            <Label>Nomi</Label>
            <Input value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label>Kod</Label>
            <Input value={code} onChange={(e) => setCode(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label>Parent bo&apos;lim</Label>
            <Select value={parentId} onValueChange={setParentId}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="none">— Yo&apos;q (root) —</SelectItem>
                {flatOptions
                  .filter((o) => !blocked.has(o.id))
                  .map((o) => (
                    <SelectItem key={o.id} value={o.id}>
                      {" ".repeat(o.depth * 2)}
                      {o.name}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
            <p className="text-[10px] text-muted-foreground">
              O&apos;zi va ichki bo&apos;limlari ro&apos;yxatdan chiqarilgan
              (sikl bo&apos;lmasligi uchun).
            </p>
          </div>
          {err && <p className="text-xs text-red-600">{err}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button
            loading={update.isPending}
            disabled={!name.trim()}
            onClick={() => update.mutate()}
          >
            {update.isPending ? "Saqlanmoqda…" : "Saqlash"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function DeleteDepartmentDialog({
  target,
  onClose,
  onDeleted,
}: {
  target: Department | null;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const [err, setErr] = useState<string | null>(null);

  const remove = useMutation({
    mutationFn: () => departmentsApi.remove(target!.id),
    onSuccess: () => {
      onDeleted();
      onClose();
      setErr(null);
    },
    onError: (e: unknown) => {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Xatolik yuz berdi";
      setErr(detail);
    },
  });

  return (
    <Dialog
      open={!!target}
      onOpenChange={(v) => {
        if (!v) {
          onClose();
          setErr(null);
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Bo&apos;limni o&apos;chirish</DialogTitle>
          <DialogDescription>
            <span className="font-medium">{target?.name}</span> o&apos;chiriladi.
            A&apos;zolari yoki ichki bo&apos;limlari bo&apos;lsa, oldin
            ko&apos;chiring.
          </DialogDescription>
        </DialogHeader>
        {err && <p className="text-xs text-red-600">{err}</p>}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button
            variant="destructive"
            loading={remove.isPending}
            onClick={() => remove.mutate()}
          >
            {remove.isPending ? "O'chirilmoqda…" : "O'chirish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
