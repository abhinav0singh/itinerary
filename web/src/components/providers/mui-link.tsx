"use client";

import Link, { type LinkProps } from "next/link";
import { forwardRef, type AnchorHTMLAttributes, type ReactNode } from "react";

export const MuiLink = forwardRef<HTMLAnchorElement, LinkProps & AnchorHTMLAttributes<HTMLAnchorElement> & { children?: ReactNode }>(
  function MuiLink({ children, ...props }, ref) {
    return <Link ref={ref} {...props}>{children}</Link>;
  },
);
