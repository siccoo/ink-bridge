export const FLAG_LABELS: Record<string, string> = {
  low_confidence: "Hard to read",
  missing_required: "Required value missing",
  invalid_phone: "Phone number doesn't look valid",
  auto_corrected: "Auto-corrected",
  out_of_range: "Outside the expected range",
  unreadable: "Unreadable",
  unknown_code: "Not a recognised code",
  fuzzy_matched: "Matched to the closest code",
  invalid_date: "Not a valid date",
  suspicious_value: "Looks unusual",
  repaired: "Moved from a neighbouring column",
  duplicate_suspected: "Possible duplicate",
  age_moved_from_address: "Age was written in the address column",
  sex_split_from_age: "Sex was written with the age",
};

export const flagLabel = (f: string) => FLAG_LABELS[f] ?? f.replaceAll("_", " ");

export const STATUS_STYLE: Record<string, string> = {
  uploaded: "bg-muted text-muted-foreground",
  processing: "bg-blue-500/10 text-blue-700 dark:text-blue-300",
  review: "bg-amber-500/15 text-amber-800 dark:text-amber-300",
  verified: "bg-emerald-500/15 text-emerald-800 dark:text-emerald-300",
  transferred: "bg-violet-500/15 text-violet-800 dark:text-violet-300",
  failed: "bg-destructive/10 text-destructive",
  pending: "bg-muted text-muted-foreground",
  rejected: "bg-destructive/10 text-destructive",
};

export const STATUS_LABEL: Record<string, string> = {
  uploaded: "Uploaded",
  processing: "Reading…",
  review: "Needs review",
  verified: "Verified",
  transferred: "Transferred",
  failed: "Failed",
  pending: "Pending",
  rejected: "Rejected",
};

export function timeAgo(iso: string) {
  const s = (Date.now() - new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z").getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}
