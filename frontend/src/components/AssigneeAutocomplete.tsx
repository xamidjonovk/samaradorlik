/**
 * AssigneeAutocomplete — debounced user search dropdown for the reviewer
 * task card. Calls GET /api/v1/users/search?q=... after a 300ms debounce.
 *
 * Projects: projects-qn07
 */
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Input } from "@/components/ui/input";
import { useDebounce } from "@/hooks/use-debounce";
import type { User } from "@hokimiyat/shared/types";

interface AssigneeAutocompleteProps {
  /** Currently selected user (pre-fill from suggested_assignee_id). */
  value: User | null;
  onChange: (user: User | null) => void;
  placeholder?: string;
  disabled?: boolean;
}

async function searchUsers(query: string): Promise<User[]> {
  if (!query.trim()) return [];
  const res = await fetch(
    `/api/v1/users/search?q=${encodeURIComponent(query)}&limit=10`,
    { credentials: "include" }
  );
  if (!res.ok) return [];
  return res.json() as Promise<User[]>;
}

export function AssigneeAutocomplete({
  value,
  onChange,
  placeholder = "Foydalanuvchi qidirish...",
  disabled = false,
}: AssigneeAutocompleteProps) {
  const [inputValue, setInputValue] = useState(value?.full_name ?? "");
  const [results, setResults] = useState<User[]>([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  const debouncedQuery = useDebounce(inputValue, 300);

  // Sync input when external value changes
  useEffect(() => {
    setInputValue(value?.full_name ?? "");
  }, [value]);

  // Fetch on debounced query change
  useEffect(() => {
    if (!debouncedQuery || debouncedQuery === value?.full_name) {
      setResults([]);
      setOpen(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    searchUsers(debouncedQuery).then((users) => {
      if (!cancelled) {
        setResults(users);
        setOpen(users.length > 0);
        setLoading(false);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [debouncedQuery, value?.full_name]);

  // Close dropdown on outside click
  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, []);

  const handleSelect = useCallback(
    (user: User) => {
      onChange(user);
      setInputValue(user.full_name);
      setOpen(false);
      setResults([]);
    },
    [onChange]
  );

  const handleClear = useCallback(() => {
    onChange(null);
    setInputValue("");
    setResults([]);
    setOpen(false);
  }, [onChange]);

  return (
    <div ref={containerRef} className="relative w-full">
      <div className="flex gap-1">
        <Input
          value={inputValue}
          onChange={(e) => {
            setInputValue(e.target.value);
            if (!e.target.value) {
              onChange(null);
            }
          }}
          placeholder={placeholder}
          disabled={disabled}
          className="flex-1 text-sm"
          autoComplete="off"
        />
        {value && (
          <button
            type="button"
            onClick={handleClear}
            className="px-2 text-muted-foreground hover:text-foreground text-xs"
            title="Tozalash"
          >
            ✕
          </button>
        )}
      </div>

      {loading && (
        <div className="absolute z-50 mt-1 w-full rounded-md border bg-popover text-popover-foreground shadow text-xs p-2">
          Qidirilmoqda...
        </div>
      )}

      {open && results.length > 0 && (
        <ul className="absolute z-50 mt-1 w-full rounded-md border bg-popover text-popover-foreground shadow max-h-48 overflow-y-auto">
          {results.map((user) => (
            <li
              key={user.id}
              className="flex flex-col px-3 py-2 cursor-pointer hover:bg-accent hover:text-accent-foreground text-sm"
              onMouseDown={(e) => {
                e.preventDefault(); // prevent input blur before select
                handleSelect(user);
              }}
            >
              <span className="font-medium">{user.full_name}</span>
              <span className="text-xs text-muted-foreground">{user.email}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
