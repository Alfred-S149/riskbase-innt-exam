"use client"

import type { ReactNode } from "react"
import { useSortable } from "@dnd-kit/sortable"
import { CSS } from "@dnd-kit/utilities"
import { IconGripVertical } from "@tabler/icons-react"
import { cn } from "@/lib/utils"

export type DragData = { type: "category"; id: string } | { type: "field"; id: string; categoryId: string }

/**
 * A row that can be dragged by its grip handle (mouse, touch or keyboard: focus the
 * grip, Space to lift, arrows to move, Space to drop). `highlight` marks it as a drop target.
 */
export function SortableItem({
  data,
  label,
  highlight,
  className,
  children,
}: {
  data: DragData
  label: string
  highlight?: boolean
  className?: string
  children: ReactNode
}) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({
    id: `${data.type}:${data.id}`,
    data,
  })

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={cn(
        "relative rounded-lg",
        isDragging && "opacity-40",
        highlight && "ring-2 ring-primary/60 ring-inset",
        className
      )}
    >
      <button
        type="button"
        ref={setActivatorNodeRef}
        {...attributes}
        {...listeners}
        aria-label={`Reorder ${label}`}
        className="absolute top-1/2 left-0.5 z-10 flex h-7 w-4 -translate-y-1/2 cursor-grab touch-none items-center justify-center rounded text-muted-foreground/60 opacity-0 transition-opacity group-hover/drag:opacity-100 hover:text-foreground focus-visible:opacity-100 active:cursor-grabbing"
      >
        <IconGripVertical className="size-3.5" />
      </button>
      {children}
    </div>
  )
}
