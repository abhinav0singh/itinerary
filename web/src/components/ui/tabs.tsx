"use client";
import * as React from "react";
import { Tabs as T } from "radix-ui";
import { cn } from "@/lib/utils";

export const Tabs = T.Root;
export function TabsList({ className, ...p }: React.ComponentProps<typeof T.List>) {
  return <T.List className={cn("inline-flex items-center gap-1 rounded-lg border border-line bg-graphite p-1", className)} {...p} />;
}
export function TabsTrigger({ className, ...p }: React.ComponentProps<typeof T.Trigger>) {
  return (
    <T.Trigger
      className={cn(
        "rounded-md px-3 py-1.5 text-sm text-steel transition-colors hover:text-winter data-[state=active]:bg-graphite-2 data-[state=active]:text-winter data-[state=active]:shadow-[inset_0_0_0_1px_var(--line)]",
        className,
      )}
      {...p}
    />
  );
}
export const TabsContent = T.Content;
