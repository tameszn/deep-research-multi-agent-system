-- Run once in Supabase > SQL Editor. Users themselves live in the built-in auth.users table.
create table public.runs (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  query text not null check (length(query) <= 500),
  report text not null check (length(report) <= 100000),
  created_at timestamptz not null default now()
);
create index on public.runs (user_id, created_at desc);
alter table public.runs enable row level security;
grant select, insert, delete on public.runs to authenticated;
create policy "read own" on public.runs for select to authenticated using (auth.uid() = user_id);
create policy "add own" on public.runs for insert to authenticated with check (auth.uid() = user_id);
create policy "delete own" on public.runs for delete to authenticated using (auth.uid() = user_id);