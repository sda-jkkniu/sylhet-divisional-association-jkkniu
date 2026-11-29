import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

// Phase 3 Design System: status badge — colour is never alone, icon + text
// are added by the caller where the status needs an icon.
const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold",
  {
    variants: {
      variant: {
        active: "border-green bg-green-light text-green",
        pending: "border-warning bg-[#fdf3e0] text-warning",
        review: "border-info bg-[#e8f0fa] text-info",
        rejected: "border-error bg-[#fbeae8] text-error",
        neutral: "border-line bg-navy-light text-navy",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}

export { Badge, badgeVariants };
