import * as React from "react";
import MuiButton from "@mui/material/Button";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";
import { MuiLink } from "@/components/providers/mui-link";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-full text-sm font-medium transition-all active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "bg-signal text-obsidian hover:bg-signal/90 font-semibold shadow-sm hover:shadow-md",
        secondary: "bg-graphite-2 text-winter border border-line hover:bg-line/60 shadow-sm",
        ghost: "text-steel hover:text-winter hover:bg-graphite-2",
        outline: "border border-line text-winter hover:bg-graphite-2",
        danger: "bg-disruption/15 text-disruption border border-disruption/40 hover:bg-disruption/25",
        link: "text-signal underline-offset-4 hover:underline px-0",
      },
      size: { sm: "h-8 px-3", md: "h-10 px-4", lg: "h-12 px-6 text-base", icon: "h-9 w-9" },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

const muiVariant: Record<NonNullable<ButtonProps["variant"]>, {
  variantName: "contained" | "outlined" | "text";
  color: "primary" | "secondary" | "inherit" | "error";
}> = {
  primary: { variantName: "contained", color: "primary" },
  secondary: { variantName: "contained", color: "secondary" },
  ghost: { variantName: "text", color: "inherit" },
  outline: { variantName: "outlined", color: "primary" },
  danger: { variantName: "contained", color: "error" },
  link: { variantName: "text", color: "primary" },
};

export function Button({ children, className, variant = "primary", size = "md", asChild, ...props }: ButtonProps) {
  const { variantName, color } = muiVariant[variant ?? "primary"];
  const classes = cn(buttonVariants({ variant, size }), className);

  if (asChild) {
    const child = React.Children.only(children) as React.ReactElement<{ href?: string; children?: React.ReactNode }>;
    return (
      <MuiButton
        component={MuiLink}
        href={child.props.href!}
        variant={variantName}
        color={color}
        size={size === "sm" ? "small" : size === "lg" ? "large" : "medium"}
        className={classes}
      >
        {child.props.children}
      </MuiButton>
    );
  }

  return (
    <MuiButton
      {...props}
      variant={variantName}
      color={color}
      size={size === "sm" ? "small" : size === "lg" ? "large" : "medium"}
      className={classes}
    >
      {children}
    </MuiButton>
  );
}
export { buttonVariants };
