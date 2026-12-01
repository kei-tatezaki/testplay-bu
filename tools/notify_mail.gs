/**
 * テストプレイ部：運営あてのお知らせメール（Google Apps Script・ウェブアプリ）
 * Supabase（027_notify.sql）から POST が来たら、このスクリプトの持ち主の Gmail にメールを送る。
 * 使い方：script.google.com で新しいプロジェクトに貼る → SECRET を DB の notify_config と同じ値にする
 *        → デプロイ → 新しいデプロイ → 種類「ウェブアプリ」・実行するユーザー「自分」・アクセス「全員」
 * 1日に送れるのは Gmail の上限（無料アカウントは100通）まで。このスクリプトでも1日80通で止める。
 */
const SECRET = '__SECRET__';
const DAILY_MAX = 80;

function doPost(e) {
  let d;
  try { d = JSON.parse(e.postData.contents); } catch (_) { return out_('bad'); }
  if (!d || d.secret !== SECRET) return out_('ng');
  // 1日の上限（日本時間の日付ごとに数える）
  const day = Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyyMMdd');
  const props = PropertiesService.getScriptProperties();
  const n = Number(props.getProperty('n_' + day) || 0);
  if (n >= DAILY_MAX) return out_('limit');
  props.setProperty('n_' + day, String(n + 1));
  const title = String(d.title || 'お知らせ').slice(0, 120);
  const lines = (Array.isArray(d.lines) ? d.lines : []).map(s => String(s).slice(0, 500)).slice(0, 8);
  const link = /^https:\/\/kei-tatezaki\.github\.io\/testplay-bu\//.test(d.link || '') ? d.link : 'https://kei-tatezaki.github.io/testplay-bu/admin.html';
  MailApp.sendEmail({
    to: Session.getEffectiveUser().getEmail(),
    subject: title + '｜テストプレイ部',
    name: 'テストプレイ部',
    body: title + '\n\n' + lines.join('\n') + '\n\n' + link,
    htmlBody: html_(d.kind || '', title, lines, link)
  });
  return out_('ok');
}

const ICON = { account: '👤', submit: '🎮', update: '🛠', report: '⚠️', feedback: '💬' };
function esc_(s) { return String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]); }
function html_(kind, title, lines, link) {
  const body = lines.map(l => '<p style="margin:0 0 8px;font-size:14px;line-height:1.7;color:#3a332c">' + esc_(l) + '</p>').join('');
  return '<div style="background:#f4efe6;padding:24px 12px;font-family:\'Hiragino Sans\',\'Yu Gothic\',sans-serif">'
    + '<div style="max-width:520px;margin:0 auto;background:#fffdf8;border-radius:12px;padding:24px 24px 20px;border:1px solid #e6dccb">'
    + '<div style="font-size:12px;color:#8a7f72;margin-bottom:14px">テストプレイ部｜作る人どうしで、遊び合う部室</div>'
    + '<div style="font-size:28px;line-height:1">' + (ICON[kind] || '🔔') + '</div>'
    + '<h1 style="font-size:18px;line-height:1.5;margin:10px 0 14px;color:#1e1a16">' + esc_(title) + '</h1>'
    + body
    + '<a href="' + esc_(link) + '" style="display:inline-block;margin-top:10px;background:#c8401f;color:#fff;text-decoration:none;font-weight:700;font-size:14px;padding:10px 20px;border-radius:999px">開いて見る</a>'
    + '</div>'
    + '<p style="max-width:520px;margin:12px auto 0;font-size:11px;color:#8a7f72;text-align:center">運営あての自動のお知らせです。止めたいときは Supabase の notify_config の enabled を false にしてください。</p>'
    + '</div>';
}
function out_(s) { return ContentService.createTextOutput(s); }
