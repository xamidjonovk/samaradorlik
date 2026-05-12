"use client";

import { Icon } from "@iconify/react";
import type { ComponentProps } from "react";

type IconifyProps = ComponentProps<typeof Icon>;

interface MSIconProps extends Omit<IconifyProps, "icon"> {
  /** Material Symbols icon name (without "material-symbols:" prefix). */
  name: string;
  /** Variant: outlined (default), rounded, sharp. */
  variant?: "outlined" | "rounded" | "sharp";
}

export function MSIcon({ name, variant = "outlined", className, ...rest }: MSIconProps) {
  const prefix = variant === "outlined" ? "material-symbols" : `material-symbols-${variant === "rounded" ? "rounded" : "sharp"}`;
  return <Icon icon={`${prefix}:${name}`} className={className} {...rest} />;
}
