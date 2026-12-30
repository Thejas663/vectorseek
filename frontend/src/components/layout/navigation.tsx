import Link from "next/link";
import Image from "next/image";
import { ArrowUpRight, BookOpen, GitFork } from "lucide-react";
import { apiUrl, repository } from "@/lib/config";
import { ConnectionStatus } from "@/components/ui/connection-status";

export function Navigation() {
  return (
    <header className="border-b border-line">
      <nav aria-label="Main" className="shell navigation grid items-center">
        <Link href="/" className="brand flex w-fit items-center gap-2.5 font-semibold">
          <Image src="/mark.svg" width={31} height={30} alt="" />
          VectorSeek
        </Link>
        <div className="nav-links flex items-center">
          <a href={repository} className="link">
            <GitFork size={16} /> GitHub <ArrowUpRight size={14} />
          </a>
          <a href={`${apiUrl}/docs`} className="link">
            <BookOpen size={16} /> API docs <ArrowUpRight size={14} />
          </a>
        </div>
        <ConnectionStatus />
      </nav>
    </header>
  );
}
