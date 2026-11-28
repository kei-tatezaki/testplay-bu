-- 026 アプデの報告と、作品ページのアップデート履歴
--   ・submission_send：直しの依頼（edit）に upd_version（バージョン）・upd_public（履歴に載せてほしいか）を足す。遊べるURLを変えるときも https だけ
--   ・game_updates：運営が「履歴に載せる」を押した報告。作品ページで、だれでも読める（書けるのは運営だけ）
--   ・admin_update_publish：運営が報告を履歴に載せて、その依頼を「直した」にする（文は運営が直してから載せられる）
--   ・admin_update_delete：履歴から消す
--   ・game_updates_list：作品ページ用。新しい順に20件
-- 何度流しても同じ結果になる。

create or replace function public.submission_send(p_kind text, p_slug text, p_data jsonb) returns text
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid();
  d jsonb := coalesce(p_data, '{}'::jsonb);
  k text; val text; clean jsonb := '{}'::jsonb;
  cost int := setting_int('submit_cost', 30);
  sid uuid;
  use_free boolean := false;
  u text; host text; path text;
begin
  if uid is null then raise exception 'not_logged_in'; end if;
  if is_banned() then raise exception 'banned'; end if;
  if p_kind not in ('new', 'edit') then raise exception 'bad_kind'; end if;
  if p_kind = 'edit' and not can_see_game(coalesce(p_slug, '')) then raise exception 'not_allowed'; end if;
  if (select count(*) from submissions where user_id = uid and status = 'new') >= 5 then raise exception 'too_many'; end if;
  if jsonb_typeof(d) <> 'object' then raise exception 'bad_data'; end if;
  -- size_mb は数字でも文字でも受ける（文字にそろえる）
  if jsonb_typeof(d -> 'size_mb') = 'number' then d := jsonb_set(d, '{size_mb}', to_jsonb(d ->> 'size_mb')); end if;
  foreach k in array array['title', 'play_url', 'oneliner', 'platform', 'check', 'question', 'minutes', 'genre', 'stage', 'rating', 'controls', 'image_url', 'note', 'media_kind', 'media_path',
                           'play_kind', 'size', 'os', 'embed_url', 'size_mb', 'fb_style', 'goal', 'open_mode', 'upd_version', 'upd_public',
                           'type', 'model_use', 'model_target', 'model_purpose', 'model_check', 'model_tools', 'model_style', 'model_rig', 'model_anim', 'model_budget', 'model_hours', 'model_path', 'model_url'] loop
    if jsonb_typeof(d -> k) = 'string' then
      val := btrim(d ->> k);
      if char_length(val) > 400 then raise exception 'too_long'; end if;
      if val <> '' then clean := clean || jsonb_build_object(k, val); end if;
    end if;
  end loop;
  if clean ? 'type' and (clean ->> 'type') not in ('game', 'model') then raise exception 'bad_type'; end if;
  if p_kind = 'new' then
    if coalesce(clean ->> 'title', '') = '' or coalesce(clean ->> 'oneliner', '') = '' then raise exception 'need_title'; end if;
    if coalesce(clean ->> 'type', 'game') = 'model' then
      -- 3Dモデル（024）：用途と目的が必須。ファイル（.glb / .vrm）か、見られるページの URL のどちらかが要る
      if coalesce(clean ->> 'model_use', '') = '' or coalesce(clean ->> 'model_purpose', '') = '' then raise exception 'need_model_purpose'; end if;
      if not (clean ? 'model_path') and coalesce(clean ->> 'model_url', '') = '' then raise exception 'need_model_file'; end if;
      clean := clean - 'play_kind' - 'embed_url' - 'size' - 'os';
    elsif coalesce(clean ->> 'play_url', '') !~ '^https://[^\s<>"'']+$' then raise exception 'bad_url';
    end if;
  else
    if coalesce(clean ->> 'note', '') = '' then raise exception 'need_note'; end if;
  end if;
  -- アプデの報告（026）：直しの依頼で、遊べるURLを変えるときも https だけ。バージョンは20字まで。履歴に載せてほしいか（yes / no）
  if clean ? 'play_url' and (clean ->> 'play_url') !~ '^https://[^\s<>"'']+$' then raise exception 'bad_url'; end if;
  if clean ? 'upd_version' and char_length(clean ->> 'upd_version') > 20 then raise exception 'too_long'; end if;
  if clean ? 'upd_public' and (clean ->> 'upd_public') not in ('yes', 'no') then raise exception 'bad_data'; end if;
  if clean ? 'image_url' and (clean ->> 'image_url') !~ '^https://[^\s<>"'']+$' then raise exception 'bad_url'; end if;
  -- ショートに出すもの（014）：media_kind は video / image / auto、media_path は自分のフォルダのファイルだけ
  if clean ? 'media_kind' and (clean ->> 'media_kind') not in ('video', 'image', 'auto') then raise exception 'bad_media'; end if;
  if clean ? 'media_path' then
    if (clean ->> 'media_kind') not in ('video', 'image') then raise exception 'bad_media'; end if;
    if (clean ->> 'media_path') !~ ('^' || uid::text || '/[A-Za-z0-9._-]{1,80}$') then raise exception 'bad_media'; end if;
    if not exists (select 1 from storage.objects o where o.bucket_id = 'submission-media' and o.name = clean ->> 'media_path') then raise exception 'media_missing'; end if;
  end if;
  -- 遊び方（016）：browser / download
  if clean ? 'play_kind' and (clean ->> 'play_kind') not in ('browser', 'download') then raise exception 'bad_play_kind'; end if;
  if clean ? 'size' and char_length(clean ->> 'size') > 20 then raise exception 'too_long'; end if;
  if clean ? 'os' and (clean ->> 'os') not in ('Windows', 'Mac', 'Windows・Mac') then raise exception 'bad_os'; end if;
  -- 容量の目安（020）：MB の数字だけ（0より大きく 100000 まで。小数は2けたまで）
  if clean ? 'size_mb' and ((clean ->> 'size_mb') !~ '^[0-9]{1,6}(\.[0-9]{1,2})?$' or (clean ->> 'size_mb')::numeric <= 0 or (clean ->> 'size_mb')::numeric > 100000) then
    raise exception 'bad_size_mb';
  end if;
  -- 作者のお願い（020）：ほしい感想の言い方（gentle＝やさしめ／honest＝正直に／both＝両方）と、この作品で目指していること（60字まで）
  if clean ? 'fb_style' and (clean ->> 'fb_style') not in ('gentle', 'honest', 'both') then raise exception 'bad_fb_style'; end if;
  if clean ? 'goal' and char_length(clean ->> 'goal') > 60 then raise exception 'bad_goal'; end if;
  -- どこで遊ばせる？（025）：site＝サイトの中（埋め込み・GitHub Pages）／page＝作者のページに新しいタブで送る。page のときは埋め込みを持たない。ダウンロード型には付けない
  if clean ? 'open_mode' then
    if (clean ->> 'open_mode') not in ('site', 'page') then raise exception 'bad_open_mode'; end if;
    if coalesce(clean ->> 'play_kind', 'browser') <> 'browser' then clean := clean - 'open_mode'; end if;
    if (clean ->> 'open_mode') = 'page' then clean := clean - 'embed_url'; end if;
  end if;
  -- itch.io の埋め込み：https://itch.io/embed-upload/数字（あとに ?color=… などの安全な文字だけ）。ブラウザのときだけ
  if clean ? 'embed_url' then
    if (clean ->> 'embed_url') !~ '^https://itch\.io/embed-upload/[0-9]+([?#][A-Za-z0-9=&_.%#-]*)?$' then raise exception 'bad_embed'; end if;
    if coalesce(clean ->> 'play_kind', 'browser') <> 'browser' then raise exception 'bad_embed'; end if;
  end if;
  -- ダウンロード型：公開ページ（itch.io・Steam・BOOTH・GitHub）だけ。ファイルへの直リンクは不可。対応端末は pc
  if p_kind = 'new' and coalesce(clean ->> 'play_kind', 'browser') = 'download' then
    u := lower(clean ->> 'play_url');
    host := substring(u from '^https://([^/?#:@]+)(?:[/?#]|$)');
    path := regexp_replace(substring(u from '^https://[^/?#]+([^?#]*)'), '/+$', '');
    if host is null
       or not (host = 'itch.io' or host like '%.itch.io' or host = 'store.steampowered.com' or host = 'booth.pm' or host like '%.booth.pm'
               or host = 'github.com' or host = 'www.github.com' or host like '%.github.io') then raise exception 'bad_download_url'; end if;
    if coalesce(path, '') ~ '\.(exe|zip|7z|rar|msi|dmg|pkg|apk|ipa|app|tar|gz|tgz|bz2|xz|iso|jar|bat|sh|appimage|deb|rpm|cab)$' then raise exception 'bad_download_url'; end if;
    if host in ('github.com', 'www.github.com') and coalesce(path, '') ~ '/(releases/download|archive|raw)/' then raise exception 'bad_download_url'; end if;
    clean := clean || jsonb_build_object('platform', 'pc');
  end if;
  -- 3Dモデルの欄（024）
  if clean ? 'model_use' and (clean ->> 'model_use') not in ('game_char', 'game_prop', 'game_env', 'vrc_avatar', 'vtuber', 'portfolio', 'practice', 'other') then raise exception 'bad_model'; end if;
  if clean ? 'model_target' and (clean ->> 'model_target') not in ('sp', 'pc', 'vr', 'console', 'render', 'none') then raise exception 'bad_model'; end if;
  if clean ? 'model_rig' and (clean ->> 'model_rig') not in ('yes', 'no', 'planned') then raise exception 'bad_model'; end if;
  if clean ? 'model_anim' and (clean ->> 'model_anim') not in ('yes', 'no') then raise exception 'bad_model'; end if;
  if clean ? 'model_budget' and (clean ->> 'model_budget') !~ '^[0-9]{1,7}$' then raise exception 'bad_model'; end if;
  if char_length(coalesce(clean ->> 'model_purpose', '')) > 200 or char_length(coalesce(clean ->> 'model_check', '')) > 120
     or char_length(coalesce(clean ->> 'model_tools', '')) > 60 or char_length(coalesce(clean ->> 'model_style', '')) > 40
     or char_length(coalesce(clean ->> 'model_hours', '')) > 20 then raise exception 'too_long'; end if;
  if clean ? 'model_url' and (clean ->> 'model_url') !~ '^https://[^\s<>"'']+$' then raise exception 'bad_url'; end if;
  if clean ? 'model_path' then
    if (clean ->> 'model_path') !~ ('^' || uid::text || '/[A-Za-z0-9._-]{1,80}\.(glb|vrm)$') then raise exception 'bad_model'; end if;
    if not exists (select 1 from storage.objects o where o.bucket_id = 'submission-media' and o.name = clean ->> 'model_path') then raise exception 'media_missing'; end if;
  end if;
  if has_banned_word(clean::text) then raise exception 'banned_word'; end if;
  -- 新しい応募だけ、ポイントが要る（直しの依頼・管理者は無料）。残高のチェックと引き算は同じトランザクションで
  -- 「最初の1本は投稿無料」：その人に、見送りになっていない新しい応募がまだ1本もなければ、ポイントを引かずに受け付ける。2本目からは cost（30pt）
  if p_kind = 'new' and not is_admin() then
    perform points_lock(uid);
    if not exists (select 1 from submissions where user_id = uid and kind = 'new' and status <> 'ng') then
      use_free := true;
    elsif cost > 0 and points_balance(uid) < cost then
      raise exception 'not_enough_points';
    end if;
  end if;
  insert into submissions (user_id, kind, game_slug, data, free_launch)
    values (uid, p_kind, case when p_kind = 'edit' then p_slug end, clean, use_free)
    returning id into sid;
  if p_kind = 'new' and not use_free and cost > 0 and not is_admin() then
    insert into points_ledger (user_id, delta, reason, ref) values (uid, -cost, 'submission', sid);
  end if;
  if use_free then return 'ok_free'; end if;
  return 'ok';
end $$;

create table if not exists public.game_updates (
  id uuid primary key default gen_random_uuid(),
  game_slug text not null check (game_slug ~ '^[a-z0-9-]{1,60}$'),
  version text check (version is null or char_length(version) <= 20),
  body text not null check (char_length(body) between 1 and 400),
  submission_id uuid unique references public.submissions (id) on delete set null,
  created_at timestamptz not null default clock_timestamp()
);
create index if not exists game_updates_slug on public.game_updates (game_slug, created_at desc);
alter table public.game_updates enable row level security;
revoke all on public.game_updates from anon, authenticated;

create or replace function public.admin_update_publish(p_sid uuid, p_body text, p_version text default null) returns uuid
language plpgsql security definer set search_path = public as $$
declare s record; rid uuid; b text := btrim(coalesce(p_body, '')); v text := nullif(btrim(coalesce(p_version, '')), '');
begin
  if not is_admin() then raise exception 'not_admin'; end if;
  select * into s from submissions where id = p_sid;
  if s.id is null or s.kind <> 'edit' or coalesce(s.game_slug, '') = '' then raise exception 'bad_submission'; end if;
  if b = '' or char_length(b) > 400 then raise exception 'bad_body'; end if;
  if v is not null and char_length(v) > 20 then raise exception 'too_long'; end if;
  insert into game_updates (game_slug, version, body, submission_id) values (s.game_slug, v, b, s.id)
    on conflict (submission_id) do update set body = excluded.body, version = excluded.version
    returning id into rid;
  update submissions set status = 'ok' where id = p_sid;
  return rid;
end $$;

create or replace function public.admin_update_delete(p_id uuid) returns text
language plpgsql security definer set search_path = public as $$
begin
  if not is_admin() then raise exception 'not_admin'; end if;
  delete from game_updates where id = p_id;
  return 'ok';
end $$;

create or replace function public.game_updates_list(p_slug text) returns jsonb
language sql stable security definer set search_path = public as $$
  select coalesce(jsonb_agg(jsonb_build_object('id', id, 'date', to_char(created_at at time zone 'Asia/Tokyo', 'YYYY-MM-DD'), 'version', version, 'body', body) order by created_at desc), '[]'::jsonb)
    from (select * from game_updates where game_slug = p_slug order by created_at desc limit 20) u;
$$;

revoke all on function public.admin_update_publish(uuid, text, text), public.admin_update_delete(uuid), public.game_updates_list(text) from public, anon, authenticated;
grant execute on function public.admin_update_publish(uuid, text, text), public.admin_update_delete(uuid) to authenticated;
grant execute on function public.game_updates_list(text) to anon, authenticated;
