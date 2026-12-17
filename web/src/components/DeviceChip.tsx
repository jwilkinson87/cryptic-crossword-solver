import type { DeviceKind } from "@/lib/db";
import lessons from "@/lib/lessons.json";

export const DEVICE_KINDS = Object.keys(lessons.lessons) as DeviceKind[];

export const GROUP_LABELS = lessons.groupLabels as Record<string, string>;

export function deviceLabel(kind: string): string {
  const lesson = (lessons.lessons as Record<string, { name: string }>)[kind];
  return lesson?.name ?? kind.replace(/_/g, " ");
}

export function deviceGroup(kind: string): string {
  return (lessons.groups as Record<string, string>)[kind] ?? "general";
}

export function deviceClass(kind: string): string {
  return `dev-${kind.replace(/_/g, "-")}`;
}

/** A small pill showing which wordplay device is in play. */
export function DeviceChip({
  kind,
  size = "md",
}: {
  kind: string;
  size?: "sm" | "md";
}) {
  const label = deviceLabel(kind);
  return (
    <span
      className={`chip dev-chip ${deviceClass(kind)} ${size === "sm" ? "text-[11px] px-2 py-0" : ""}`}
    >
      <span className="dev-dot size-1.5 rounded-full" aria-hidden />
      {label}
    </span>
  );
}
