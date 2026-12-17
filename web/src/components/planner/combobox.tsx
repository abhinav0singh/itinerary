"use client";
/**
 * Accessible combobox (WAI-ARIA 1.2 pattern): type to filter, ↑/↓ to move, Enter to pick, Esc to
 * close. Used for stations (R01) and trains (R02). Shows a clear no-results state.
 */
import { useId, useMemo, useRef, useState } from "react";
import { Check, Search, X } from "lucide-react";
import { cn } from "@/lib/utils";

export type Option = { value: string; label: string; hint?: string; badge?: string; disabled?: boolean; keywords?: string };

export function Combobox({
  label, value, onChange, options, placeholder, emptyText = "No matches", invalid, describedBy, compact, appearance = "default",
}: {
  label: string; value: string; onChange: (v: string) => void; options: Option[]; placeholder?: string; emptyText?: string; invalid?: boolean; describedBy?: string; compact?: boolean; appearance?: "default" | "dark";
}) {
  const id = useId();
  const listId = `${id}-list`;
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const selected = options.find((o) => o.value === value);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return options;
    return options
      .map((o) => {
        const hay = `${o.value} ${o.label} ${o.keywords ?? ""}`.toLowerCase();
        const score = o.value.toLowerCase() === q ? 0 : o.value.toLowerCase().startsWith(q) ? 1 : o.label.toLowerCase().startsWith(q) ? 2 : hay.includes(q) ? 3 : 9;
        return { o, score };
      })
      .filter((x) => x.score < 9)
      .sort((a, b) => a.score - b.score)
      .map((x) => x.o);
  }, [options, query]);

  const pick = (o: Option) => {
    if (o.disabled) return;
    onChange(o.value);
    setQuery("");
    setOpen(false);
  };

  return (
    <div className="relative">
      <label htmlFor={id} className={cn("mb-1.5 block text-xs font-medium", appearance === "dark" ? "text-white/55" : "text-steel", compact && "sr-only")}>
        {label}
      </label>
      <div className={cn("flex items-center rounded-xl border transition-colors", appearance === "dark" ? "bg-white/[.035] focus-within:border-[#c8f36d]" : "bg-obsidian/60 focus-within:border-signal", invalid ? "border-disruption/70" : appearance === "dark" ? "border-white/12" : "border-line")}>
        <Search className={cn("ml-3 size-4 shrink-0", appearance === "dark" ? "text-white/40" : "text-steel")} aria-hidden />
        <input
          ref={inputRef}
          id={id}
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={open && filtered[active] ? `${id}-opt-${active}` : undefined}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          autoComplete="off"
          spellCheck={false}
          className={cn("h-11 w-full min-w-0 bg-transparent px-2.5 text-sm focus:outline-none", appearance === "dark" ? "text-white placeholder:text-white/35" : "text-winter placeholder:text-steel/70")}
          placeholder={selected ? "" : placeholder}
          value={open ? query : selected ? `${selected.value} · ${selected.label}` : query}
          onFocus={() => {
            setOpen(true);
            setActive(0);
          }}
          onBlur={() => setTimeout(() => setOpen(false), 120)}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
            setActive(0);
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setOpen(true);
              setActive((a) => Math.min(filtered.length - 1, a + 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setActive((a) => Math.max(0, a - 1));
            } else if (e.key === "Enter") {
              if (open && filtered[active]) {
                e.preventDefault();
                pick(filtered[active]);
              }
            } else if (e.key === "Escape") {
              setOpen(false);
              setQuery("");
            }
          }}
        />
        {value && (
          <button type="button" className={cn("mr-2 rounded p-1", appearance === "dark" ? "text-white/45 hover:text-white" : "text-steel hover:text-winter")} onClick={() => { onChange(""); inputRef.current?.focus(); }} aria-label={`Clear ${label}`}>
            <X className="size-3.5" />
          </button>
        )}
      </div>
      {open && (
        <ul id={listId} role="listbox" aria-label={label} className={cn("absolute z-50 mt-1 max-h-72 w-full min-w-[260px] overflow-auto rounded-xl border p-1 shadow-2xl", appearance === "dark" ? "border-white/10 bg-[#11171d]" : "border-line bg-graphite")}>
          {filtered.length === 0 ? (
            <li className={cn("px-3 py-3 text-sm", appearance === "dark" ? "text-white/45" : "text-steel")} role="option" aria-selected={false} aria-disabled>
              {emptyText}
            </li>
          ) : (
            filtered.map((o, i) => (
              <li
                key={o.value}
                id={`${id}-opt-${i}`}
                role="option"
                aria-selected={o.value === value}
                aria-disabled={o.disabled || undefined}
                onMouseDown={(e) => {
                  e.preventDefault();
                  pick(o);
                }}
                onMouseEnter={() => setActive(i)}
                className={cn(
                  "flex cursor-pointer items-center gap-3 rounded-lg px-2.5 py-2 text-sm",
                  i === active && (appearance === "dark" ? "bg-white/10" : "bg-graphite-2"),
                  o.disabled && "cursor-not-allowed opacity-45",
                )}
              >
                <span className={cn("w-12 shrink-0 font-mono text-xs", appearance === "dark" ? "text-[#c8f36d]" : "text-signal")}>{o.value}</span>
                <span className="min-w-0 flex-1">
                  <span className={cn("block truncate", appearance === "dark" ? "text-white/90" : "")}>{o.label}</span>
                  {o.hint && <span className={cn("block truncate text-xs", appearance === "dark" ? "text-white/45" : "text-steel")}>{o.hint}</span>}
                </span>
                {o.badge && <span className={cn("rounded border px-1.5 text-[10px]", appearance === "dark" ? "border-white/15 text-white/55" : "border-line text-steel")}>{o.badge}</span>}
                {o.value === value && <Check className={cn("size-4", appearance === "dark" ? "text-[#c8f36d]" : "text-signal")} aria-hidden />}
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  );
}
