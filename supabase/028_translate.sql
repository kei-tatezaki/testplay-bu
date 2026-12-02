-- 028: 人が書いた文の翻訳（Edge Function translate）のための表と回数制限
--   ・訳した結果をためておく（同じ文は二度と DeepL に送らない） … mt_cache
--   ・1日に DeepL へ送る文字数の上限                           … settings 'mt_daily_chars'（既定 30000）
--   ・同じ人（IPのハッシュ）が短時間に送りすぎない              … 10分に40回まで
--   ・DeepL の無料枠を使い切ったら止める                       … mt_state.quota_out（運営が false に戻せる）
--   ・1日は日本時間の朝5時区切り（mission_day()）
-- どの表も、ブラウザ（anon・authenticated）からは読めない。Edge Function が service_role で使う。
-- 012（settings・setting_int）・016（mission_day）のあとに流す。何度流しても同じ。

create table if not exists public.mt_cache (
  h text primary key,                 -- sha256(訳す先の言語 + 改行 + 原文)
  tgt text not null check (tgt in ('en', 'ja')),
  out text not null,
  chars int not null default 0,
  hits int not null default 0,
  created_at timestamptz not null default now()
);
create table if not exists public.mt_usage (
  day date primary key,
  chars int not null default 0,
  calls int not null default 0
);
create table if not exists public.mt_log (
  id bigint generated always as identity primary key,
  ip text not null,                   -- IP そのものではなく、ハッシュ
  at timestamptz not null default now()
);
create index if not exists mt_log_ip_at on public.mt_log (ip, at desc);
create table if not exists public.mt_state (
  id int primary key default 1 check (id = 1),
  quota_out boolean not null default false,
  note text,
  updated_at timestamptz not null default now()
);
insert into public.mt_state (id) values (1) on conflict (id) do nothing;

alter table public.mt_cache enable row level security;
alter table public.mt_usage enable row level security;
alter table public.mt_log enable row level security;
alter table public.mt_state enable row level security;
revoke all on public.mt_cache, public.mt_usage, public.mt_log, public.mt_state from anon, authenticated;

insert into public.settings (key, value, label) values
  ('mt_daily_chars', 30000, '翻訳ボタン：1日（朝5時区切り）に DeepL へ送ってよい文字数の合計（保存済みの訳は数えない）')
on conflict (key) do nothing;

-- 1回分を取る：IP の連打と、1日の文字数を確かめてから数える。例外：too_fast / cap / quota
create or replace function public.mt_take(p_ip text, p_chars int) returns int
language plpgsql security definer set search_path = public as $$
declare
  d date := mission_day();
  lim int := setting_int('mt_daily_chars', 30000);
  used int;
begin
  if (select quota_out from mt_state where id = 1) then raise exception 'quota'; end if;
  delete from mt_log where at < now() - interval '1 day';
  if (select count(*) from mt_log where ip = p_ip and at > now() - interval '10 minutes') >= 40 then raise exception 'too_fast'; end if;
  used := coalesce((select chars from mt_usage where day = d), 0);
  if used + greatest(p_chars, 0) > lim then raise exception 'cap'; end if;
  insert into mt_log (ip) values (p_ip);
  insert into mt_usage (day, chars, calls) values (d, greatest(p_chars, 0), 1)
    on conflict (day) do update set chars = mt_usage.chars + greatest(p_chars, 0), calls = mt_usage.calls + 1;
  return lim - used - greatest(p_chars, 0);
end $$;

-- DeepL に送れなかったとき、取った文字数を返す
create or replace function public.mt_refund(p_chars int) returns void
language plpgsql security definer set search_path = public as $$
begin
  update mt_usage set chars = greatest(chars - greatest(p_chars, 0), 0) where day = mission_day();
end $$;

-- DeepL の無料枠を使い切った（456）ときの印
create or replace function public.mt_mark_quota(p_note text) returns void
language plpgsql security definer set search_path = public as $$
begin
  update mt_state set quota_out = true, note = left(p_note, 200), updated_at = now() where id = 1;
end $$;

revoke all on function public.mt_take(text, int), public.mt_refund(int), public.mt_mark_quota(text) from public, anon, authenticated;
grant execute on function public.mt_take(text, int), public.mt_refund(int), public.mt_mark_quota(text) to service_role;
grant select, insert, update on public.mt_cache, public.mt_usage, public.mt_state to service_role;
grant select, insert, delete on public.mt_log to service_role;
