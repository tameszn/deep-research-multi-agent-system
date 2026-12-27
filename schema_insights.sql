-- Run once, after schema.sql. One row per completed search by a signed-in user.
create table public.searches (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  query text not null check (length(query) <= 500),
  metrics jsonb not null,
  created_at timestamptz not null default now()
);
create index on public.searches (user_id, created_at desc);
alter table public.searches enable row level security;
grant select, insert on public.searches to authenticated;
create policy "read own searches" on public.searches for select to authenticated using (auth.uid() = user_id);
create policy "add own searches" on public.searches for insert to authenticated with check (auth.uid() = user_id);