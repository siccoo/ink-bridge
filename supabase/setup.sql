-- InkBridge on Supabase.
-- Tables are created automatically by the API on startup (SQLModel). Run this once in the
-- Supabase SQL editor to create the private storage bucket for uploaded sheets.
-- The API talks to Postgres directly and checks ownership itself (owner_id = Supabase user id),
-- so Row Level Security is enabled with no public policies: nothing is reachable through the
-- public Data API with the anon key.

insert into storage.buckets (id, name, public)
values ('documents', 'documents', false)
on conflict (id) do nothing;

-- Run after the API has started once (so the tables exist):
alter table if exists sourcetemplate enable row level security;
alter table if exists destination   enable row level security;
alter table if exists fieldmapping  enable row level security;
alter table if exists batch         enable row level security;
alter table if exists page          enable row level security;
alter table if exists record        enable row level security;
