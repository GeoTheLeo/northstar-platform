"use server";

import fs from "fs";
import path from "path";
import { revalidatePath } from "next/cache";
import { decideIntervention } from "@/lib/db";
import { AUDIT_LOG_PATH } from "@/lib/paths";

function csvEscape(value: string): string {
  if (value.includes(",") || value.includes('"') || value.includes("\n")) {
    return `"${value.replace(/"/g, '""')}"`;
  }
  return value;
}

function appendAuditLog(entry: Record<string, string | number>): void {
  fs.mkdirSync(path.dirname(AUDIT_LOG_PATH), { recursive: true });

  const headers = Object.keys(entry);
  const isNew = !fs.existsSync(AUDIT_LOG_PATH);

  if (isNew) {
    fs.appendFileSync(AUDIT_LOG_PATH, headers.join(",") + "\n");
  }

  fs.appendFileSync(
    AUDIT_LOG_PATH,
    headers.map((h) => csvEscape(String(entry[h]))).join(",") + "\n",
  );
}

// A proposal that is no longer pending (already decided, e.g. a second
// click or a stale tab) is left as it is; the page just refreshes.
function decideIfPending(id: number, status: "executed" | "rejected") {
  try {
    return decideIntervention(id, status, "staff-demo-user");
  } catch {
    return null;
  }
}

export async function approveIntervention(formData: FormData): Promise<void> {
  const id = Number(formData.get("id"));
  const intervention = decideIfPending(id, "executed");

  if (!intervention) {
    revalidatePath("/queue");
    return;
  }

  // The only place a "real" effect happens - and it's a log line, never an
  // actual send. Approving in the UI is the entire human-in-the-loop gate.
  appendAuditLog({
    intervention_id: intervention.id,
    student_id: intervention.student_id,
    action_type: intervention.action_type,
    decided_at: intervention.decided_at ?? "",
    decided_by: intervention.decided_by ?? "",
    status: intervention.status,
  });

  revalidatePath("/queue");
  revalidatePath("/");
}

export async function rejectIntervention(formData: FormData): Promise<void> {
  const id = Number(formData.get("id"));
  decideIfPending(id, "rejected");

  revalidatePath("/queue");
  revalidatePath("/");
}
