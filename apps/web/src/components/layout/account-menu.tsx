"use client";

import { LogOut, UserCircle2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";

export function AccountMenu({
  profileHref,
  onProfileClick,
}: {
  profileHref?: string;
  onProfileClick?: () => void;
}) {
  const router = useRouter();
  const { user, logout } = useAuth();

  if (!user) return null;

  const dashboardHref =
    user.role === "super_admin"
      ? "/admin"
      : user.role === "photographer"
      ? "/photographer"
      : "/attendee";

  return (
    <div className="flex items-center gap-2">
      {onProfileClick ? (
        <Button
          variant="outline"
          size="sm"
          onClick={onProfileClick}
          className="gap-1.5"
        >
          <UserCircle2 className="h-4 w-4 text-primary" />
          <span className="max-w-[140px] truncate">
            {user.full_name || user.email}
          </span>
        </Button>
      ) : (
        <Link href={profileHref || dashboardHref}>
          <Button variant="outline" size="sm" className="gap-1.5">
            <UserCircle2 className="h-4 w-4 text-primary" />
            <span className="max-w-[140px] truncate">
              {user.full_name || user.email}
            </span>
          </Button>
        </Link>
      )}
      <Button
        variant="ghost"
        size="sm"
        onClick={async () => {
          await logout();
          router.push("/");
        }}
        className="gap-1.5 text-muted-foreground hover:text-destructive"
      >
        <LogOut className="h-4 w-4" />
        <span className="hidden sm:inline">Logout</span>
      </Button>
    </div>
  );
}
