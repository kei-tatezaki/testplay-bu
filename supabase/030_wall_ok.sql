-- 応募フォームの「背景や宣伝にも使ってOK」（wall_ok: 'yes' / 'no'）を受け取れるようにする
-- submission_send の受け取るキーの一覧に wall_ok を足す（関数のほかの中身はそのまま）
do $$
declare s text;
begin
  s := pg_get_functiondef('public.submission_send(text,text,jsonb)'::regprocedure);
  if position('''wall_ok''' in s) = 0 then
    s := replace(s, '''model_url'']', '''model_url'', ''wall_ok'']');
    if position('''wall_ok''' in s) = 0 then raise exception 'key list not found'; end if;
    execute s;
  end if;
end $$;
select position('''wall_ok''' in pg_get_functiondef('public.submission_send(text,text,jsonb)'::regprocedure)) > 0 as wall_ok_ready;
