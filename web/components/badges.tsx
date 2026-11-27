export const DRAFT_BADGE = "Draft – not yet teacher-reviewed";

export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge status-${status}`}>{status === "draft" ? DRAFT_BADGE : status.replace("_", " ")}</span>;
}

export function NativeReviewBadge() {
  return <span className="badge native">Needs native Hindi review</span>;
}
