-- Boekje: run this once in Supabase → SQL Editor → New query → Run.
-- (Safe to run again after an update.) It creates the tables and the rules
-- for who may see and change what.
-- Every child (e.g. Wolf, Kobe, Merel) sends their own requests from their own
-- Boekje and only sees their own. Parents (e.g. Mama) see every child's
-- requests, approve or reject each line, and mark the whole request paid.

create table if not exists public.members (
  user_id uuid primary key references auth.users on delete cascade,
  role text not null check (role in ('child', 'parent')),
  display_name text not null default ''
);

create table if not exists public.requests (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  created_by uuid not null default auth.uid() references public.members (user_id),
  period_start date not null,
  period_end date not null,
  total numeric(10, 2) not null check (total >= 0),
  note text not null default '',
  status text not null default 'open' check (status in ('open', 'paid', 'question')),
  status_note text not null default '',
  status_by uuid references auth.users,
  status_at timestamptz,
  paid_amount numeric(10, 2)
);

create table if not exists public.request_items (
  id bigint generated always as identity primary key,
  request_id uuid not null references public.requests on delete cascade,
  txn_key text not null,
  date date not null,
  what text not null,
  shop text not null default '',
  amount numeric(10, 2) not null,
  approved boolean,            -- null = not decided yet
  question text not null default ''
);

create index if not exists request_items_request_id on public.request_items (request_id);

-- Role of the signed-in user ('child', 'parent' or null for strangers).
create or replace function public.my_role() returns text
language sql stable security definer set search_path = public
as $$ select role from public.members where user_id = auth.uid() $$;

alter table public.members enable row level security;
alter table public.requests enable row level security;
alter table public.request_items enable row level security;

drop policy if exists "family reads members" on public.members;
create policy "family reads members" on public.members
  for select using (public.my_role() is not null);

drop policy if exists "family reads requests" on public.requests;
create policy "family reads requests" on public.requests
  for select using (public.my_role() = 'parent' or created_by = auth.uid());

drop policy if exists "child sends requests" on public.requests;
create policy "child sends requests" on public.requests
  for insert with check (public.my_role() = 'child' and created_by = auth.uid());

drop policy if exists "family updates status" on public.requests;
drop policy if exists "parents update status" on public.requests;
create policy "parents update status" on public.requests
  for update using (public.my_role() = 'parent') with check (public.my_role() = 'parent');

drop policy if exists "child withdraws open requests" on public.requests;
create policy "child withdraws open requests" on public.requests
  for delete using (public.my_role() = 'child' and status = 'open');

-- An item is visible/changeable when its request is (RLS on requests applies inside).
drop policy if exists "family reads items" on public.request_items;
create policy "family reads items" on public.request_items
  for select using (exists (select 1 from public.requests r where r.id = request_id));

drop policy if exists "child adds items" on public.request_items;
create policy "child adds items" on public.request_items
  for insert with check (
    public.my_role() = 'child'
    and exists (select 1 from public.requests r where r.id = request_id and r.created_by = auth.uid())
  );

drop policy if exists "parents decide items" on public.request_items;
drop policy if exists "family asks questions" on public.request_items;
create policy "parents decide items" on public.request_items
  for update using (public.my_role() = 'parent') with check (public.my_role() = 'parent');

-- Newer Supabase projects do not open new tables to signed-in users by
-- default. Give the family accounts table access; the policies above still
-- decide which rows each person sees.
grant usage on schema public to authenticated;
grant select on public.members to authenticated;
grant select, insert, delete on public.requests to authenticated;
grant select, insert on public.request_items to authenticated;
grant usage, select on all sequences in schema public to authenticated;
grant execute on function public.my_role() to authenticated;

-- Only the status fields of a request, and the decision/question of an item, can change.
revoke update on public.requests from authenticated;
grant update (status, status_note, status_by, status_at, paid_amount) on public.requests to authenticated;
revoke update on public.request_items from authenticated;
grant update (question, approved) on public.request_items to authenticated;

-- Each person's own Boekje memory on the family website: remembered shops,
-- earlier choices, Claude's answers, colours, what was already sent.
-- Only that person can read or change it (not even parents).
create table if not exists public.user_files (
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  name text not null check (name in ('categories.json', 'settings.json', 'lookups.json', 'history.json', 'sent.json')),
  body jsonb not null,
  updated_at timestamptz not null default now(),
  primary key (user_id, name)
);

alter table public.user_files enable row level security;
grant select, insert, update on public.user_files to authenticated;

drop policy if exists "own files read" on public.user_files;
create policy "own files read" on public.user_files
  for select using (user_id = auth.uid());
drop policy if exists "own files add" on public.user_files;
create policy "own files add" on public.user_files
  for insert with check (user_id = auth.uid() and public.my_role() is not null);
drop policy if exists "own files change" on public.user_files;
create policy "own files change" on public.user_files
  for update using (user_id = auth.uid()) with check (user_id = auth.uid());

-- ---------------------------------------------------------------------------
-- After creating the accounts (Authentication → Users → Add user), tell
-- Supabase who is who. Replace the emails and names, then run just these lines:
--
-- insert into public.members (user_id, role, display_name)
-- select id, 'child', 'Wolf' from auth.users where email = 'wolf@example.com';
--
-- insert into public.members (user_id, role, display_name)
-- select id, 'child', 'Kobe' from auth.users where email = 'kobe@example.com';
--
-- insert into public.members (user_id, role, display_name)
-- select id, 'child', 'Merel' from auth.users where email = 'merel@example.com';
--
-- insert into public.members (user_id, role, display_name)
-- select id, 'parent', 'Mama' from auth.users where email = 'mama@example.com';
--
-- insert into public.members (user_id, role, display_name)
-- select id, 'parent', 'Papa' from auth.users where email = 'papa@example.com';
