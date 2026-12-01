-- 027 運営あてのお知らせメール
--   新しいアカウント・作品の応募・アプデの報告・通報・感想が入ったら、Google Apps Script（tools/notify_mail.gs）に POST して、
--   運営の Gmail にメールを送る（note のお知らせメールのような形）。
--   ・送り先（Apps Script のURL）と合言葉は notify_config に入れる（だれも読めない。運営が SQL エディタで入れる）
--   ・通知の失敗で、元の書き込み（応募・感想など）が止まることはない
--   ・メールに入れるのは、名前・作品名・一言など。メールアドレスは入れない
-- 何度流しても同じ結果になる。

create extension if not exists pg_net with schema extensions;

create table if not exists public.notify_config (
  id int primary key default 1 check (id = 1),
  url text check (url is null or url ~ '^https://script\.google\.com/macros/s/[A-Za-z0-9_-]+/exec$'),
  secret text,
  enabled boolean not null default true,
  -- 種類ごとに止められる
  kinds text[] not null default array['account', 'submit', 'update', 'report', 'feedback']
);
alter table public.notify_config enable row level security;
revoke all on public.notify_config from anon, authenticated;
insert into public.notify_config (id) values (1) on conflict (id) do nothing;

create or replace function public.notify_owner(p_kind text, p_title text, p_lines text[], p_link text default null) returns void
language plpgsql security definer set search_path = public, extensions as $$
declare c record;
begin
  select * into c from notify_config where id = 1;
  if c.id is null or not c.enabled or c.url is null or c.secret is null or not (p_kind = any (c.kinds)) then return; end if;
  perform net.http_post(
    url := c.url,
    body := jsonb_build_object('secret', c.secret, 'kind', p_kind, 'title', left(p_title, 120),
                               'lines', to_jsonb(coalesce(p_lines, '{}')), 'link', coalesce(p_link, 'https://kei-tatezaki.github.io/testplay-bu/admin.html')),
    headers := '{"Content-Type": "application/json"}'::jsonb,
    timeout_milliseconds := 8000);
exception when others then
  return;  -- 通知の失敗で、元の書き込みを止めない
end $$;
revoke all on function public.notify_owner(text, text, text[], text) from public, anon, authenticated;

-- ---------- いつ送るか ----------
-- 新しいアカウント
create or replace function public.notify_on_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  perform notify_owner('account', '新しいアカウントが追加されました',
    array['名前：' || coalesce(nullif(new.raw_user_meta_data ->> 'full_name', ''), nullif(new.raw_user_meta_data ->> 'name', ''), '（なし）'),
          'ログイン方法：' || coalesce(new.raw_app_meta_data ->> 'provider', '（不明）')],
    'https://kei-tatezaki.github.io/testplay-bu/admin.html');
  return new;
end $$;
drop trigger if exists zz_notify_user on auth.users;
create trigger zz_notify_user after insert on auth.users for each row execute function public.notify_on_user();

-- 作品の応募・アプデの報告
create or replace function public.notify_on_submission() returns trigger
language plpgsql security definer set search_path = public as $$
declare who text;
begin
  select '@' || handle into who from profiles where user_id = new.user_id;
  if new.kind = 'edit' then
    perform notify_owner('update', '「' || coalesce(new.game_slug, '') || '」のアプデ報告が届きました',
      array_remove(array['報告した人：' || coalesce(who, '（プロフィールなし）'),
            case when new.data ? 'upd_version' then 'バージョン：' || (new.data ->> 'upd_version') end,
            '変えたこと：' || left(coalesce(new.data ->> 'note', ''), 300)], null),
      'https://kei-tatezaki.github.io/testplay-bu/admin.html');
  else
    perform notify_owner('submit', '「' || left(coalesce(new.data ->> 'title', '（作品名なし）'), 60) || '」が応募されました',
      array_remove(array['応募した人：' || coalesce(who, '（プロフィールなし）'),
            case when new.data ->> 'type' = 'model' then '種類：3Dモデル' else '種類：ゲーム' end,
            case when new.data ? 'oneliner' then '一言：' || (new.data ->> 'oneliner') end,
            case when new.data ? 'play_url' then '遊べるURL：' || (new.data ->> 'play_url') end], null),
      'https://kei-tatezaki.github.io/testplay-bu/admin.html');
  end if;
  return new;
end $$;
drop trigger if exists zz_notify_submission on public.submissions;
create trigger zz_notify_submission after insert on public.submissions for each row execute function public.notify_on_submission();

-- 通報
create or replace function public.notify_on_report() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  perform notify_owner('report', '通報が届きました',
    array_remove(array[(case new.kind when 'game' then '作品：' else 'プロフィール：' end) || new.target,
          '理由：' || (case new.reason when 'broken' then '動かない' when 'bad_content' then 'ひどい内容' when 'rating' then '年齢制限' when 'copy' then '盗用' when 'spam' then '宣伝・スパム' else 'そのほか' end),
          case when new.detail <> '' then 'くわしく：' || left(new.detail, 300) end], null),
    'https://kei-tatezaki.github.io/testplay-bu/admin.html');
  return new;
end $$;
drop trigger if exists zz_notify_report on public.reports;
create trigger zz_notify_report after insert on public.reports for each row execute function public.notify_on_report();

-- 感想
create or replace function public.notify_on_feedback() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  perform notify_owner('feedback', '「' || new.game_slug || '」に感想が届きました',
    array_remove(array['また遊びたい？：' || new.again, '最後まで？：' || new.reach,
          case when new.free <> '' then '一言：' || left(new.free, 300) end], null),
    'https://kei-tatezaki.github.io/testplay-bu/games/' || new.game_slug || '/');
  return new;
end $$;
drop trigger if exists zz_notify_feedback on public.feedback;
create trigger zz_notify_feedback after insert on public.feedback for each row execute function public.notify_on_feedback();

revoke all on function public.notify_on_user(), public.notify_on_submission(), public.notify_on_report(), public.notify_on_feedback() from public, anon, authenticated;
