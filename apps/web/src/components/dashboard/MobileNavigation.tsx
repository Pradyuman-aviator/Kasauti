import type { ReactNode } from "react";
import { Menu } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";

export default function MobileNavigation({ children }: { children: ReactNode }) {
  return (
    <Sheet>
      <SheetTrigger render={<Button variant="outline" size="icon-lg" aria-label="Open navigation" />}>
        <Menu aria-hidden="true" />
      </SheetTrigger>
      <SheetContent side="left">
        <SheetHeader><SheetTitle>Kasauti navigation</SheetTitle></SheetHeader>
        {children}
      </SheetContent>
    </Sheet>
  );
}
