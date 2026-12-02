// Supabase Edge Function: translate（人が書いた文の翻訳。スマホなど、Chrome の内蔵翻訳が使えないとき用）
//   POST { texts: string[], target: "en" | "ja" }
//   → { out: (string | null)[], quota?: true, error?: string }
//   ・ログインはいらない（遊ぶ人は登録なし）。そのかわり、送ってよい場所（Origin）・IPごとの回数・1日の文字数で守る
//   ・一度訳した文は mt_cache にためて、二度と DeepL に送らない
//   ・DeepL の無料枠を使い切ったら（456）、mt_state に印をつけて以後は送らない → ブラウザは Google 翻訳の案内に切りかえる
// 秘密：DEEPL_API_KEY（必須。末尾が :fx なら無料版の api-free.deepl.com を使う）
// SUPABASE_URL・SUPABASE_SERVICE_ROLE_KEY は Supabase が自動で入れる。
// 先に supabase/028_translate.sql を適用すること。「JWT の確認（Verify JWT）」はオフで公開する。
import { createClient } from "npm:@supabase/supabase-js@2";

const ALLOWED_ORIGINS = ["https://kei-tatezaki.github.io", "http://localhost", "http://127.0.0.1"];
const MAX_TEXTS = 30;
const MAX_TEXT = 1000;
const MAX_TOTAL = 6000;

function originOk(origin: string | null): boolean {
  return !!origin && ALLOWED_ORIGINS.some((o) => origin === o || (o.startsWith("http://") && origin.startsWith(o + ":")));
}
function corsHeaders(origin: string | null): Record<string, string> {
  return {
    "Access-Control-Allow-Origin": originOk(origin) ? origin! : ALLOWED_ORIGINS[0],
    "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Max-Age": "86400",
    "Vary": "Origin",
  };
}
function json(body: unknown, status: number, cors: Record<string, string>): Response {
  return new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json; charset=utf-8" } });
}
async function sha256(s: string): Promise<string> {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
}

Deno.serve(async (req: Request): Promise<Response> => {
  const origin = req.headers.get("origin");
  const cors = corsHeaders(origin);
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
  if (req.method !== "POST") return json({ error: "method" }, 405, cors);
  if (!originOk(origin)) return json({ error: "origin" }, 403, cors);

  let body: Record<string, unknown> = {};
  try { body = await req.json(); } catch { return json({ error: "bad_request" }, 400, cors); }
  const target = body.target === "ja" ? "ja" : body.target === "en" ? "en" : "";
  if (!target) return json({ error: "bad_target" }, 400, cors);
  const texts = (Array.isArray(body.texts) ? body.texts : []).slice(0, MAX_TEXTS).map((t) => (typeof t === "string" ? t : "").trim().slice(0, MAX_TEXT));
  if (!texts.length) return json({ out: [] }, 200, cors);
  if (texts.reduce((n, t) => n + t.length, 0) > MAX_TOTAL) return json({ error: "too_long" }, 413, cors);

  const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, { auth: { persistSession: false, autoRefreshToken: false } });

  // ---- ためてある訳 ----
  const hs = await Promise.all(texts.map((t) => sha256(target + "\n" + t)));
  const out: (string | null)[] = texts.map((t) => (t ? null : ""));
  const { data: cached } = await sb.from("mt_cache").select("h,out").in("h", [...new Set(hs)]);
  const byH = new Map((cached ?? []).map((r: { h: string; out: string }) => [r.h, r.out]));
  hs.forEach((h, i) => { if (byH.has(h)) out[i] = byH.get(h)!; });

  // ---- まだ訳していない文を DeepL へ ----
  const miss: number[] = [];
  const seen = new Set<string>();
  texts.forEach((t, i) => { if (out[i] === null && !seen.has(hs[i])) { seen.add(hs[i]); miss.push(i); } });
  if (!miss.length) {
    hs.forEach((h, i) => { if (out[i] === null && byH.has(h)) out[i] = byH.get(h)!; });
    return json({ out }, 200, cors);
  }
  const key = Deno.env.get("DEEPL_API_KEY") ?? "";
  if (!key) return json({ out, error: "not_configured" }, 200, cors);

  const chars = miss.reduce((n, i) => n + texts[i].length, 0);
  const ipRaw = (req.headers.get("x-forwarded-for") ?? "").split(",")[0].trim() || "unknown";
  const ip = (await sha256("tpb-mt|" + ipRaw)).slice(0, 32);
  const { error: terr } = await sb.rpc("mt_take", { p_ip: ip, p_chars: chars });
  if (terr) {
    const m = terr.message ?? "";
    if (m.includes("quota")) return json({ out, quota: true }, 200, cors);
    if (m.includes("too_fast")) return json({ out, error: "too_fast" }, 429, { ...cors, "Retry-After": "600" });
    if (m.includes("cap")) return json({ out, error: "cap" }, 200, cors);
    return json({ out, error: "server" }, 500, cors);
  }

  const endpoint = key.endsWith(":fx") ? "https://api-free.deepl.com/v2/translate" : "https://api.deepl.com/v2/translate";
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 15000);
  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Authorization": `DeepL-Auth-Key ${key}`, "Content-Type": "application/json" },
      body: JSON.stringify({ text: miss.map((i) => texts[i]), target_lang: target === "en" ? "EN-US" : "JA" }),
      signal: ctrl.signal,
    });
    if (res.status === 456) {
      await sb.rpc("mt_refund", { p_chars: chars });
      await sb.rpc("mt_mark_quota", { p_note: "DeepL 456 " + new Date().toISOString() });
      return json({ out, quota: true }, 200, cors);
    }
    if (!res.ok) {
      await sb.rpc("mt_refund", { p_chars: chars });
      return json({ out, error: "upstream", status: res.status }, 502, cors);
    }
    const data = await res.json();
    const tr: string[] = (data?.translations ?? []).map((x: { text?: string }) => String(x?.text ?? ""));
    const rows: { h: string; tgt: string; out: string; chars: number }[] = [];
    miss.forEach((i, k) => {
      const o = tr[k];
      if (typeof o === "string" && o) { out[i] = o; rows.push({ h: hs[i], tgt: target, out: o, chars: texts[i].length }); }
    });
    if (rows.length) await sb.from("mt_cache").upsert(rows, { onConflict: "h", ignoreDuplicates: true });
    // 同じ文が2回以上あったときも埋める
    const done = new Map(rows.map((r) => [r.h, r.out]));
    hs.forEach((h, i) => { if (out[i] === null && done.has(h)) out[i] = done.get(h)!; });
    return json({ out }, 200, cors);
  } catch (_e) {
    await sb.rpc("mt_refund", { p_chars: chars });
    return json({ out, error: "timeout_or_network" }, 504, cors);
  } finally {
    clearTimeout(timer);
  }
});
