import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

/** null when Supabase is not configured: the app then runs in single-user local mode. */
export const supabase: SupabaseClient | null = url && key ? createClient(url, key) : null;

export const authEnabled = supabase !== null;
