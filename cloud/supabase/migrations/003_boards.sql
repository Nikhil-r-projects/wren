-- Diagrams the team draws together on the Canvas (architecture sketches, flows). One row per diagram;
-- `version` goes up on every save so two people editing at once don't silently overwrite each other.
create table if not exists public.boards (
  group_id text not null references public.groups(id) on delete cascade,
  id text not null,
  name text not null,
  data jsonb not null,
  version integer not null default 1,
  created_by text,
  updated_by text,
  updated_at timestamptz not null default now(),
  primary key (group_id, id)
);
alter table public.boards enable row level security;
