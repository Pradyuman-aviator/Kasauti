import { useState, type ReactNode } from "react"
import { Menu } from "@/lib/icons"
import { Button } from "@/dashboard-ui/button"
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/dashboard-ui/sheet"

export default function MobileNavigation({
  children,
}: {
  children: ReactNode
}) {
  const [open, setOpen] = useState(false)
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger
        render={
          <Button variant="ghost" size="icon" aria-label="Open navigation" />
        }
      >
        <Menu aria-hidden />
      </SheetTrigger>
      <SheetContent side="left" className="overflow-y-auto">
        <SheetHeader>
          <SheetTitle>Kasauti</SheetTitle>
        </SheetHeader>
        <div
          onClickCapture={(e) => {
            if (e.target instanceof Element && e.target.closest("a"))
              setOpen(false)
          }}
        >
          {children}
        </div>
      </SheetContent>
    </Sheet>
  )
}
