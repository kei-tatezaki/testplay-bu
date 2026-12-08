-- 管理ページ：アカウントを全部見る（運営だけ）
create or replace function public.admin_accounts()
returns table (
  id uuid, email text, provider text, created_at timestamptz, last_sign_in_at timestamptz,
  meta_name text, name text, handle text, hidden boolean, avatar_url text,
  feedback_n bigint, sub_n bigint, owner_of text
)
language plpgsql stable security definer set search_path = public as $$
begin
  if not is_admin() then raise exception 'not_admin'; end if;
  return query
    select u.id, u.email::text,
           coalesce(u.raw_app_meta_data ->> 'provider', '')::text,
           u.created_at, u.last_sign_in_at,
           coalesce(u.raw_user_meta_data ->> 'full_name', u.raw_user_meta_data ->> 'name', '')::text,
           p.name, p.handle, p.hidden, p.avatar_url,
           (select count(*) from feedback f where f.user_id = u.id),
           (select count(*) from submissions s where s.user_id = u.id),
           (select string_agg(o.game_slug, ', ') from game_owners o where o.user_id = u.id)
    from auth.users u
    left join profiles p on p.user_id = u.id
    order by u.created_at desc;
end $$;

revoke all on function public.admin_accounts() from public, anon;
grant execute on function public.admin_accounts() to authenticated;
