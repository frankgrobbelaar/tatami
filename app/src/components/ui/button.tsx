import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

// Adapted from shadcn/ui's button (MIT, see LICENSE-shadcn.txt).
// Tatami's buttons are pills. One primary (accent) action per view; the rest are secondary (a
// field) or ghost (words alone).
const buttonVariants = cva(
  "press inline-flex cursor-pointer items-center justify-center gap-2 whitespace-nowrap rounded-full disabled:pointer-events-none disabled:opacity-50 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "bg-accent font-bold text-on-accent",
        secondary: "border border-field-edge bg-field font-semibold text-fg",
        ghost: "bg-transparent font-medium text-soft",
      },
      size: {
        md: "min-h-11 px-5 text-14.5",
        sm: "min-h-8.5 gap-1.75 px-3.5 text-13.5",
      },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

type ButtonProps = ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & {
    /** Render the child element (a link, say) with the button's look. */
    asChild?: boolean;
  };

export function Button({ className, variant, size, asChild = false, ...props }: ButtonProps) {
  const Component = asChild ? Slot.Root : "button";
  return (
    <Component
      data-slot="button"
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  );
}
