import { Globe, ChevronDown } from "lucide-react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

export default function Header() {
  return (
    <header className="header">
      <div className="brand">
        Health<span>Echo</span>
      </div>

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button className="language-button">
            <Globe size={16} />
            <span>English</span>
            <ChevronDown size={14} />
          </button>
        </DropdownMenuTrigger>

        <DropdownMenuContent
          align="end"
          className="language-menu"
        >
          <DropdownMenuItem>English</DropdownMenuItem>
          <DropdownMenuItem>বাংলা</DropdownMenuItem>
          <DropdownMenuItem>हिन्दी</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </header>
  );
}