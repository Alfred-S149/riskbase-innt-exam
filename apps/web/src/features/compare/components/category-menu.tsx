"use client"

import {
  IconArrowDown,
  IconArrowUp,
  IconArrowsSort,
  IconChevronDown,
  IconEyeOff,
  IconFilter,
  IconLayoutSidebarLeftCollapse,
  IconLayoutSidebarLeftExpand,
  IconPencil,
} from "@tabler/icons-react"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import type { TemplateCategory } from "@/features/screenings"
import type { SortState } from "../types"

export const categorySortKey = (categoryId: string) => `cat:${categoryId}`

interface CategoryMenuProps {
  category: TemplateCategory
  sort: SortState
  collapsed: boolean
  onSort: (dir: "asc" | "desc") => void
  onToggleCollapsed: () => void
  onShowOnly: () => void
  onHide: () => void
  onEdit: () => void
  onReorder: () => void
}

export function CategoryMenu({
  category,
  sort,
  collapsed,
  onSort,
  onToggleCollapsed,
  onShowOnly,
  onHide,
  onEdit,
  onReorder,
}: CategoryMenuProps) {
  const sorted = sort.key === categorySortKey(category.id)
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={<Button variant="ghost" size="icon-xs" aria-label={`Options for ${category.name}`} className="shrink-0 text-muted-foreground opacity-0 group-hover/th:opacity-100 focus-visible:opacity-100 data-[popup-open]:opacity-100" />}
      >
        <IconChevronDown />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-60">
        <DropdownMenuGroup>
          <DropdownMenuLabel>Sort by category score</DropdownMenuLabel>
          <DropdownMenuItem onClick={() => onSort("asc")}>
            <IconArrowUp />
            Lowest first
            {sorted && sort.dir === "asc" && <ActiveDot />}
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => onSort("desc")}>
            <IconArrowDown />
            Highest first
            {sorted && sort.dir === "desc" && <ActiveDot />}
          </DropdownMenuItem>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem onClick={onToggleCollapsed}>
            {collapsed ? <IconLayoutSidebarLeftExpand /> : <IconLayoutSidebarLeftCollapse />}
            {collapsed ? "Expand criteria" : "Collapse to summary"}
          </DropdownMenuItem>
          <DropdownMenuItem onClick={onShowOnly}>
            <IconFilter />
            Show only this category
          </DropdownMenuItem>
          <DropdownMenuItem onClick={onHide}>
            <IconEyeOff />
            Hide category
          </DropdownMenuItem>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem onClick={onEdit}>
            <IconPencil />
            Edit category
          </DropdownMenuItem>
          <DropdownMenuItem onClick={onReorder}>
            <IconArrowsSort />
            Reorder in template…
          </DropdownMenuItem>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function ActiveDot() {
  return <span className="ml-auto size-1.5 rounded-full bg-primary" aria-label="Active" />
}
