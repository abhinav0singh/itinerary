import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap", {
  variants: {
    tone: {
      neutral: "border-line bg-graphite-2 text-steel",
      reliable: "border-reliable/40 bg-reliable/10 text-reliable",
      medium: "border-medium/40 bg-medium/10 text-medium",
      disruption: "border-disruption/40 bg-disruption/10 text-disruption",
      signal: "border-signal/40 bg-signal/10 text-signal",
      fog: "border-fog/40 bg-fog/10 text-fog",
    },
  },
  defaultVariants: { tone: "neutral" },
});

export function Badge({ className, tone, ...props }: React.HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}
