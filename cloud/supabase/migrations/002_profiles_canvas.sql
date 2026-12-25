-- Profiles: one person, many groups. A profile key (wp_…) lives on each of the person's devices; every group
-- membership key (wm_…) made while signed in points at the profile, so the app can list and switch workspaces.
-- Links: which teammate's code uses which registered name, found in commits, drawn on the project canvas.
create table if not exists public.profiles (
  id text primary key,
  doc jsonb not null,
  created_at timestamptz not null default now()
);
create table if not exists public.profile_keys (
  key_hash text primary key,
  profile_id text not null references public.profiles(id) on delete cascade,
  label text,
  created_at timestamptz not null default now(),
  last_used timestamptz
);
create index if not exists profile_keys_profile on public.profile_keys(profile_id);
alter table public.keys add column if not exists profile_id text references public.profiles(id) on delete set null;
create index if not exists keys_profile on public.keys(profile_id);
alter table public.device_codes add column if not exists profile_id text references public.profiles(id) on delete cascade;
alter table public.device_codes alter column group_id drop not null;
create table if not exists public.links (
  group_id text not null references public.groups(id) on delete cascade,
  owner text not null,
  file text not null,
  to_kind text not null,
  to_name text not null,
  to_owner text,
  updated_at timestamptz not null default now(),
  primary key (group_id, owner, file, to_kind, to_name)
);
alter table public.profiles enable row level security;
alter table public.profile_keys enable row level security;
alter table public.links enable row level security;
