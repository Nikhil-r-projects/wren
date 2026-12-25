-- Wren cloud: one row per group (its whole state as JSON, with a version for safe concurrent edits),
-- personal keys, an append-only event log (activity, chat, agent channel) and the registry of what
-- teammates' AI agents have built. Row level security is on with no policies: the public API key can't
-- read or write anything directly; every request goes through the `wren` edge function, which checks keys.
create table if not exists public.groups (
  id text primary key,
  doc jsonb not null,
  version integer not null default 1,
  created_at timestamptz not null default now()
);
create table if not exists public.keys (
  key_hash text primary key,
  group_id text not null references public.groups(id) on delete cascade,
  name text not null,
  kind text not null default 'person' check (kind in ('person', 'agent')),
  label text,
  created_at timestamptz not null default now(),
  last_used timestamptz
);
create index if not exists keys_group on public.keys(group_id, name);
create table if not exists public.events (
  id bigint generated always as identity primary key,
  group_id text not null references public.groups(id) on delete cascade,
  t timestamptz not null default now(),
  actor text not null,
  verb text not null,
  task text,
  channel text,
  detail text,
  agent text,
  data jsonb
);
create index if not exists events_group on public.events(group_id, id);
create table if not exists public.symbols (
  group_id text not null references public.groups(id) on delete cascade,
  kind text not null,
  name text not null,
  owner text not null,
  agent text,
  signature text,
  file text,
  updated_at timestamptz not null default now(),
  primary key (group_id, kind, name)
);
create table if not exists public.device_codes (
  code_hash text primary key,
  group_id text not null references public.groups(id) on delete cascade,
  name text not null,
  kind text not null,
  label text,
  expires_at timestamptz not null
);
alter table public.groups enable row level security;
alter table public.keys enable row level security;
alter table public.events enable row level security;
alter table public.symbols enable row level security;
alter table public.device_codes enable row level security;
