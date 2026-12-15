#!/usr/bin/env python3
"""テストプレイ部のサイトを games.json から生成する。

使い方:
    BASE_URL=https://ユーザー名.github.io/リポジトリ名 python3 build.py

作品を追加するときは games.json に1件足して、もう一度実行するだけ。
- index.html          ショート風のフィード（上下スワイプで1作品ずつ）
- list.html           作品が縦に並ぶ一覧
- games/<slug>/       作品ごとのページ（Discordに貼るとこのページの画像とタイトルが出る）
- og/<slug>.png       Discordのプレビュー用の画像（自動で作る）
"""
import hashlib
import html
import json
import os
import re
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
BASE = os.environ.get("BASE_URL", "").rstrip("/")
DISCORD_INVITE = "https://discord.gg/NXYSmu4rAY"  # 期限なしの招待リンク
CONTACT_MAIL = "tatekei170+tpb@gmail.com"  # 運営の連絡先（フッターと同じ）
# 公開してよいキー（publishable）。データベース側のルールで守っている
SB_URL = os.environ.get("SB_URL", "https://jwrzqaxuvmdbroemenng.supabase.co")
SB_KEY = os.environ.get("SB_KEY", "sb_publishable_eEHa90AqCPKyQuo7jjMasA_sGbpPh2u")
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

e = html.escape


def youtube_id(url):
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([\w-]{11})", url or "")
    return m.group(1) if m else ""


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def is_dark(h):
    r, g, b = hex_rgb(h)
    return (0.299 * r + 0.587 * g + 0.114 * b) < 128


def font(path, size):
    try:
        return ImageFont.truetype(path, size, index=0)
    except OSError:
        return ImageFont.load_default()


def make_og(game, out):
    """1200x630のプレビュー画像。タイトル・一言・タグだけのシンプルなカード。"""
    W, H = 1200, 630
    bg = game.get("bg") or "#14181f"
    accent = game.get("color") or "#C8401F"
    ink = (240, 243, 247) if is_dark(bg) else (30, 28, 25)
    muted = (150, 160, 175) if is_dark(bg) else (110, 104, 95)
    im = Image.new("RGB", (W, H), hex_rgb(bg))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 24, H], fill=hex_rgb(accent))
    d.text((80, 70), "テストプレイ部", font=font(FONT_BOLD, 34), fill=muted)
    # ゲーム画面の画像（shots/<slug>.png）があれば右に置く
    shot = ROOT / f"shots/{game['slug']}.png"
    TW = W - 160
    if shot.exists():
        sh = Image.open(shot).convert("RGB")
        sh.thumbnail((430, 510), Image.LANCZOS)
        sx, sy = W - 60 - sh.width, (H - sh.height) // 2
        mask = Image.new("L", sh.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, sh.width - 1, sh.height - 1], radius=18, fill=255)
        d.rounded_rectangle([sx - 4, sy - 4, sx + sh.width + 3, sy + sh.height + 3], radius=22, fill=hex_rgb(accent))
        im.paste(sh, (sx, sy), mask)
        TW = sx - 80 - 40
    title = game["title"]
    size = 96 if len(title) <= 10 else 72
    while size > 40 and d.textlength(title, font=font(FONT_BOLD, size)) > TW:
        size -= 4
    d.text((80, 150 + (96 - size) // 2), title, font=font(FONT_BOLD, size), fill=ink)
    # 一言を2行まで折り返す
    f = font(FONT_REG, 38)
    line, lines = "", []
    for ch in game.get("oneliner", ""):
        if d.textlength(line + ch, font=f) > TW:
            lines.append(line)
            line = ch
        else:
            line += ch
    if line:
        lines.append(line)
    maxl = 2 if TW > 800 else 3
    if len(lines) > maxl:
        lines = lines[:maxl]
        lines[-1] = lines[-1][:-1] + "…"
    for i, ln in enumerate(lines):
        d.text((80, (300 if TW > 800 else 270) + i * 56), ln, font=f, fill=ink)
    chips = [game.get("stage", ""), "確かめたい：" + game.get("check", ""), game.get("minutes", "")]
    x = 80
    cf = font(FONT_BOLD, 30)
    for c in [c for c in chips if c and c != "確かめたい："]:
        w = d.textlength(c, font=cf) + 48
        if x + w > 80 + TW:
            break
        d.rounded_rectangle([x, 470, x + w, 530], radius=30, outline=hex_rgb(accent), width=3)
        d.text((x + 24, 480), c, font=cf, fill=ink)
        x += w + 16
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, optimize=True)


RATING = {"r15": "R15", "r18": "R18"}


def all_sample(games):
    """作品が全部、運営のお試し（sample:true）かどうか。そうなら、正直にそう書く。"""
    return bool(games) and all(g.get("sample") for g in games)


NOTICE_HTML = ('<div class="notice" role="note"><span><b>いまは運営のお試し作品だけです。</b><span class="n2">最初の作品を募集中です。</span></span>'
               '<b class="lfb">最初の1本は投稿無料</b>'
               '<a class="btn" href="{p}submit.html">作品を応募する</a></div>')


LIST_JS = r"""
<script src="assets/rank.js"></script>
<script>
(function(){
 const SB='__SB__',KEY='__KEY__',PICKS=__PICKS__;
 const store={get(k,d){try{const v=JSON.parse(localStorage.getItem('tpb:'+k));return v==null?d:v}catch(e){return d}}};
 const DEVICE=(matchMedia('(pointer:coarse)').matches&&Math.min(screen.width,screen.height)<820)?'sp':'pc';
 const canPlay=g=>g.platform==='both'||g.platform===DEVICE;
 const title={};PICKS.forEach(g=>title[g.slug]=g.title);
 // 今日のおすすめ：ショートの先頭と同じ基準（assets/rank.js）。rank.js が無いときは日付で決める
 try{
  let slug=null;
  if(window.TPBRank&&PICKS.length){
   const hist={played:store.get('played',[]),sent:store.get('sent',[]),reacts:store.get('reacts',{}),seen:store.get('seen',{}),hmmWhy:store.get('hmmWhy',{})};
   const r=TPBRank.rank(PICKS,{stats:store.get('statsCache',null)||{},hist,canPlay,today:Date.now(),seed:store.get('cid','')+':'+new Date().toDateString()});
   slug=r[0]&&r[0].g.slug;
  }
  if(!slug&&PICKS.length)slug=PICKS[Math.floor(Date.now()/864e5)%PICKS.length].slug;
  document.querySelectorAll('.pick[data-slug]').forEach(p=>{p.hidden=p.dataset.slug!==slug});
 }catch(e){}
 // 新作（公開から14日以内）
 const now=Date.now();
 // 公開から14日以内の作品のうち、新しい順に3本まで。全部が同じ日に出た立ち上げのときは付けない（全部に付くと目印の意味がなくなる）
{const ts=[...document.querySelectorAll('#list .tile[data-added]')].map(t=>({t,a:Date.parse(t.dataset.added+'T00:00:00+09:00')})).filter(x=>x.a&&(now-x.a)/864e5>=0&&(now-x.a)/864e5<=14);
 const days=new Set(ts.map(x=>x.a)); if(days.size>1){ ts.sort((x,y)=>y.a-x.a).slice(0,3).forEach(({t})=>{t.classList.add('is-new');const n=document.createElement('span');n.className='nw';n.textContent='新作';t.append(n)}) } }
 function showSide(){const b=document.getElementById('bside');b.hidden=!(!document.getElementById('bucho').hidden||!document.getElementById('recent').hidden)}
 addEventListener('DOMContentLoaded',()=>{
  // 部長のひとこと（assets/notes.json の bucho.text が空なら出さない）
  (window.TPB&&TPB.notes?TPB.notes():Promise.resolve(null)).then(n=>{
   const b=n&&n.bucho,t=b&&typeof b.text==='string'?b.text.trim():'';
   if(!t)return;
   document.getElementById('buchoT').textContent=t;
   const d=document.getElementById('buchoD');d.textContent=b.date||'';d.hidden=!b.date;
   document.getElementById('bucho').hidden=false;showSide();
  }).catch(()=>{});
 });
 // 最近とどいた感想（公開されているもの。hidden は RLS でも出ない）。名前は出さない
 fetch(SB+'/rest/v1/feedback?select=game_slug,free,created_at&hidden=eq.false&free=neq.&order=created_at.desc&limit=3',{headers:{apikey:KEY}})
  .then(r=>r.ok?r.json():[]).then(rows=>{
   const ul=document.getElementById('recentL');let k=0;
   (Array.isArray(rows)?rows:[]).forEach(x=>{
    if(!title[x.game_slug]||typeof x.free!=='string'||!x.free.trim())return;
    const ch=Array.from(x.free.trim().replace(/\s+/g,' ')),txt=ch.slice(0,60).join('')+(ch.length>60?'…':'');
    const li=document.createElement('li'),a=document.createElement('a'),p=document.createElement('p'),tm=document.createElement('time');
    a.href='games/'+x.game_slug+'/';a.textContent=title[x.game_slug];p.textContent=txt;
    const dt=new Date(x.created_at);if(!isNaN(dt)){tm.dateTime=dt.toISOString();tm.textContent=(dt.getMonth()+1)+'月'+dt.getDate()+'日'}
    li.append(a,p,tm);ul.append(li);k++;
   });
   if(k){document.getElementById('recent').hidden=false;showSide()}
  }).catch(()=>{});
})();
</script>"""


def is_r18(g):
    return g.get("rating") == "r18"


def make_r18_og(game, out):
    """R18作品の共通の表紙。作品の画像や動画はサイトに置かない（GitHub Pagesの決まり）。"""
    W, H = 1200, 630
    im = Image.new("RGB", (W, H), (24, 18, 22))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 24, H], fill=(230, 80, 100))
    d.text((80, 70), "テストプレイ部", font=font(FONT_BOLD, 34), fill=(170, 150, 160))
    d.rounded_rectangle([80, 160, 330, 290], radius=24, outline=(230, 80, 100), width=6)
    d.text((112, 172), "R18", font=font(FONT_BOLD, 96), fill=(240, 120, 140))
    d.text((80, 340), "18歳以上向けの作品です", font=font(FONT_BOLD, 56), fill=(240, 236, 238))
    d.text((80, 430), "作品ページで年齢を確認してから表示します", font=font(FONT_REG, 34), fill=(190, 175, 182))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, optimize=True)


def wall_items(games):
    """動く背景（ショット・ウォール）に使う作品：games.json で wall: true のもの（背景に使ってよいと分かっている作品だけ）。小さい webp を作る"""
    out = []
    d = ROOT / "assets/wall"; d.mkdir(parents=True, exist_ok=True)
    for g in games:
        src = ROOT / f"shots/{g['slug']}.png"
        if not g.get("wall") or is_r18(g) or not src.exists():
            continue
        dst = d / f"{g['slug']}.webp"
        im = Image.open(src).convert("RGB")
        h = 220; w = max(1, round(im.width * h / im.height))
        if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
            im.resize((w, h), Image.LANCZOS).save(dst, "WEBP", quality=72, method=6)
        out.append({"slug": g["slug"], "title": g["title"], "w": w, "h": h, "credit": g.get("wall_credit", "")})
    for f in d.glob("*.webp"):
        if f.stem not in {x["slug"] for x in out}:
            f.unlink()
    return out


def wall_html(items, prefix, rows=3):
    """作品のスクリーンショットが横に流れる帯。飾りなので読み上げない。動きを減らす設定では止まる"""
    if not items:
        return ""
    rws = []
    for r in range(rows):
        k = (r * 5) % len(items)
        seq = items[k:] + items[:k]
        if r % 2:
            seq = seq[::-1]
        imgs = "".join(f'<img src="{prefix}assets/wall/{e(x["slug"])}.webp" alt="" width="{x["w"]}" height="{x["h"]}" loading="lazy" decoding="async">' for x in seq)
        rws.append(f'<div class="sw-row{" rev" if r % 2 else ""}" style="--d:{70 + r * 14}s"><div class="sw-track">{imgs * 2}</div><div class="sw-track">{imgs * 2}</div></div>')
    # 出典の表示を条件に使わせてもらっている作品は、帯の下に作品名と出典URLを出す
    cr = [x for x in items if x.get("credit")]
    note = ""
    if cr:
        note = '<p class="sw-credit">背景の作品：' + "、".join(f'{e(x["title"])}（<a href="{e(x["credit"])}" target="_blank" rel="noopener">{e(re.sub(r"^https?://", "", x["credit"]))}</a>）' for x in cr) + "</p>"
    return f'<div class="shotwall" aria-hidden="true">{"".join(rws)}</div>{note}'


def make_site_og(out, lang="ja"):
    """サイト共通のOG：紙色の背景、左に名前と一言、右に載っている作品の画面をななめに並べる（lang="en" で英語の文字）"""
    W, H = 1200, 630
    ink, muted, shu = (42, 36, 30), (107, 97, 88), (200, 64, 31)
    if lang == "en":
        title, l1, l2, sub, tsz, lsz = "Testplay Club", "Indie devs play", "each other's games.", "Play, then leave a quick note.", 72, 40
    else:
        title, l1, l2, sub, tsz, lsz = "テストプレイ部", "作る人どうしで、", "遊び合う部室。", "スワイプして、遊んで、ひとこと感想。", 76, 42
    im = Image.new("RGB", (W, H), (246, 241, 231))
    no_og = {g["slug"] for g in json.loads((ROOT / "games.json").read_text()) if g.get("wall_credit")}
    shots = sorted(f for f in (ROOT / "assets/wall").glob("*.webp") if f.stem not in no_og)
    if lang == "en":
        # 英語版は、文字の少ない作品・英語の作品を先に並べる
        first = ["asterfall", "skirmish", "rust-deck", "school-cleanup", "magnet-hunter", "sweep-together"]
        shots.sort(key=lambda f: (first.index(f.stem) if f.stem in first else 99, f.stem))
    if shots:
        # 右側に、載っている作品の画面を3列でななめに並べる
        col = Image.new("RGBA", (640, 900), (0, 0, 0, 0))
        xs, y0 = [0, 215, 430], [-40, -150, -90]
        i = 0
        for c in range(3):
            y = y0[c]
            while y < 900:
                sh = Image.open(shots[i % len(shots)]).convert("RGB"); i += 1
                w = 200; h = round(sh.height * w / sh.width)
                sh = sh.resize((w, h), Image.LANCZOS)
                fr = Image.new("RGB", (w + 10, h + 10), (255, 253, 248)); fr.paste(sh, (5, 5))
                col.paste(fr, (xs[c], y)); y += h + 22
        col = col.rotate(-8, expand=True, resample=Image.BICUBIC)
        im.paste(col, (W - 520, (H - col.height) // 2), col)
        fade = Image.new("L", (W, H), 0)
        fd = ImageDraw.Draw(fade)
        for x in range(160):
            fd.line([(W - 560 + x, 0), (W - 560 + x, H)], fill=int(255 * (1 - x / 160)))
        fd.rectangle([0, 0, W - 560, H], fill=255)
        im = Image.composite(Image.new("RGB", (W, H), (246, 241, 231)), im, fade)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 18, H], fill=shu)
    d.text((70, 165), title, font=font(FONT_BOLD, tsz), fill=ink)
    f2 = font(FONT_BOLD, lsz)
    d.text((70, 285), l1, font=f2, fill=ink)
    d.text((70, 340), l2, font=f2, fill=ink)
    w2 = d.textlength(l1, font=f2)
    uy = 406 if lang == "en" else 396
    d.line([(70, uy), (70 + w2 * 0.5, uy - 6), (70 + w2, uy)], fill=shu, width=5, joint="curve")
    d.text((70, 450), sub, font=font(FONT_REG, 26), fill=muted)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, optimize=True)


def make_en_entry(base):
    """英語で共有するための入り口：英語のタイトル・説明・画像を持ち、開くと英語表示のページへ移る"""
    pages = {
        "en/index.html": ("Testplay Club — indie devs play each other's games",
                          "A small, new space where indie devs play each other's short browser games and swap quick feedback. Every listed game gets played and reviewed.",
                          "index.html?lang=en"),
        "en/creators.html": ("Submit your game — Testplay Club",
                             "Get real feedback on your game. Indie devs play each other's browser games and leave quick notes, and every listed game gets played by the organizer. First listing is free.",
                             "creators.html?lang=en"),
    }
    for path, (title, desc, dest) in pages.items():
        url = f"{base}/{path}"
        to = f"../{dest}"
        html = f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Testplay Club">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url)}">
<meta property="og:image" content="{e(base)}/og/site_en.png">
<meta property="og:locale" content="en_US">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{e(title)}">
<meta name="twitter:description" content="{e(desc)}">
<meta name="twitter:image" content="{e(base)}/og/site_en.png">
<link rel="canonical" href="{e(url)}">
<meta http-equiv="refresh" content="0;url={e(to)}">
<script>try{{localStorage.setItem("tpb_lang","en")}}catch(e){{}}location.replace("{to}")</script>
</head><body><p><a href="{e(to)}">Open Testplay Club</a></p></body></html>
'''
        (ROOT / path).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / path).write_text(html)


def media_html(g, prefix):
    if is_r18(g):
        return f'<img class="media" src="{prefix}og/{e(g["slug"])}.png" alt="18歳以上向けの作品" loading="lazy">'
    yt = youtube_id(g.get("youtube"))
    if g.get("clip"):
        return f'<video class="media" src="{prefix}{e(g["clip"])}" autoplay muted loop playsinline poster="{cover_src(g, prefix)}"></video>'
    if yt:
        return (f'<div class="media yt"><iframe src="https://www.youtube-nocookie.com/embed/{yt}" '
                f'title="{e(g["title"])} のPV" loading="lazy" allow="encrypted-media; picture-in-picture" allowfullscreen></iframe></div>')
    return f'<img class="media" src="{cover_src(g, prefix)}" alt="{e(g["title"])}" loading="lazy">'


PLATFORM = {"pc": "PCのみ", "sp": "スマホのみ", "both": "PC・スマホ"}
# 遊び方：play_kind が "download" の作品は、ダウンロードして遊ぶ（サイトからは公開ページへ案内する）。対応端末が書いてなければ pc
# 埋め込み：games.json の "embed"（itch.io の https://itch.io/embed-upload/数字）か、play が作者の *.github.io（kei-tatezaki.github.io 以外）なら、
#   新しいタブではなく、サイトの中のプレイヤー（iframe）で開く。feed_template.html の embedSrc() と同じ決まり
EMBED_RE = re.compile(r"^https://itch\.io/embed-upload/[0-9]+(\?[A-Za-z0-9=&_.%#-]*)?$")
OWN_PAGES = "kei-tatezaki.github.io"


def is_download(g):
    return g.get("play_kind") == "download"


def embed_src(g):
    """サイトの中のプレイヤーで開く外部ゲームの iframe の src。なければ空"""
    if is_download(g) or g.get("open") == "page":   # 作者のページに送る作品（025）は埋め込まない
        return ""
    if g.get("embed") and EMBED_RE.match(g["embed"]):
        return g["embed"]
    m = re.match(r"https://([^/?#:@]+)(?:[/?#]|$)", g.get("play", ""))
    h = m.group(1).lower() if m else ""
    return g["play"] if h.endswith(".github.io") and h != OWN_PAGES else ""


def dl_label(g):
    """印：ダウンロード・Windows・約2GB"""
    size = (g.get("size") or "").strip()
    return "・".join(x for x in ("ダウンロード", g.get("os") or "", ("約" + size) if size and not size.startswith("約") else size) if x)
CREATORS = json.loads((ROOT / "creators.json").read_text(encoding="utf-8")) if (ROOT / "creators.json").exists() else {}


def cover_src(g, prefix):
    """カードやポスターに使う画像。ゲーム画面の画像（cover）があればそれ、なければ文字だけのカード。R18は共通の表紙。"""
    if g.get("cover") and not is_r18(g):
        return f'{prefix}{e(g["cover"])}'
    return f'{prefix}og/{e(g["slug"])}.png'


def by_html(g, prefix, size=0, cls="by-link", noname=False):
    """作った人（アイコンと名前）。プロフィールがあればリンクにする。data-by は tpb.js が管理ページで決めた作者に差し替える印。"""
    c = CREATORS.get(g.get("creator") or "")
    name = e(c["name"] if c else g.get("author") or "ななし")
    av = ""
    if size:
        if c and c.get("avatar"):
            av = f'<img class="tpb-av" src="{prefix}{e(c["avatar"])}" alt="" width="{size}" height="{size}" style="width:{size}px;height:{size}px" loading="lazy">'
        else:
            av = f'<span class="tpb-av" style="width:{size}px;height:{size}px;font-size:{int(size*.42)}px" aria-hidden="true">{name[:1]}</span>'
    attrs = f'class="{cls}" data-by="{e(g["slug"])}"' + (f' data-size="{size}"' if size else "") + (" data-noname" if noname else "")
    inner = av + ("" if noname else name)
    if c:
        label = f' aria-label="{name} のプロフィール"' if noname else ""
        return f'<a {attrs} href="{prefix}profile.html?u={e(g["creator"])}"{label}>{inner}</a>'
    return f'<span {attrs}>{inner}</span>'


def size_text(g):
    """重さの目印：「約25MB」。games.json の size_mb（数字）が無ければ空"""
    mb = g.get("size_mb")
    if not isinstance(mb, (int, float)) or isinstance(mb, bool) or mb <= 0:
        return ""
    if mb >= 1000:
        return f"約{round(mb / 100) / 10:g}GB"
    return "約1MB未満" if mb < 1 else f"約{round(mb)}MB"


def is_fast(g):
    """「すぐ遊べる」：10MB以下で、スマホで遊べる（both／sp）ブラウザの作品"""
    mb = g.get("size_mb")
    if not isinstance(mb, (int, float)) or isinstance(mb, bool) or mb <= 0 or mb > 10 or is_download(g):
        return False
    return (g.get("platform") or "both") in ("both", "sp")


FB_STYLE = {"gentle": "やさしめに言ってほしい（良いところも知りたい）", "honest": "正直に言ってほしい（厳しくてもOK）", "both": "良いところも、厳しいことも聞きたい"}


def ask_html(g):
    """作者のお願い（ほしい感想の言い方と、目指していること）。どちらも未設定なら何も出さない"""
    st = FB_STYLE.get(g.get("fb_style") or "")
    goal = (g.get("goal") or "").strip()
    if not st and not goal:
        return ""
    return ('<div class="ask">' + (f'<p><b>作者のお願い</b>{e(st)}</p>' if st else "") + (f'<p><b>この作品で目指していること</b>{e(goal)}</p>' if goal else "") + "</div>")


def chips_html(g):
    out = []
    if g.get("rating") in RATING:
        out.append(f'<span class="chip rate-{e(g["rating"])}">{RATING[g["rating"]]}</span>')
    if is_download(g):
        out.append(f'<span class="chip dl">{e(dl_label(g))}</span>')
    if g.get("platform") in PLATFORM:
        out.append(f'<span class="chip plat">{PLATFORM[g["platform"]]}</span>')
    if size_text(g):
        out.append(f'<span class="chip sz">{e(size_text(g))}</span>')
    if is_fast(g):
        out.append('<span class="chip fast">すぐ遊べる</span>')
    if g.get("sample"):
        out.append('<span class="chip sample">運営のお試し作品</span>')
    for k in ("stage", "genre", "minutes"):
        if g.get(k):
            out.append(f'<span class="chip">{e(g[k])}</span>')
    if g.get("check"):
        out.append(f'<span class="chip check">確かめたい：{e(g["check"])}</span>')
    return "".join(out)


# 作品ページ：遊んでいない人が「感想を送る」を押したとき、その場で「先に遊んでみてね」を出す（<dialog>。Tab・Escは箱の中だけ）
NEED_PLAY_HTML = """<dialog id="needPlay" class="np" aria-labelledby="npT"><h2 id="npT">先に遊んでみてね</h2><p>遊んでからのほうが、いい感想になります。</p>
<div class="row"><button class="btn" type="button" data-a="play">▶ 遊ぶ</button><button class="btn ghost" type="button" data-a="write">それでも書く</button><button class="btn ghost" type="button" data-a="">やめる</button></div></dialog>"""

CSS = """
:root{--paper:#F6F1E7;--paper-2:#EFE6D3;--card:#FFFDF8;--ink:#2A241E;--muted:#6B6158;--line:#DCCFB8;--shu:#C8401F;--shu-ink:#A5311A;--shu-soft:#F6D5C9;--karashi:#E2A93B;--karashi-soft:#F8E6B0;--ao:#2F5D9B;--ao-soft:#D7E2F1;--bg:var(--paper);--accent:var(--shu);--accent-ink:#fff;--soft:var(--paper-2);--f-round:"M PLUS Rounded 1c","Hiragino Maru Gothic ProN","Hiragino Sans","Yu Gothic","Noto Sans JP",system-ui,sans-serif;--f-hand:"Klee One","Yu Kyokasho","Hiragino Mincho ProN","Yu Mincho",serif;--noise:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 .3 0 0 0 0 .2 0 0 0 0 .1 0 0 0 1.2 -.1'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='.07'/%3E%3C/svg%3E");color-scheme:light}
*{box-sizing:border-box}html,body{margin:0}
body{background:var(--paper) var(--noise);color:var(--ink);font-family:"Hiragino Sans","Yu Gothic","Noto Sans JP",system-ui,sans-serif;line-height:1.7}
a{color:var(--ao)}
.wrap{max-width:640px;margin:0 auto;padding:20px 16px 64px;display:grid;gap:20px}
.wrap>main{display:grid;gap:20px;min-width:0}
header h1{margin:0;font-size:30px;letter-spacing:.04em}
header p{margin:4px 0 0;color:var(--muted)}
.filters{display:flex;flex-wrap:wrap;gap:8px}
.wide .filters{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin:0 -16px;padding:0 16px;-webkit-mask-image:linear-gradient(to right,transparent 0,#000 var(--fl,0px),#000 calc(100% - var(--fr,0px)),transparent 100%);mask-image:linear-gradient(to right,transparent 0,#000 var(--fl,0px),#000 calc(100% - var(--fr,0px)),transparent 100%)}
.wide .filters::-webkit-scrollbar{display:none}
.wide .filters button{white-space:nowrap;flex:none}
.bar{display:flex;align-items:center;justify-content:space-between;gap:12px;min-width:0}
.brand{min-height:44px;min-width:0;display:flex;align-items:center;gap:8px;font-weight:800;font-size:19px;color:var(--ink);text-decoration:none;letter-spacing:.04em}
.brand img{border-radius:50%}
.bar .btn{padding:7px 14px;font-size:14px;min-height:44px;align-items:center}
.bar-r{display:flex;gap:8px;align-items:center;flex:none}
.brand,.ghost-link,.bar .btn{white-space:nowrap}
.brand{overflow:hidden}
@media (max-width:480px){.hide-sm{display:none!important}}
@media (max-width:420px){.bar,.bar-r{gap:6px}.brand{font-size:14px;gap:6px;letter-spacing:0}.brand img{width:28px;height:28px}.ghost-link,.bar .btn{padding:6px 8px;font-size:12px}.tabs{gap:0}.tabs button{flex:0 0 auto;padding:10px 6px;font-size:13px}}
.ghost-link{color:var(--ink);font-size:14px;text-decoration:none;border:1px solid var(--line);border-radius:999px;padding:6px 12px;min-height:44px;display:inline-flex;align-items:center}
.lead{margin:-8px 0 0;color:var(--muted);font-size:13px}
.site-lead{font-size:13px;margin:-10px 0 0;text-wrap:balance}
.fgroup{display:flex;align-items:center;gap:10px;min-width:0}
.fgroup .filters{flex:1;min-width:0}
.flabel{flex:none;font-size:12px;font-weight:700;color:var(--muted);min-width:5.5em}
@media (max-width:560px){.fgroup{display:grid;gap:2px}.flabel{min-width:0}}
.filters button{font:inherit;font-size:13px;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:4px 14px;cursor:pointer;min-height:44px}
.filters button[aria-pressed="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;overflow:hidden;display:grid}
.media{display:block;width:100%;aspect-ratio:1200/630;object-fit:cover;background:#000;border:0}
.thumb{position:relative;display:block}
.rate{position:absolute;left:6px;top:6px;font-size:12px;font-weight:800;line-height:1.6;padding:0 7px;border-radius:4px;color:#fff;background:#b8860b}
.rate.rate-r18{background:#d6405e}
.chip.rate-r15{border-color:#d4a017;color:#d4a017}
.chip.rate-r18{border-color:#e05a74;color:#e05a74;font-weight:700}
video.media{object-fit:contain;background:#0b0e13;aspect-ratio:4/3;max-height:440px}
.yt{position:relative}.yt iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.body{padding:16px;display:grid;gap:10px}
.body h2,.body h1{margin:0;font-size:21px;line-height:1.4}
.one{margin:0}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{display:inline-block;font-size:12px;border:1px solid var(--line);border-radius:999px;padding:1px 10px;color:var(--muted)}
.chip.check{border-color:var(--accent);color:var(--shu-ink)}
.chip.plat{border-color:var(--ink);color:var(--ink)}
.chip.sample{background:var(--soft);border-color:transparent;color:var(--shu-ink)}
.q{background:var(--soft);border-radius:10px;padding:10px 12px;font-size:14px}
.q b{display:block;font-size:12px;color:var(--shu-ink)}
.row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.btn{display:inline-flex;align-items:center;gap:6px;border-radius:10px;padding:10px 18px;background:var(--accent);color:var(--accent-ink);font-weight:700;text-decoration:none}
.btn.big{padding:12px 26px;font-size:17px}
.btn.ghost{background:transparent;color:var(--ink);border:1px solid var(--line);font-weight:500}
.by{font-size:13px;color:var(--muted)}
ul.hl{margin:0;padding-left:1.2em}
footer{color:var(--muted);font-size:13px;text-align:center;display:flex;flex-wrap:wrap;justify-content:center;align-items:center;column-gap:4px}
footer a{display:inline-flex;align-items:center;min-height:44px;padding:0 6px}
.empty{color:var(--muted);text-align:center;padding:24px}
.wrap.wide{max-width:1280px;gap:14px}
.wrap.wide>main{gap:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:22px 14px;align-items:start}
@media (max-width:560px){.grid{grid-template-columns:1fr 1fr;gap:16px 10px}.meta .t{font-size:14px;word-break:auto-phrase;text-wrap:balance}.tile .av-link{display:none}}
.tile{display:grid;gap:8px;min-width:0}
.tile[hidden]{display:none}
.tile .media{border-radius:12px}
.dur{position:absolute;right:6px;bottom:6px;background:#000c;color:#fff;font-size:12px;font-weight:700;line-height:1.6;padding:0 6px;border-radius:4px}
.meta{display:grid;gap:0;min-width:0}
.meta .t{color:var(--ink);font-weight:700;font-size:15px;line-height:1.4;text-decoration:none;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;margin-bottom:2px}
.meta .by{font-size:12px;line-height:1.55;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.meta .by:empty{display:none}
.meta .by.sub{white-space:normal;overflow:visible}
.meta .t{padding:12px 0;margin:-10px 0}
.tile .media.shot{object-fit:contain;background:var(--tb,#0b0e13)}
.grid .card .body{gap:8px;padding:14px}
.grid .card h2{font-size:17px}
.grid .q{font-size:13px}
.grid .btn{padding:8px 14px;font-size:14px}
.fblist{display:grid;gap:10px}
.upd{border:1px solid var(--accent);border-radius:10px;padding:10px 12px;font-size:14px}
.upd b{display:block;font-size:12px;color:var(--shu-ink)}
.fbitem{border-top:1px solid var(--line);padding-top:10px;font-size:14px;display:grid;gap:2px}
.fbitem p{margin:4px 0 0;white-space:pre-wrap}
.tpb-av{display:inline-grid;place-items:center;border-radius:50%;object-fit:cover;color:#fff;font-weight:800;flex:none;line-height:1;background:var(--accent)}
.av-link{flex:none;display:block;line-height:0;border-radius:50%}
.by-link{color:inherit;text-decoration:none}
a.by-link:hover{text-decoration:underline}
.byrow{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.by-chip{display:inline-flex;align-items:center;gap:8px;color:var(--ink);text-decoration:none;font-weight:700;font-size:14px;min-height:40px}
a.by-chip:hover{text-decoration:underline}
.meta2{display:flex;gap:10px;align-items:flex-start;min-width:0}
.meta2 .meta{flex:1}
.meta2 h2{min-width:0}
.tabs{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;border-bottom:1px solid var(--line)}
.tabs::-webkit-scrollbar{display:none}
.tabs button{font:inherit;font-size:14px;white-space:nowrap;border:0;background:none;color:var(--muted);padding:10px 12px;cursor:pointer;border-bottom:3px solid transparent;min-height:44px}
.tabs button[aria-selected="true"]{color:var(--ink);font-weight:700;border-bottom-color:var(--accent)}
.phead{display:grid;justify-items:center;text-align:center;gap:8px;padding:8px 0 0}
.phead h1{margin:0;font-size:22px;line-height:1.3}
.phead .handle{color:var(--muted);font-size:13px;margin-top:-6px}
.phead .bio{margin:0;max-width:520px;white-space:pre-wrap;font-size:14px}
.badge{display:inline-block;font-size:12px;font-weight:700;border-radius:999px;padding:1px 9px;background:var(--soft);color:var(--shu-ink);vertical-align:middle}
.pstats{display:flex;gap:18px;justify-content:center;font-size:13px;color:var(--muted)}
.pstats b{display:block;color:var(--ink);font-size:17px;line-height:1.3}
.links{display:flex;flex-wrap:wrap;gap:8px;justify-content:center}
.links a{font-size:13px;text-decoration:none;color:var(--ink);border:1px solid var(--line);border-radius:999px;padding:6px 14px;background:var(--card);min-height:36px;display:inline-flex;align-items:center;gap:6px}
.form{display:grid;gap:14px}
.form label{display:grid;gap:4px;font-size:14px;font-weight:700}
.form label small,.form .hint{font-weight:400;color:var(--muted);font-size:12px}
.form input[type=text],.form input[type=url],.form input[type=email],.form textarea,.form select{font:inherit;font-size:16px;font-weight:400;width:100%;border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--bg);color:var(--ink)}
.form textarea{min-height:84px;resize:vertical}
button.btn{border:0;font:inherit;font-weight:700;cursor:pointer;justify-content:center}
button.btn.ghost{border:1px solid var(--line);font-weight:500}
button.btn:disabled{opacity:.6}
.ferr{color:#c2412c;font-size:13px;font-weight:700;margin:0;line-height:1.5}
[aria-invalid=true]{border-color:#c2412c!important;outline:2px solid #c2412c88;outline-offset:0}
.msg{font-size:13px;color:var(--muted);margin:0}.msg:empty{display:none}
.msg.err{color:#d2553f}
.muted{color:var(--muted)}
.notice{background:var(--soft);border:1px solid var(--accent);border-radius:12px;padding:10px 14px;font-size:14px;line-height:1.6;display:flex;gap:6px 12px;align-items:center;flex-wrap:wrap}
.notice b{color:var(--shu-ink)}
.notice a.btn{padding:6px 14px;font-size:14px}
.fbitem .fbh{display:block}
details.fold>summary{cursor:pointer;font-size:21px;font-weight:700;line-height:1.4;min-height:44px;display:flex;align-items:center}
details.fold>summary small{font-size:13px;font-weight:400;color:var(--muted);margin-left:8px}
.steps{counter-reset:s;list-style:none;padding:0;margin:0;display:grid;gap:10px}
.steps li{counter-increment:s;padding-left:38px;position:relative}
.steps li::before{content:counter(s);position:absolute;left:0;top:1px;width:26px;height:26px;border-radius:50%;background:var(--accent);color:var(--accent-ink);font-weight:800;font-size:14px;display:grid;place-items:center}
.ways{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(240px,1fr))}
.way{border:1px solid var(--line);border-radius:12px;padding:12px 14px;display:grid;gap:6px;align-content:start;font-size:14px}
.way b{font-size:15px}
.way ol{margin:0;padding-left:1.3em}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
[hidden]{display:none!important}
.btn.ghost.weak{border-color:transparent;color:var(--muted);font-weight:400;text-decoration:underline;padding:10px 12px;min-height:44px}
dialog.np{border:1px solid var(--line);border-radius:14px;background:var(--card);color:var(--ink);padding:18px;width:min(380px,calc(100% - 32px));display:none;gap:12px}
dialog.np[open]{display:grid}
dialog.np::backdrop{background:#0009}
dialog.np h2{margin:0;font-size:18px}dialog.np p{margin:0;font-size:14px}
dialog.np .btn{min-height:44px;font-size:15px}
/* タブ：スマホ（360px）でも4つとも収める */
@media (max-width:420px){.tabs{gap:0}.tabs button{flex:1 1 auto;padding:10px 4px;font-size:13px}}
@media (max-width:380px){.tabs button{padding:10px 2px;font-size:12.5px;letter-spacing:-.02em}}
/* 作品一覧：スマホでは絞り込みを「絞り込む」の1行に畳む。いま絞り込んでいる内容は1行で出す */
.fbar{display:none}
@media (max-width:560px){
 .fbar{display:flex;align-items:center;gap:6px 12px;flex-wrap:wrap}
 .ftoggle{font:inherit;font-size:14px;font-weight:700;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:4px 16px;min-height:44px;cursor:pointer;white-space:nowrap}
 .fsum{font-size:12px;color:var(--shu-ink);min-width:0;flex:1 1 12em}.fsum:empty{display:none}
 .fwrap:not(.open){display:none}
 .fwrap{display:grid;gap:6px}
}
@media (min-width:561px){.fwrap{display:contents}}
/* フッター：「・」を置かず、すき間で区切る（行の頭や終わりに「・」が残らない） */
footer{column-gap:10px}
footer>span{padding:0 6px;min-height:44px;display:inline-flex;align-items:center}
/* 押す場所は高さ44px以上（見た目の高さは変えず、ぶんだけ広げる） */
.meta .by.byl{overflow:visible}
.meta .by a.by-link{display:inline-flex;align-items:center;min-height:44px;margin:-13px 0;position:relative}
.notice a.btn{min-height:44px;display:inline-flex;align-items:center}
.pl a,.links a{display:inline-flex;align-items:center;min-height:44px}
/* ===== 部室の紙：掲示板に紙を貼ったような見た目（色は :root の紙の配色。光やグラデーションは使わない） ===== */
:focus-visible{outline:2px solid var(--ao);outline-offset:2px}
h1,h2,h3,.brand,.btn,button.btn,.ftoggle,.flabel,.tabs button,details.fold>summary,.badge,.rate,.dur{font-family:var(--f-round)}
h1,h2,h3{font-weight:800}
.brand{font-weight:800}
.hand,.brand-tag,.empty,.lead.hand{font-family:var(--f-hand);font-weight:600}
header.bar{padding:6px 10px;margin:-6px -10px 0;border-radius:4px;background-image:linear-gradient(rgba(220,207,184,.35) 1px,transparent 1px),linear-gradient(90deg,rgba(220,207,184,.35) 1px,transparent 1px);background-size:24px 24px;background-position:-1px -1px}
.brand-tag{flex:1;min-width:0;font-size:13px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;transform:rotate(-1deg);margin-left:-4px}
@media (max-width:700px){.brand-tag{display:none}}
.bar:has(.brand-tag) .brand{flex:none}
.ghost-link{border:1px solid var(--line);border-radius:6px;background:var(--card);font-family:var(--f-round);font-weight:700;color:var(--ink)}
/* 見出しラベル：マスキングテープ */
.card>.body>h2,.card>.body>section>h2,h2.flow-h,.sec h2,.tape{display:block;width:fit-content;justify-self:start;max-width:100%;position:relative;background:rgba(226,169,59,.85);color:var(--ink);padding:3px 20px;font-size:17px;line-height:1.5;transform:rotate(-1.5deg);margin-left:-6px;clip-path:polygon(0 0,100% 0,98.5% 12.5%,100% 25%,98.5% 37.5%,100% 50%,98.5% 62.5%,100% 75%,98.5% 87.5%,100% 100%,0 100%,1.5% 87.5%,0 75%,1.5% 62.5%,0 50%,1.5% 37.5%,0 25%,1.5% 12.5%)}
.grid .card .body>h2{display:-webkit-box;background:none;padding:0;transform:none;margin:0;clip-path:none;font-size:17px}
h2.flow-h{margin:6px 0 -2px 0}
.sec h2{margin:0 0 0 -4px}
/* 紙（カード）。作品のポラロイドは .tile と .grid .card */
.card{background:var(--card);border:1px solid var(--line);border-radius:6px;box-shadow:0 1px 0 var(--line),0 6px 14px rgba(60,40,20,.08)}
.tile,.grid .card{position:relative;background:var(--card);padding:8px 8px 12px;border:0;border-radius:4px;box-shadow:0 1px 0 var(--line),0 8px 18px rgba(60,40,20,.12);transition:transform .18s ease,box-shadow .18s ease}
.grid .card{padding:8px 8px 12px;overflow:visible}
.tile::before,.grid .card::before{content:"";position:absolute;z-index:2;left:50%;top:-9px;width:58px;height:18px;margin-left:-29px;background:rgba(226,169,59,.72);transform:rotate(-3deg);clip-path:polygon(0 0,100% 0,96% 25%,100% 50%,96% 75%,100% 100%,0 100%,4% 75%,0 50%,4% 25%);pointer-events:none}
.tile:nth-child(2n)::before,.grid .card:nth-child(2n)::before{background:rgba(215,226,241,.9);transform:rotate(2.5deg)}
.tile:nth-child(3n)::before,.grid .card:nth-child(3n)::before{transform:rotate(-1deg)}
.tile:nth-child(3n+1),.grid .card:nth-child(3n+1){transform:rotate(-.8deg)}
.tile:nth-child(3n+2),.grid .card:nth-child(3n+2){transform:rotate(.5deg)}
.tile:hover,.tile:focus-within,.grid .card:hover,.grid .card:focus-within{transform:rotate(0) translateY(-3px);box-shadow:0 1px 0 var(--line),0 14px 24px rgba(60,40,20,.16)}
@media (prefers-reduced-motion:reduce){.tile,.grid .card{transition:none}.tile:hover,.tile:focus-within,.grid .card:hover,.grid .card:focus-within{transform:none}.tile:nth-child(3n+1):hover,.grid .card:nth-child(3n+1):hover{transform:rotate(-.8deg)}.tile:nth-child(3n+2):hover,.grid .card:nth-child(3n+2):hover{transform:rotate(.5deg)}}
.tile .media{border-radius:2px}
@media (max-width:560px){.tile .meta2 .tpb-kebab{margin:-10px -14px 0 -8px}.tile,.grid .card{padding:6px 6px 10px}}
.tile .media.shot{outline:1px solid rgba(42,36,30,.12);outline-offset:-1px}
.tile .meta2{padding:2px 2px 0}
.grid .card .media{border-radius:2px}
.tile .thumb video.hov,.thumb video.hov{border-radius:2px}
.rate{background:var(--karashi);color:var(--ink);border-radius:3px;top:8px;left:8px}
.rate.rate-r18{background:#B3243F;color:#fff}
.dur{border-radius:3px}
/* ボタン：ハンコ（主）とスタンプ枠（副） */
.btn{border-radius:6px;background:var(--shu);color:#fff;font-weight:800;box-shadow:0 3px 0 #8E2C14;transition:transform .08s ease,box-shadow .08s ease;margin-bottom:3px}
.btn:hover{background:#B83A1A}
.btn:active{transform:translateY(3px);box-shadow:0 0 0 #8E2C14}
.btn.ghost,button.btn.ghost{background:transparent;color:var(--shu-ink);border:2px solid var(--shu);font-weight:700;box-shadow:none}
.btn.ghost:hover{background:var(--shu-soft)}
.btn.ghost:active{transform:none}
.btn.ghost.weak,button.btn.ghost.weak{border-color:transparent;color:var(--muted);font-weight:400}
.btn.ghost.weak:hover{background:transparent}
.btn.discord{background:#4752C4;box-shadow:0 3px 0 #2F3880}
.btn:disabled,button.btn:disabled{opacity:.55;box-shadow:none;transform:none}
@media (prefers-reduced-motion:reduce){.btn{transition:none}}
/* フィルター：付箋 */
.filters button,.ftoggle{border:1px solid rgba(42,36,30,.14);border-radius:3px;background:var(--karashi-soft);color:var(--ink);box-shadow:0 1px 0 rgba(42,36,30,.18);font-weight:700}
.fg-m .filters button:not([aria-pressed="true"]){background:var(--ao-soft)}
.fg-p .filters button:not([aria-pressed="true"]){background:var(--shu-soft)}
.filters button[aria-pressed="true"],.fgroup .filters button[aria-pressed="true"]{background:var(--ink);color:var(--paper);border-color:var(--ink)}
.filters button:nth-child(odd){transform:rotate(-.5deg)}.filters button:nth-child(even){transform:rotate(.4deg)}
.ftoggle{background:var(--ao-soft)}
.flabel{font-family:var(--f-round);color:var(--ink)}
/* 付箋のチップ */
.chip{border:1px solid rgba(42,36,30,.14);border-radius:3px;background:var(--paper-2);color:var(--ink)}
.chip.check{background:var(--shu-soft);border-color:transparent;color:var(--ink)}
.chip.plat{background:var(--ao-soft);border-color:transparent;color:var(--ink)}
.chip.dl{background:var(--ao);border-color:transparent;color:#fff;font-weight:700}
.chip.sample{background:var(--karashi-soft);border-color:transparent;color:var(--ink)}
.chip.rate-r15{background:var(--karashi);border-color:transparent;color:var(--ink)}
.chip.rate-r18{background:#B3243F;border-color:transparent;color:#fff;font-weight:700}
.badge{border-radius:3px;background:var(--shu-soft);color:var(--shu-ink)}
.st{border-radius:3px;background:var(--shu-soft);color:var(--shu-ink)}
.q{background:var(--ao-soft);border-radius:3px;border-left:4px solid var(--ao);color:var(--ink)}
.q b{color:var(--ao)}
.upd{border:1px dashed var(--shu);border-radius:3px;background:var(--card)}
.upd b{color:var(--shu-ink)}
.way,.need,.callout,.sub{border-radius:4px}
/* 帯・お知らせ：付箋（テープ付き） */
.notice,.lfbox,.lfhero{position:relative;background:var(--karashi-soft);border:0;border-radius:2px;transform:rotate(-.6deg);box-shadow:0 1px 0 rgba(42,36,30,.12),0 6px 12px rgba(60,40,20,.12);padding:14px 16px 10px;color:var(--ink)}
.updlog{margin-top:12px;border-top:1px dashed var(--line,#ddd);padding-top:10px}.updlog ol{list-style:none;margin:6px 0 0;padding:0;display:grid;gap:8px}.updlog li{display:grid;gap:2px;font-size:14px}.updlog li b{font-size:12px;color:var(--muted)}
.authorpage{margin:10px 0 0;font-size:14px;display:flex;flex-wrap:wrap;gap:2px 10px;align-items:baseline}.authorpage a{font-weight:700;color:var(--shu-ink)}.authorpage small{color:var(--muted);font-size:12px}
.notice::before,.lfbox::before,.lfhero::before{content:"";position:absolute;left:24px;top:-8px;width:56px;height:16px;background:rgba(215,226,241,.92);transform:rotate(-3deg);clip-path:polygon(0 0,100% 0,96% 25%,100% 50%,96% 75%,100% 100%,0 100%,4% 75%,0 50%,4% 25%);pointer-events:none}
.notice b,.lfbox h2,.lfhero b{color:var(--ink)}
.lfbox h2{font-family:var(--f-round)}
.lfp{background:var(--karashi-soft);border-radius:3px;color:var(--ink)}
/* 入力欄 */
.form input[type=text],.form input[type=url],.form input[type=email],.form textarea,.form select{background:var(--paper-2);border:0;border-bottom:2px solid var(--ink);border-radius:4px 4px 0 0;color:var(--ink)}
.form input:focus,.form textarea:focus,.form select:focus,dialog.np textarea:focus{outline:2px solid var(--ao);outline-offset:0;border-bottom-color:var(--ao)}
.tabs{border-bottom:2px solid var(--ink)}
.tabs button[aria-selected="true"]{border-bottom-color:var(--shu)}
dialog.np{border:1px solid var(--line);border-radius:6px;box-shadow:0 12px 40px rgba(42,36,30,.35)}
.msg.err,.ferr{color:#B0301B}
.ferr,[aria-invalid=true]{--e:1}
.ptlist .d.minus,.st.ng{color:#B0301B}
.empty{font-size:17px;color:var(--ink)}
.tpb-av{background:var(--shu)}
.links a{border-radius:4px;font-family:var(--f-round);font-weight:700}
.thumb{outline:0}
/* 業務の画面（開発者ページ）は、読みやすさ優先で回転・テープなし */
.biz .card>.body>h2,.biz .tape{transform:none;clip-path:none;margin-left:0;background:var(--karashi-soft)}
.biz .notice,.biz .lfbox,.biz .tile,.biz .filters button{transform:none}
.biz .notice::before,.biz .lfbox::before,.biz .tile::before{display:none}
/* ===== PC・タブレット（768px以上）：左のサイドバー（assets/side.css・tpb.js）のある骨組み。767px以下は上のまま ===== */
.cols>.sidecol,.cols>.maincol,.fmore,.fpop{display:contents}
.applycard,.fmore>button,.fpop-foot,.fchips{display:none}
.wrap>main.stack,.wrap.wide>main.stack{display:grid;gap:16px}
.mebio,.mepts{display:none}
@media (min-width:768px){
 body:not([data-noside]) .wrap,body:not([data-noside]) .wrap.wide{max-width:1264px;padding:12px 32px 56px;gap:18px}
 body:not([data-noside]) .wrap>main,body:not([data-noside]) .wrap.wide>main{gap:18px}
 body:not([data-noside]) .lead{display:none}
 body:not([data-noside]) .prose,body:not([data-noside]) .stack:not(.cols){max-width:780px;width:100%}
 /* 上の帯：ブランドと「ショート」ボタンはサイドバーに移った。のこすのは手書きの一言と、右上のログイン／アイコン */
 body:not([data-noside]) header.bar{background:none;margin:0;padding:0;min-height:52px}
 body:not([data-noside]) header.bar .brand,body:not([data-noside]) header.bar .bar-r>a,body:not([data-noside]) header.bar>a.btn{display:none}
 body:not([data-noside]) header.bar .brand-tag{display:block;font-size:16px;margin-left:0}
 body:not([data-noside]) header.bar .bar-r{margin-left:auto}
 body:not([data-noside]) footer{justify-content:flex-start;padding-top:8px}
 /* 作品のカード：ポラロイドを大きめに、テープと傾きが重ならない余白 */
 body:not([data-noside]) .grid{grid-template-columns:repeat(auto-fill,minmax(232px,1fr));gap:28px}
 /* 作品一覧：絞り込みは1段。ジャンルは横1列、ほかの条件は「絞り込み」のポップオーバーに */
 body:not([data-noside]) .fwrap{display:flex;align-items:center;gap:12px;min-width:0}
 body:not([data-noside]) .fwrap>.fg-g{flex:1;min-width:0}
 body:not([data-noside]) .fwrap>.fg-g .flabel{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
 body:not([data-noside]) .wide .fwrap>.fg-g .filters{margin:0 -6px;padding:6px 10px}
 body:not([data-noside]) .fmore{display:block;position:relative;flex:none}
 body:not([data-noside]) .fmore>button{display:inline-flex;align-items:center;gap:6px;font:inherit;font-family:var(--f-round);font-size:14px;font-weight:700;color:var(--ink);cursor:pointer;min-height:44px;padding:4px 16px;border:1px solid rgba(42,36,30,.14);border-radius:3px;background:var(--ao-soft);box-shadow:0 1px 0 rgba(42,36,30,.18)}
 body:not([data-noside]) .fmore>button[aria-expanded="true"]{background:var(--ink);color:var(--paper)}
 body:not([data-noside]) .fmore .fn{min-width:20px;height:20px;border-radius:10px;background:var(--shu);color:#fff;font-size:12px;line-height:20px;text-align:center;padding:0 5px}
 body:not([data-noside]) .fmore .fn:empty{display:none}
 body:not([data-noside]) .fpop{display:none;position:absolute;right:0;top:calc(100% + 12px);z-index:25;width:min(460px,calc(100vw - 140px));gap:14px;padding:22px 20px 16px;background:var(--card);border-radius:3px;box-shadow:0 1px 0 var(--line),0 16px 34px rgba(60,40,20,.24);transform:rotate(-.4deg)}
 body:not([data-noside]) .fpop.open{display:grid}
 body:not([data-noside]) .fpop::before{content:"";position:absolute;left:50%;top:-9px;width:64px;height:18px;margin-left:-32px;background:rgba(226,169,59,.8);transform:rotate(-2deg);clip-path:polygon(0 0,100% 0,96% 25%,100% 50%,96% 75%,100% 100%,0 100%,4% 75%,0 50%,4% 25%)}
 body:not([data-noside]) .fpop .fgroup{display:grid;gap:6px}
 body:not([data-noside]) .fpop .flabel{min-width:0;font-size:13px}
 body:not([data-noside]) .wide .fpop .filters{flex-wrap:wrap;overflow:visible;margin:0;padding:0;-webkit-mask-image:none;mask-image:none}
 body:not([data-noside]) .fpop-foot{display:flex;justify-content:space-between;align-items:center;gap:8px;border-top:1px dashed #C9B994;padding-top:10px}
 body:not([data-noside]) .fpop-foot button{font:inherit;font-size:13px;color:var(--shu-ink);background:none;border:0;text-decoration:underline;cursor:pointer;min-height:36px;padding:0 4px}
 body:not([data-noside]) .fpop-foot span{font-size:12px;color:var(--muted)}
 body:not([data-noside]) .fchips{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:-6px}
 body:not([data-noside]) .fchips:empty{display:none}
 body:not([data-noside]) .fchip{font:inherit;font-size:12px;font-weight:700;color:var(--ink);background:var(--paper-2);border:1px solid rgba(42,36,30,.16);border-radius:3px;padding:3px 10px;min-height:34px;cursor:pointer;display:inline-flex;align-items:center;gap:6px}
 body:not([data-noside]) .fchip:hover{background:var(--shu-soft)}
 /* 「募集中」の帯は1行に */
 body:not([data-noside]) .notice{flex-wrap:nowrap;align-items:center;padding:8px 16px;gap:4px 20px}
 body:not([data-noside]) .notice>span{min-width:0}
 body:not([data-noside]) .notice .lfb{white-space:nowrap}
 body:not([data-noside]) .notice a.btn{margin:0 0 0 auto;padding:2px 16px;font-size:14px;min-height:38px;white-space:nowrap}
}
@media (min-width:768px) and (max-width:1099px){
 body:not([data-noside]) .notice .n2{display:none}
}
@media (min-width:768px) and (max-width:1199px){
 body:not([data-noside]) .grid{grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:24px}
}
@media (min-width:768px) and (max-width:1023px){
 body:not([data-noside]) .wrap,body:not([data-noside]) .wrap.wide{padding-left:24px;padding-right:24px}
}
@media (min-width:1024px){
 /* 2カラム：左に本人・説明（sticky）、右に中身。マイページ・プロフィール・応募 */
 body:not([data-noside]) .cols,body:not([data-noside]) .wrap>main.cols,body:not([data-noside]) .wrap.wide>main.cols{display:grid;grid-template-columns:300px minmax(0,1fr);gap:32px;align-items:start}
 body:not([data-noside]) .wrap>main.cols.rside{grid-template-columns:minmax(0,1fr) 320px}
 body:not([data-noside]) .cols>.sidecol{display:grid;gap:16px;position:sticky;top:16px;align-self:start}
 body:not([data-noside]) .cols>.maincol{display:grid;gap:16px;min-width:0;align-content:start}
 body:not([data-noside]) .cols>.applycard{display:grid;gap:12px;position:sticky;top:16px;align-self:start;background:var(--card);border:1px solid var(--line);border-radius:4px;padding:26px 20px 20px;box-shadow:0 1px 0 var(--line),0 10px 22px rgba(60,40,20,.14);transform:rotate(.4deg)}
 body:not([data-noside]) .applycard::before{content:"";position:absolute;left:50%;top:-9px;width:64px;height:18px;margin-left:-32px;background:rgba(215,226,241,.92);transform:rotate(-2deg);clip-path:polygon(0 0,100% 0,96% 25%,100% 50%,96% 75%,100% 100%,0 100%,4% 75%,0 50%,4% 25%)}
 body:not([data-noside]) .applycard h2{margin:0;font-size:20px;line-height:1.4}
 body:not([data-noside]) .applycard p{margin:0;font-size:14px}
 body:not([data-noside]) .applycard .btn{justify-content:center}
 body:not([data-noside]) .applycard .lfa{background:var(--karashi-soft);padding:10px 12px;border-radius:2px;font-size:14px;line-height:1.6}
 body:not([data-noside]) .applycard .lfa b{display:block}
 body:not([data-noside]) .applycard small{color:var(--muted);font-size:12px;line-height:1.6}
 /* マイページ・プロフィールの本人カード（.mehead の見た目は me.html の中） */
 body:not([data-noside]) .mebio{display:block;margin:0;font-size:14px;white-space:pre-wrap;overflow-wrap:anywhere}
 body:not([data-noside]) .mepts{display:block;width:100%;font-size:13px;color:var(--muted);border-top:1px dashed #C9B994;padding-top:10px}
 body:not([data-noside]) .mepts b{font-family:var(--f-round);font-size:24px;line-height:1.2;color:var(--shu-ink);margin-right:4px}
 body:not([data-noside]) .cols>.sidecol .phead{background:var(--card);border:1px solid var(--line);border-radius:6px;box-shadow:0 1px 0 var(--line),0 6px 14px rgba(60,40,20,.08);padding:24px 20px}
 body:not([data-noside]) .cols>.sidecol .phead .links{justify-content:center}
 body:not([data-noside]) .gamepage{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:28px;align-items:start}
 body:not([data-noside]) .gamepage>article{min-width:0}
 body:not([data-noside]) .gamepage>section.card{position:sticky;top:16px}
}
@media (min-width:1200px){ body:not([data-noside]) .wrap>main.cols.wideside{grid-template-columns:360px minmax(0,1fr)} }

/* ===== 仕上げ（部室の手触り）：段階をそろえる・手描きの下線・ハンコの押し心地・絵 ===== */
:root{--ul-shu:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 200 10' preserveAspectRatio='none'%3E%3Cpath d='M2 6.5C28 2.5 52 8.5 88 4.5S160 8 198 3.5' fill='none' stroke='%23C8401F' stroke-width='3' stroke-linecap='round'/%3E%3C/svg%3E");--ul-kara:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 200 10' preserveAspectRatio='none'%3E%3Cpath d='M3 4C34 8 60 2.5 96 6S168 3 197 7' fill='none' stroke='%23E2A93B' stroke-width='4' stroke-linecap='round'/%3E%3C/svg%3E");--tape-clip:polygon(0 0,100% 0,96% 25%,100% 50%,96% 75%,100% 100%,0 100%,4% 75%,0 50%,4% 25%)}
.hu,.hu-k{background:var(--ul-shu) no-repeat 0 100%/100% .32em;padding-bottom:.26em;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.hu-k{background-image:var(--ul-kara)}
.body p,.prose p,.prose li,.body li{max-width:38em}
.hero-c .body p,.callout p,.notice p{max-width:none}
/* ハンコ：押すと沈む。キーボードのフォーカスも同じ見え方に */
.btn:focus-visible,button.btn:focus-visible,.tpb-btn:focus-visible{outline:3px solid var(--ao);outline-offset:3px}
.btn.ghost:active,button.btn.ghost:active{transform:translateY(2px);background:var(--shu-soft)}
.tpb-btn{transition:transform .08s ease,box-shadow .08s ease}
.tpb-btn:active{transform:translateY(2px)}
.ghost-link:active,.filters button:active,.ftoggle:active{transform:translateY(1px)}
/* カードの変化：傾き・影・テープを少しずつちがえる */
.maincol>.card:nth-child(even),.wrap>main>.card:nth-of-type(even){transform:rotate(.25deg)}
.maincol>.card:nth-child(3n+1),.wrap>main>.card:nth-of-type(3n+1){box-shadow:0 1px 0 var(--line),0 10px 20px rgba(60,40,20,.1)}
.maincol>.card:nth-child(3n),.wrap>main>.card:nth-of-type(3n){border-radius:3px;box-shadow:0 1px 0 var(--line),0 3px 6px rgba(60,40,20,.12)}
.maincol>.card:nth-child(3n+2),.wrap>main>.card:nth-of-type(3n+2){position:relative}
.maincol>.card:nth-child(3n+2)::after,.wrap>main>.card:nth-of-type(3n+2)::after{content:"";position:absolute;right:22px;top:-8px;width:50px;height:16px;background:rgba(215,226,241,.9);transform:rotate(3deg);clip-path:var(--tape-clip);pointer-events:none}
@media (prefers-reduced-motion:reduce){.btn,.tpb-btn{transition:none}}
/* 部室の一言と写真 */
.club-hero{display:grid;gap:14px;padding:6px 0 4px}
.ch-photo{margin:0;position:relative}
.ch-photo::before{content:"";position:absolute;z-index:2;left:50%;top:-9px;width:64px;height:18px;margin-left:-32px;background:rgba(226,169,59,.82);transform:rotate(-3deg);clip-path:var(--tape-clip)}
.ch-photo img{display:block;width:100%;height:clamp(130px,18svh,164px);object-fit:cover;object-position:50% 62%;border:6px solid var(--card);border-bottom-width:8px;border-radius:2px;background:var(--card);box-shadow:0 1px 0 var(--line),0 10px 20px rgba(60,40,20,.2);transform:rotate(-1.2deg)}
.ch-text{display:grid;gap:8px;justify-items:start}
.ch-big{margin:0;font:800 clamp(25px,7.2vw,30px)/1.35 var(--f-round);letter-spacing:.02em}
.ch-sub{margin:0;font:600 15px/1.7 var(--f-hand);color:var(--muted);max-width:26em}
.ch-text .row{gap:10px;margin-top:4px}
.ch-text .btn{min-height:44px}
@media (max-width:420px){.ch-text .btn.big{padding:10px 18px;font-size:16px}.ch-text .btn{font-size:15px}}
@media (min-width:768px){
 .club-hero{grid-template-columns:minmax(0,1fr) minmax(0,.95fr);gap:40px;align-items:center;padding:10px 4px 6px}
 .ch-photo{order:2;max-width:520px;justify-self:end;width:100%}
 .ch-photo img{height:auto;aspect-ratio:1100/839;transform:rotate(-2deg);border-width:10px 10px 14px}
 .ch-big{font-size:clamp(30px,3.3vw,44px);line-height:1.3}
 .ch-sub{font-size:17px}
}
/* 作る人ページ：別の切り取り（掲示板のところ）を、反対に傾けて小さめに */
.hero-c .ch-photo{margin:0 0 6px}
.hero-c .ch-photo::before{left:auto;right:24px;margin:0;background:rgba(215,226,241,.92);transform:rotate(4deg)}
.hero-c .ch-photo img{height:120px;object-position:50% 14%;transform:rotate(1.4deg);border-width:5px 5px 7px}
@media (min-width:768px){
 .hero-c .body{grid-template-columns:minmax(0,1fr) 230px;column-gap:28px;align-items:start}
 .hero-c .body>*{grid-column:1}
 .hero-c .body>.ch-photo{grid-column:2;grid-row:1/span 4;order:0;margin:8px 0 0;max-width:none}
 .hero-c .ch-photo img{height:auto;aspect-ratio:1/1.05;object-position:62% 10%;transform:rotate(1.8deg)}
}
/* 空の状態：コルクボードの絵と一言 */
.eb[hidden]{display:none}
.eb,.empty.eb{display:grid;justify-items:center;gap:6px;text-align:center;padding:12px 8px 8px}
.eb-img{width:180px;height:auto;max-width:56%;margin:-12px 0 -10px}
.eb-t{margin:0;font:600 16px/1.7 var(--f-hand);color:var(--ink);max-width:24em}
.eb .btn,.eb .by{margin-top:6px}
.callout.eb{border:1px dashed var(--line);border-radius:6px;padding:14px 16px;background:transparent}
/* 迷子（404）・応募完了 */
.art-top{display:block;margin:-8px auto -2px;height:auto}
.art-lost{width:min(240px,66%)}
.art-cheer{width:min(300px,80%)}
/* 運営について：紙に貼った名刺 */
/* ページの左右（PCの本文の外）だけ、ごく薄いコルクの繊維 */
@media (min-width:1100px){
 html{background:#EBE2CD}
 body:not([data-noside]){background-color:#EBE2CD;background-image:var(--noise),radial-gradient(rgba(120,80,40,.09) .9px,transparent 1.3px),radial-gradient(rgba(120,80,40,.07) .8px,transparent 1.2px);background-size:180px 180px,7px 7px,11px 13px;background-position:0 0,0 0,3px 5px}
 body:not([data-noside]) .wrap{background:var(--paper) var(--noise);min-height:100vh;box-shadow:0 0 0 1px rgba(220,207,184,.9),0 0 28px rgba(60,40,20,.1)}
}
"""


# 「▶ 遊ぶ」を押したらデータベースに記録する（フィードと同じ client_id を使う）
TRACK_JS = """<script>
// 対応していない端末で開いたら「遊ぶ」を灰色にして、押したら案内だけ出す（PC用はスマホで、スマホ用はPCで）
(function(){
 var dev=(matchMedia('(pointer:coarse)').matches&&Math.min(screen.width,screen.height)<820)?'sp':'pc', nm=function(p){return p==='pc'?'PC':'スマホ'}, sel='a[data-only]:not([data-only="'+dev+'"])';
 function mark(){ document.querySelectorAll(sel).forEach(function(a){ a.classList.add('off'); a.setAttribute('aria-disabled','true'); a.style.cssText+=';background:#8a8580;color:#f1ede6;box-shadow:0 3px 0 #5f5a55' }) }
 if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',mark); else mark();
 document.addEventListener('click',function(ev){
  var a=ev.target.closest&&ev.target.closest(sel); if(!a) return;
  ev.preventDefault(); ev.stopImmediatePropagation();
  var m=document.getElementById('pcOnlyMsg');
  if(!m){ m=document.createElement('p'); m.id='pcOnlyMsg'; m.setAttribute('role','status'); m.style.cssText='margin:8px 0 0;padding:8px 12px;background:var(--karashi-soft,#F8E6B0);color:var(--ink,#2A241E);border-radius:4px;font-weight:700'; a.insertAdjacentElement('afterend',m) }
  var n=nm(a.dataset.only); m.textContent='これは'+n+'用のゲームだよ！'+n+'でこのページを開いて遊んでね';
 },true);
})();
document.addEventListener('click',function(ev){
 var a=ev.target.closest&&ev.target.closest('a[data-play]'); if(!a) return;
 try{
  var cid=JSON.parse(localStorage.getItem('tpb:cid')||'""');
  if(!cid){cid=(crypto.randomUUID?crypto.randomUUID():String(Math.random()).slice(2)+Date.now());localStorage.setItem('tpb:cid',JSON.stringify(cid))}
  var played=JSON.parse(localStorage.getItem('tpb:played')||'[]'), fresh=played.indexOf(a.dataset.play)<0; if(fresh){played.push(a.dataset.play);localStorage.setItem('tpb:played',JSON.stringify(played))}
  // 今日のミッション：ダウンロード型は公開ページを開いたら達成。ほかの外のタブは、戻ってきて20秒以上たっていたら
  if(window.TPB&&TPB.pcl) TPB.pcl.played(a.dataset.play);
  var M=window.TPB&&TPB.mission; if(M){ if(a.dataset.dl) M.dlOpened(a.dataset.play,fresh); else M.externalStart(a.dataset.play,fresh) }
  fetch('""" + SB_URL + """/rest/v1/game_events',{method:'POST',keepalive:true,headers:{apikey:'""" + SB_KEY + """','Content-Type':'application/json',Prefer:'return=minimal'},body:JSON.stringify({game_slug:a.dataset.play,kind:'play',client_id:cid})}).catch(function(){});
 }catch(e){}
});
</script>"""


# R18作品のページは、年齢を確認するまで中身を隠す（確認は端末に保存して、次からは聞かない）
AGE_GATE = """<div id="ageGate" style="position:fixed;inset:0;z-index:100;background:#120d10;display:grid;place-items:center;padding:20px">
<div style="max-width:420px;width:100%;background:#1f171b;border:1px solid #3a2a31;border-radius:16px;padding:22px;display:grid;gap:12px;color:#f3eef0;text-align:center">
<b style="font-size:40px;color:#f07890;line-height:1">R18</b>
<b style="font-size:18px">18歳以上向けの作品です</b>
<p style="margin:0;color:#c9b8c0;font-size:14px">あなたは18歳以上ですか？</p>
<button type="button" id="ageYes" style="border:0;border-radius:12px;padding:12px;font-weight:700;background:#f07890;color:#2a0d15;cursor:pointer;font-size:15px">はい（表示する）</button>
<a href="../../list.html" style="color:#c9b8c0;font-size:14px">いいえ（作品一覧に戻る）</a>
</div></div>
<script>
(function(){try{if(JSON.parse(localStorage.getItem('tpb:age18')||'false')){document.getElementById('ageGate').remove();return}}catch(e){}
document.getElementById('ageYes').onclick=function(){try{localStorage.setItem('tpb:age18','true')}catch(e){};document.getElementById('ageGate').remove()};})();
</script>
"""


OFFLINE_HTML = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#F6F1E7">
<meta name="robots" content="noindex">
<title>つながっていません｜テストプレイ部</title>
<style>
html,body{margin:0;height:100%}
body{display:grid;place-items:center;padding:24px;background:#F6F1E7;color:#2A241E;font-family:"Noto Sans JP","Hiragino Sans","Yu Gothic",system-ui,sans-serif;line-height:1.7}
main{max-width:380px;display:grid;gap:14px;text-align:center;justify-items:center}
h1{margin:0;font-size:20px}p{margin:0;font-size:15px}
button{font:inherit;font-size:16px;font-weight:700;min-height:48px;padding:8px 28px;border:0;border-radius:6px;background:#C8401F;color:#fff;box-shadow:0 3px 0 #8E2C14;cursor:pointer}
button:active{transform:translateY(3px);box-shadow:none}
</style>
</head>
<body>
<main>
<h1>つながっていません</h1>
<p>電波のいいところで、もう一度ひらいてね。</p>
<button type="button" onclick="location.reload()">再読み込み</button>
</main>
</body>
</html>
"""


# ---- 守り：読み込んでよい場所を決める（Content-Security-Policy）。書き換えられたスクリプトがあっても、外へ送れない・外のスクリプトを読めない
SB_HOST = "https://jwrzqaxuvmdbroemenng.supabase.co"
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline'",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    f"img-src 'self' data: blob: https:",
    f"media-src 'self' blob: {SB_HOST}",
    f"connect-src 'self' blob: data: {SB_HOST} wss://jwrzqaxuvmdbroemenng.supabase.co",
    "frame-src 'self' https:",
    "worker-src 'self'",
    "manifest-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
])
SECURITY_META = (f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n'
                 '<meta name="referrer" content="strict-origin-when-cross-origin">')


def inject_security_meta(path):
    """手で書いたページにも同じ守りを入れる（なければ charset の直後に。あれば最新に置きかえる）"""
    s = path.read_text(encoding="utf-8")
    pat = re.compile(r'<meta http-equiv="Content-Security-Policy"[^>]*>\n<meta name="referrer"[^>]*>')
    if pat.search(s):
        s2 = pat.sub(lambda m: SECURITY_META, s, count=1)
    else:
        s2 = s.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n' + SECURITY_META, 1)
    if s2 != s:
        path.write_text(s2, encoding="utf-8")


# ---- 言語：英語の辞書（src/i18n_en.txt「日本語 ⇒ English」）から assets/i18n.js を作り、全ページの head に入れる
def build_i18n():
    d = {}
    for line in (ROOT / "src/i18n_en.txt").read_text(encoding="utf-8").splitlines():
        if " ⇒ " not in line:
            continue
        ja, en = line.split(" ⇒ ", 1)
        d[ja.strip()] = en.strip()
    core = (ROOT / "src/i18n_core.js").read_text(encoding="utf-8")
    js = core.replace("__DICT__", json.dumps(d, ensure_ascii=False).replace("</", "<\\/"))
    (ROOT / "assets/i18n.js").write_text(js, encoding="utf-8")


def inject_i18n(path):
    s = path.read_text(encoding="utf-8")
    rel = path.relative_to(ROOT).as_posix()
    if rel == "404.html":
        src = BASE + "/assets/i18n.js"
    elif rel.startswith("games/"):
        src = "../../assets/i18n.js"
    else:
        src = "assets/i18n.js"
    ver = hashlib.sha1((ROOT / "assets/i18n.js").read_bytes()).hexdigest()[:8]
    tag = f'<script src="{src}?v={ver}"></script>'
    s = re.sub(r'\n<script src="[^"]*assets/i18n\.js(\?v=[0-9a-f]+)?"></script>', "", s)
    s2 = re.sub(r'(<meta name="referrer"[^>]*>)', lambda m: m.group(1) + "\n" + tag, s, count=1)
    if s2 != s or tag in s:
        path.write_text(s2, encoding="utf-8")


def page(title, desc, url, image, body, prefix):
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
{SECURITY_META}
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="テストプレイ部">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url)}">
<meta property="og:image" content="{e(image)}">
<meta name="twitter:card" content="summary_large_image">{'<meta name="robots" content="noindex">' if 'id="ageGate"' in body else ''}
<meta name="theme-color" content="#F6F1E7">
<link rel="icon" type="image/png" sizes="32x32" href="{prefix}assets/icon-32.png">
<link rel="icon" type="image/png" sizes="192x192" href="{prefix}assets/icon-192.png">
<link rel="apple-touch-icon" href="{prefix}assets/icon-180.png">
<link rel="manifest" href="{prefix}manifest.webmanifest">
<meta name="application-name" content="テストプレイ部">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="テストプレイ部">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Klee+One:wght@600&family=M+PLUS+Rounded+1c:wght@700;800&family=Noto+Sans+JP:wght@400;500;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{prefix}assets/style.css">
<link rel="stylesheet" href="{prefix}assets/side.css">
</head>
<body>
{body}
{TRACK_JS}
<script src="{prefix}assets/vendor/supabase-2.119.2.js" defer></script>
<script src="{prefix}assets/data.js" defer></script>
<script src="{prefix}assets/tpb.js" defer></script>
<script src="{prefix}assets/pwa.js" defer></script>
<script src="{prefix}assets/mission.js" defer></script>
</body>
</html>
"""


def play_btn(g, pre="../../", cls="btn big"):
    """作品ページの「遊ぶ」。このサイトの中のゲームは、枠つきのプレイヤーを開くトップへ。外のサイトのゲームは別タブで開く。"""
    label = f"▶ 遊ぶ{'（' + e(g['minutes']) + '）' if g.get('minutes') else ''}"
    pc = f' data-only="{g["platform"]}"' if g.get("platform") in ("pc", "sp") else ""
    if is_download(g):
        # ダウンロード型：新しいタブで公開ページ。押したことは記録する（data-play）。遊べたかは、次にサイトを開いたときに聞く（data-dl）
        return f'<a class="{cls}" data-play="{e(g["slug"])}" data-dl="1"{pc} href="{e(g["play"])}" target="_blank" rel="noopener">⬇ 公開ページへ（ダウンロード）</a>'
    if embed_src(g):
        return f'<a class="{cls}"{pc} href="{pre}?g={e(g["slug"])}&amp;play=1">{label}</a>'
    if re.match(r"https?:", g.get("play", "")):
        # 作者のページに新しいタブで送る（↗ で外に出ることがわかるように）
        return f'<a class="{cls}" data-play="{e(g["slug"])}"{pc} href="{e(g["play"])}" target="_blank" rel="noopener" title="{e(page_host(g))} で開きます">{label} ↗</a>'
    return f'<a class="{cls}"{pc} href="{pre}?g={e(g["slug"])}&amp;play=1">{label}</a>'


def page_host(g):
    """作者のページのホスト名（tazarosu.itch.io など）"""
    m = re.match(r"https://([^/?#:@]+)", g.get("play", ""))
    return m.group(1) if m else ""


def author_page_link(g):
    """サイトの中で遊ぶ作品にも、作者のページ（itch.io など）へのリンクを出す。宣伝・フォロー・応援はそちらで"""
    if is_download(g) or not embed_src(g) or not page_host(g):
        return ""
    return (f'<p class="authorpage">作者のページ：<a href="{e(g["play"])}" target="_blank" rel="noopener">{e(page_host(g))} ↗</a>'
            f'<small>フォローや応援は、こちらから</small></p>')


def discord_link(g, prefix=""):
    # 感想はサイトの感想シートで送る（フィードの該当作品を開いてシートを出す）
    return f'<a class="btn ghost" id="fbBtn" href="{prefix}./#fb-{e(g["slug"])}" data-slug="{e(g["slug"])}">感想を送る</a>'



def minute_bucket(m):
    """遊ぶ時間の目安を、一覧の絞り込み用に short（〜1分）／mid（1〜3分）／long（3分〜）に分ける"""
    m = m or ""
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", m)]
    if not nums:
        return ""
    if "秒" in m and "分" not in m:
        return "short"
    hi = max(nums)
    if hi <= 1:
        return "short"
    if nums[0] >= 3:
        return "long"
    return "mid"


def card(g, prefix):
    """まとめ用の小さいカード（YouTubeのホームのように、画像・タイトル・作者・数字だけ）"""
    slug = e(g["slug"])
    sub = " ・ ".join(x for x in (g.get("genre", ""), PLATFORM.get(g.get("platform"), "")) if x)
    subhtml = ' ・ '.join(f'<span style="white-space:nowrap">{e(x)}</span>' for x in (g.get("genre", ""), PLATFORM.get(g.get("platform"), "")) if x)
    marks = ''.join(x for x in (f'<span class="mk-sz">{e(size_text(g))}</span>' if size_text(g) else '', '<span class="mk-fast">すぐ遊べる</span>' if is_fast(g) else '') if x)
    thumb = g.get("thumb")
    img = (f'<img class="media shot" style="--tb:{e(g.get("bg") or "#0b0e13")}" src="{prefix}{e(thumb)}" alt="" loading="lazy">' if thumb
           else f'<img class="media" src="{cover_src(g, prefix)}" alt="" loading="lazy">')
    return f"""<article class="tile" data-added="{e(g.get('added',''))}" data-slug="{slug}" data-genre="{e(g.get('genre',''))}" data-min="{minute_bucket(g.get('minutes'))}" data-check="{e(g.get('check',''))}" data-plat="{e(g.get('platform','both'))}" data-fast="{1 if is_fast(g) else 0}">
<a class="thumb" href="{prefix}./?g={slug}" aria-label="{e(g['title'])}をショートで見る"{f' data-clip="{prefix}{e(g["clip"])}"' if g.get('clip') and not is_r18(g) else ''}>{img}{f'<span class="rate rate-{e(g["rating"])}">{RATING[g["rating"]]}</span>' if g.get("rating") in RATING else ''}{f'<span class="dur">{e(g["minutes"])}</span>' if g.get('minutes') else ''}</a>
<div class="meta2">
{by_html(g, prefix, 36, "av-link", True)}
<div class="meta">
<a class="t" href="{prefix}games/{slug}/">{e(g['title'])}</a>
<div class="by byl">{by_html(g, prefix)}</div>
<div class="by sub">{subhtml}</div>
{f'<div class="by marks">{marks}</div>' if marks else ''}
<div class="by" data-stats="{slug}"></div>
</div>
<button class="tpb-kebab" type="button" data-menu="{slug}" aria-label="{e(g['title'])} のメニュー" aria-haspopup="menu">⋮</button>
</div>
</article>"""


def pick_html(g, hidden):
    """今日のおすすめ（大きい1本）。全作品ぶんを描いて、list.html の script がショートと同じ基準で1本だけ出す"""
    slug = e(g["slug"])
    thumb = g.get("thumb")
    img = (f'<img class="media shot" style="--tb:{e(g.get("bg") or "#0b0e13")}" src="{e(thumb)}" alt="" loading="lazy">' if thumb
           else f'<img class="media" src="{cover_src(g, "")}" alt="" loading="lazy">')
    sub = " ・ ".join(x for x in (g.get("genre", ""), PLATFORM.get(g.get("platform"), ""), g.get("minutes", "")) if x)
    q = g.get("question") or ""
    return f"""<article class="pick" data-slug="{slug}"{' hidden' if hidden else ''}>
<div class="pick-ph"><a class="thumb" href="./?g={slug}" aria-label="{e(g['title'])}をショートで見る"{f' data-clip="{e(g["clip"])}"' if g.get('clip') and not is_r18(g) else ''}>{img}</a></div>
<div class="pick-tx">
<p class="pick-lb">きょうのおすすめ</p>
<h2 class="pick-t"><a href="games/{slug}/">{e(g['title'])}</a></h2>
<p class="pick-by">{by_html(g, "", 28, "av-link", True)}<span>{by_html(g, "")}</span></p>
<p class="pick-one">{e(g.get('oneliner', ''))}</p>
{f'<p class="pick-sub">{e(sub)}</p>' if sub else ''}
{f'<div class="pick-q"><b>作者が確かめたいこと</b><span>{e(q)}</span></div>' if q else ''}
<div class="row">{play_btn(g, "./", "btn big")}</div>
</div>
</article>"""


def build():
    games = json.loads((ROOT / "games.json").read_text(encoding="utf-8"))
    for g in games:
        if g.get("play_kind") not in (None, "browser", "download"):
            raise SystemExit(f"{g['slug']}: play_kind は browser か download にしてください")
        # 守り：このサイトと同じ場所（play/）に置けるのは運営のゲームだけ。ほかの人のゲームを同じ場所に置くと、
        # そのゲームの中のスクリプトが、ログイン中の人の情報を読めてしまう。itch.io や自分の github.io に置いてもらう
        if str(g.get("play", "")).startswith("play/") and g.get("creator") != "unei":
            raise SystemExit(f"{g['slug']}: ほかの人のゲームは play/ に置けません。itch.io などの公開ページを play に書いてください")
        if g.get("open") not in (None, "site", "page"):
            raise SystemExit(f"{g['slug']}: open は site か page にしてください")
        if g.get("embed") and not EMBED_RE.match(g["embed"]):
            raise SystemExit(f"{g['slug']}: embed は https://itch.io/embed-upload/数字 の形にしてください")
        if is_download(g) and not g.get("platform"):
            g["platform"] = "pc"   # ダウンロード型は PC 扱い
        if embed_src(g):
            g["inpage"] = embed_src(g)   # フィード・メニューの JS が、サイトの中のプレイヤー（iframe）で開く先として使う
    # 一覧のサムネイル：shots/<slug>.png（ゲーム画面）があればそれを使う（OG画像は文字が小さくて、一覧では読めないため）。R18は共通の表紙
    for g in games:
        if not is_r18(g) and (ROOT / f"shots/{g['slug']}.png").exists():
            g["thumb"] = f"shots/{g['slug']}.png"
    (ROOT / "assets").mkdir(exist_ok=True)
    (ROOT / "assets/style.css").write_text(CSS.strip() + "\n" + (ROOT / "src/style_v2.css").read_text(encoding="utf-8"), encoding="utf-8")
    WALL = wall_items(games)
    make_site_og(ROOT / "og/site.png")
    make_site_og(ROOT / "og/site_en.png", "en")
    make_en_entry(BASE.rstrip("/"))
    checks = sorted({g.get("check") for g in games if g.get("check")})

    for g in games:
        (make_r18_og if is_r18(g) else make_og)(g, ROOT / f"og/{g['slug']}.png")
        hl = "".join(f"<li>{e(h)}</li>" for h in g.get("highlights", []))
        body = (AGE_GATE if is_r18(g) else "") + f"""<div class="wrap">
<header class="bar"><a class="brand" href="../../"><img src="../../assets/icon-192.png" alt="" width="32" height="32">テストプレイ部</a><span class="brand-tag" aria-hidden="true">作る人どうしで、遊び合う部室</span><span class="bar-r"><a class="ghost-link" href="../../list.html">ほかの作品を見る</a><span data-me></span></span></header>
<main class="gamepage">
<p class="lead site-lead">みんなのゲームを5分でつまみ食い。遊ぶのは登録なし</p>
<article class="card">
{media_html(g, '../../')}
<div class="body">
<div class="meta2"><h1 style="flex:1">{e(g['title'])}</h1><button class="tpb-kebab" type="button" data-menu="{e(g['slug'])}" data-in-page aria-label="{e(g['title'])} のメニュー" aria-haspopup="menu">⋮</button></div>
<div class="byrow">{by_html(g, '../../', 32, "by-chip")}{f' <a class="by" href="https://x.com/{e(g["x"].lstrip("@"))}">@{e(g["x"].lstrip("@"))}</a>' if g.get('x') else ''}</div>
<p class="one">{e(g['oneliner'])}</p>
<div class="row" id="actRow">{play_btn(g)}{discord_link(g, '../../')}<a class="btn ghost" href="../../?g={e(g['slug'])}">ショートで見る</a></div>{author_page_link(g)}
{NEED_PLAY_HTML}
<div class="chips">{chips_html(g)}</div>
{f'<div><b>見どころ</b><ul class="hl">{hl}</ul></div>' if hl else ''}
{f'<div class="by">操作：{e(g["controls"])}</div>' if g.get('controls') else ''}
{f'<div class="q"><b>作者が確かめたいこと</b>{e(g["question"])}</div>' if g.get('question') else ''}
{ask_html(g)}
{''.join(f'<div class="upd"><b>感想でアップデート（{e(u["date"])}）</b>{e(u["text"])}</div>' for u in g.get('updates', []))}
<div id="updLog" class="updlog" hidden><b>アップデート履歴</b><ol></ol></div>
</div>
</article>
<section class="card" id="fiCard" hidden><div class="body"><h2>第一印象（動画を見た人）</h2><p class="by">遊ぶ前に、ショートの動画を見て「遊んでみたい？」に答えた人の数です。感想とは別のものです。</p><div id="fiBox"></div></div></section>
<section class="card"><div class="body"><h2>みんなの感想</h2><div id="fbsum" class="by"></div><div id="react" class="by"></div><div id="fb" class="fblist">読み込み中…</div></div></section>
</main>
<footer><a href="../../list.html">← 作品一覧に戻る</a><a href="../../privacy.html">集める情報と使い道</a><a href="../../terms.html">利用規約</a></footer>
</div>
<script>
// アップデート履歴（026）：作者の報告を運営が「履歴にのせる」としたもの。新しい順
(function(){{ const box=document.getElementById('updLog'); if(!box||!window.fetch) return;
  fetch('{SB_URL}/rest/v1/rpc/game_updates_list',{{method:'POST',headers:{{apikey:'{SB_KEY}','Content-Type':'application/json'}},body:JSON.stringify({{p_slug:'{g['slug']}'}})}})
   .then(r=>r.ok?r.json():[]).then(list=>{{ if(!Array.isArray(list)||!list.length) return; const ol=box.querySelector('ol');
     list.forEach(u=>{{ const li=document.createElement('li'); const h=document.createElement('b'); h.textContent=u.date+(u.version?'　'+u.version:''); const p=document.createElement('span'); p.textContent=u.body; li.append(h,p); ol.append(li) }}); box.hidden=false }}).catch(()=>{{}}) }})();
</script>
<script>
(function(){{
 // 遊んでいない人には「▶ 遊ぶ」が主ボタン。「感想を送る」は弱く見せ、押したらその場で「先に遊んでみてね」を出す
 const slug='{g['slug']}', fb=document.getElementById('fbBtn'), dlg=document.getElementById('needPlay'), play=document.querySelector('#actRow .btn.big');
 let played=[]; try{{ played=JSON.parse(localStorage.getItem('tpb:played')||'[]') }}catch(e){{}}
 let sent=[]; try{{ sent=JSON.parse(localStorage.getItem('tpb:sent')||'[]') }}catch(e){{}}
 const did=played.indexOf(slug)>=0||sent.indexOf(slug)>=0;
 if(!fb||did) return;
 fb.classList.add('weak');
 fb.addEventListener('click',function(ev){{ if(!dlg||!dlg.showModal) return; ev.preventDefault(); dlg.showModal(); dlg.querySelector('[data-a=play]').focus() }});
 if(dlg) dlg.addEventListener('click',function(ev){{
  const b=ev.target.closest('button'); if(ev.target===dlg){{ dlg.close(); return }} if(!b) return;
  const a=b.dataset.a; dlg.close();
  if(a==='play'&&play) play.click(); else if(a==='write') location.href=fb.getAttribute('href').replace('#fb-','#fbf-');
 }});
}})();
addEventListener('load',()=>{{ if(!window.TPB||!TPB.fi) return; TPB.fi.public('{g['slug']}').then(d=>{{ if(!d||!d.total) return; const x=TPB.fi.summaryEl(d); if(!x) return; document.getElementById('fiBox').append(x); document.getElementById('fiCard').hidden=false }}) }});
(async function(){{
 const box=document.getElementById('fb'), sum=document.getElementById('fbsum');
 // 👍と🤔の理由（だれが押したかは出さない。「好みのジャンルじゃない」は作品の評価ではないので出さない）
 fetch('{SB_URL}/rest/v1/rpc/game_stats',{{method:'POST',headers:{{apikey:'{SB_KEY}','Content-Type':'application/json'}},body:'{{"since_days":3650}}'}})
  .then(r=>r.ok?r.json():[]).then(rows=>{{const x=(rows||[]).find(r=>r.game_slug==='{g['slug']}'); if(!x||(x.plays||0)+(x.feedbacks||0)<10) return;
   const t=[]; if(x.plays) t.push('遊んだ人 '+x.plays+'人'); if(x.likes) t.push('いいね '+x.likes);
   const nn=(x.feedbacks||0)+(x.likes||0)+(x.hmms||0); if(nn>=5) t.push('遊びたい度（めやす） '+Math.round(((x.again_much||0)+0.5*(x.again_some||0)+(x.likes||0)+1.5)/(nn+3)*100)+'%');
   const why=[['操作がわかりにくい',x.hmm_controls],['重い・うまく動かない',x.hmm_heavy],['おもしろさがわからなかった',x.hmm_fun]].filter(a=>a[1]>0).map(a=>a[0]+' '+a[1]+'人');
   if(why.length) t.push('うーん：'+why.join('、'));
   document.getElementById('react').textContent=t.join(' ・ ');}}).catch(()=>{{}});
 const esc=t=>String(t??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}})[c]);
 try{{
  const r=await fetch('{SB_URL}/rest/v1/feedback?select=again,reach,stop_at,good,bad,answer,free,is_dev,liked_by_dev,created_at&game_slug=eq.{g['slug']}&order=created_at.desc&limit=100',{{headers:{{apikey:'{SB_KEY}'}}}});
  const rows=await r.json();
  if(!Array.isArray(rows)||!rows.length){{box.innerHTML='<div class="eb"><p class="eb-t">まだ感想はありません。遊んだら、ひとこと送ってみてね</p></div>';return}}
  const much=rows.filter(x=>x.again==='すごく遊びたい').length, end=rows.filter(x=>x.reach==='最後まで').length;
  sum.textContent=rows.length<5?rows.length+'件（5件たまると、割合も出します）':rows.length+'件 ・ 「すごく遊びたい」'+Math.round(much/rows.length*100)+'% ・ 最後まで遊んだ '+Math.round(end/rows.length*100)+'%';
  box.innerHTML=rows.map(x=>'<div class="fbitem"><div class="fbh">'+(x.liked_by_dev?'<span class="chip check">作者のいいね</span> ':'')+(x.is_dev?'<span class="chip">開発者</span> ':'')+'<b>'+esc(x.again)+'</b> ・ '+esc(x.reach)+(x.stop_at?'（'+esc(x.stop_at)+'）':'')+'</div>'+(x.good.length?'<div>よかった：'+x.good.map(esc).join('、')+'</div>':'')+(x.bad.length?'<div>気になった：'+x.bad.map(esc).join('、')+'</div>':'')+(x.answer?'<div>作者の質問への答え：'+esc(({{'◎ できた':'はい','○ だいたい':'まあまあ','△ いまいち':'いいえ'}})[x.answer]||x.answer)+'</div>':'')+(x.free?'<p>'+esc(x.free)+'</p>':'')+'<div class="by">'+new Date(x.created_at).toLocaleDateString('ja-JP')+'</div></div>').join('');
 }}catch(e){{box.textContent='感想を読み込めませんでした'}}
}})();
</script>"""
        out = ROOT / f"games/{g['slug']}/index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page(f"{g['title']}｜テストプレイ部", g["oneliner"], f"{BASE}/games/{g['slug']}/",
                            f"{BASE}/og/{g['slug']}.png", body, "../../"), encoding="utf-8")

    genres = []
    for g in games:
        if g.get("genre") and g["genre"] not in genres:
            genres.append(g["genre"])
    gfilters = '<button type="button" aria-pressed="true" data-g="">すべて</button>' + "".join(
        f'<button type="button" aria-pressed="false" data-g="{e(x)}">{e(x)}</button>' for x in genres)
    cfilters = '<button type="button" aria-pressed="true" data-f="">すべて</button>' + "".join(
        f'<button type="button" aria-pressed="false" data-f="{e(c)}">{e(c)}</button>' for c in checks)
    cards = "\n".join(card(g, "") for g in reversed(games))
    pickable = [g for g in games if not is_r18(g)]
    dflt = int(time.time() // 86400) % len(pickable) if pickable else 0
    picks = "\n".join(pick_html(g, i != dflt) for i, g in enumerate(pickable))
    pick_data = json.dumps([{"slug": g["slug"], "title": g["title"], "genre": g.get("genre", ""), "check": g.get("check", ""), "added": g.get("added", ""), "platform": g.get("platform") or ("pc" if g.get("play_kind") == "download" else "both"), "play_kind": g.get("play_kind", "")} for g in pickable], ensure_ascii=False)
    recruit = ('<p class="ib-r"><a class="ib-neta" href="./creators.html#neta">ネタ帳にもどうぞ</a><span>最初の1本は投稿無料</span><a href="./submit.html">応募する <span aria-hidden="true">→</span></a></p>' if all_sample(games) else "")
    body = f"""<div class="wrap wide">
<header class="bar"><a class="brand" href="./"><img src="assets/icon-192.png" alt="" width="32" height="32">テストプレイ部</a><span class="brand-tag" aria-hidden="true">作る人どうしで、遊び合う部室</span><span class="bar-r"><a class="ghost-link hide-sm" href="./creators.html">作る人へ</a><a class="btn ghost" href="./">▶ ショート</a><span data-me></span></span></header>
<h1 class="sr">テストプレイ部の作品一覧</h1>
<section class="board" aria-label="部室の掲示板">
<div class="pickcol">{picks}</div>
<div class="bside" id="bside" hidden>
<aside class="bucho" id="bucho" aria-labelledby="buchoH" hidden><h2 id="buchoH" class="sh">部長のひとこと</h2><p class="bucho-t" id="buchoT"></p><p class="bucho-d" id="buchoD"></p></aside>
<section class="recent" id="recent" aria-labelledby="recentH" hidden><h2 id="recentH" class="sh">最近とどいた感想</h2><ul class="recent-l" id="recentL"></ul></section>
</div>
</section>
<div class="infobar" role="note"><div data-ms-band></div>{recruit}</div>
<button type="button" class="pclband" id="pclBand" aria-pressed="false" hidden></button>
<div class="fbar"><button type="button" class="ftoggle" id="fToggle" aria-expanded="false" aria-controls="fwrap">絞り込む <span aria-hidden="true">▾</span></button><span class="fsum" id="fSum" aria-live="polite"></span></div>
<div class="fwrap" id="fwrap">
<div class="fgroup fg-g"><span class="flabel" id="lbG">ジャンル</span><nav class="filters" aria-labelledby="lbG">{gfilters}</nav></div>
<button type="button" class="fol-chip" id="fFol" aria-pressed="false" hidden>フォロー中の作者</button>
<button type="button" class="fol-chip" id="fFast" aria-pressed="false">スマホですぐ遊べる</button>
<div class="fmore"><button type="button" id="fMore" aria-expanded="false" aria-controls="fpop" aria-haspopup="true">絞り込み <span class="fn" id="fN" aria-hidden="true"></span><span aria-hidden="true">▾</span></button>
<div class="fpop" id="fpop" role="group" aria-label="絞り込み">
<div class="fgroup fg-m"><span class="flabel" id="lbM">遊ぶ時間</span><nav class="filters" aria-labelledby="lbM"><button type="button" aria-pressed="true" data-m="">すべて</button><button type="button" aria-pressed="false" data-m="short">〜1分</button><button type="button" aria-pressed="false" data-m="mid">1〜3分</button><button type="button" aria-pressed="false" data-m="long">3分〜</button></nav></div>
<div class="fgroup fg-p"><span class="flabel" id="lbP">端末</span><nav class="filters" aria-labelledby="lbP"><button type="button" aria-pressed="true" data-p="">どの端末でも</button><button type="button" aria-pressed="false" data-p="pc">PCで遊べる</button><button type="button" aria-pressed="false" data-p="sp">スマホで遊べる</button></nav></div>
<div class="fgroup fg-c"><span class="flabel" id="lbC">作者が見てほしい点</span><nav class="filters" aria-labelledby="lbC">{cfilters}</nav></div>
<div class="fpop-foot"><button type="button" id="fPopReset">条件をリセット</button><span>Esc で閉じる</span></div>
</div></div>
</div>
<div class="fchips" id="fChips" aria-live="polite"></div>
<h2 class="sh sh-list">作品一覧 <small>{len(games)}作品</small></h2>
<main id="list" class="grid">
{cards}
</main>
<div class="empty eb" id="empty" hidden><p class="eb-t">この条件の作品はありません。条件を外して、ほかの作品を見てみよう。</p><button type="button" class="btn" id="fReset" style="min-height:44px">条件をリセット</button></div>
<footer><span>遊ぶのは登録なし。感想を書くときだけログイン</span><span>{len(games)}作品</span><a href="./creators.html">作品を載せたい人へ</a><a href="./me.html">マイページ</a><a href="./privacy.html">集める情報と使い道</a><a href="./terms.html">利用規約</a><a href="./dev.html">開発者ページ</a></footer>
</div>
<script>
let F='',P='',G='',M='',FOL=false,FOLSET=null,FAST=false,PCL=null;
// 遊んだ人・感想の数（YouTubeの再生回数のように表示）
fetch('{SB_URL}/rest/v1/rpc/game_stats',{{method:'POST',headers:{{apikey:'{SB_KEY}','Content-Type':'application/json'}},body:'{{"since_days":3650}}'}})
 .then(r=>r.ok?r.json():[]).then(rows=>{{(rows||[]).forEach(x=>{{const el=document.querySelector('[data-stats="'+x.game_slug+'"]');if(!el)return;if((x.plays||0)+(x.feedbacks||0)<10)return;const t=[];if(x.plays)t.push('遊んだ人 '+x.plays+'人');if(x.feedbacks)t.push('感想 '+x.feedbacks+'件');el.textContent=t.join(' ・ ')}})}}).catch(()=>{{}});
function apply(){{let n=0;document.querySelectorAll('#list .tile').forEach(c=>{{const pl=c.dataset.plat;const okP=!P||pl==='both'||pl===P;const show=(!F||c.dataset.check===F)&&(!G||c.dataset.genre===G)&&(!M||c.dataset.min===M)&&okP&&(!FOL||(FOLSET&&FOLSET.has(c.dataset.slug)))&&(!FAST||c.dataset.fast==='1')&&(!PCL||PCL.has(c.dataset.slug));c.hidden=!show;if(show)n++;}});document.getElementById('empty').hidden=n>0;}}
document.querySelectorAll('.filters').forEach(n=>{{const f=()=>{{const o=n.scrollWidth>n.clientWidth+2;n.style.setProperty('--fl',o&&n.scrollLeft>4?'28px':'0px');n.style.setProperty('--fr',o&&n.scrollLeft+n.clientWidth<n.scrollWidth-4?'36px':'0px')}};n.addEventListener('scroll',f,{{passive:true}});addEventListener('resize',f);f()}});
const fT=document.getElementById('fToggle'),fW=document.getElementById('fwrap');
fT.addEventListener('click',()=>{{const o=fW.classList.toggle('open');fT.setAttribute('aria-expanded',String(o));fT.lastElementChild.textContent=o?'▴':'▾'}});
function sumF(){{const t=[];if(FOL)t.push('フォロー中の作者');if(FAST)t.push('スマホですぐ遊べる');if(PCL)t.push('スマホで入れた作品');document.querySelectorAll('.filters').forEach(n=>{{const b=n.querySelector('[aria-pressed="true"]');if(!b)return;const v=b.dataset.f||b.dataset.g||b.dataset.m||b.dataset.p||'';if(!v)return;const l=document.getElementById(n.getAttribute('aria-labelledby'));t.push((l?l.textContent+'：':'')+b.textContent)}});document.getElementById('fSum').textContent=t.length?'絞り込み中　'+t.join(' ・ '):'';drawChips()}}
// PC：選んでいる条件を小さなチップで並べる。×（チップ）を押すとその条件だけ外す。「絞り込み」ボタンには、ポップオーバーの中で選んでいる数を出す
function drawChips(){{const box=document.getElementById('fChips');box.replaceChildren();let k=0;
 document.querySelectorAll('.filters').forEach(n=>{{const b=n.querySelector('[aria-pressed="true"]');if(!b)return;const v=b.dataset.f||b.dataset.g||b.dataset.m||b.dataset.p||'';if(!v)return;
  if(n.closest('#fpop'))k++;
  const l=document.getElementById(n.getAttribute('aria-labelledby')),c=document.createElement('button');c.type='button';c.className='fchip';
  c.setAttribute('aria-label',(l?l.textContent+'：':'')+b.textContent+' の絞り込みを外す');c.append((l&&n.closest('#fpop')?l.textContent+'：':'')+b.textContent+' ');const x=document.createElement('span');x.setAttribute('aria-hidden','true');x.textContent='×';c.append(x);
  c.addEventListener('click',()=>{{n.querySelector('button').click();document.getElementById('fMore').focus()}});box.append(c)}});
 document.getElementById('fN').textContent=k?String(k):''}}
const fM=document.getElementById('fMore'),fP=document.getElementById('fpop');
function popSet(o){{fP.classList.toggle('open',o);fM.setAttribute('aria-expanded',String(o))}}
fM.addEventListener('click',e=>{{e.stopPropagation();popSet(!fP.classList.contains('open'))}});
document.addEventListener('click',e=>{{if(fP.classList.contains('open')&&!e.target.closest('.fmore'))popSet(false)}});
document.addEventListener('keydown',e=>{{if(e.key==='Escape'&&fP.classList.contains('open')){{popSet(false);fM.focus()}}}});
document.getElementById('fPopReset').addEventListener('click',()=>document.getElementById('fReset').click());
document.getElementById('fReset').addEventListener('click',()=>{{F=G=M=P='';FOL=false;FAST=false;PCL=null;document.getElementById('fFol').setAttribute('aria-pressed','false');document.getElementById('fFast').setAttribute('aria-pressed','false');pclBand();document.querySelectorAll('.filters').forEach(n=>{{n.querySelectorAll('button').forEach(x=>{{const v=x.dataset.f!==undefined?x.dataset.f:x.dataset.g!==undefined?x.dataset.g:x.dataset.m!==undefined?x.dataset.m:x.dataset.p;x.setAttribute('aria-pressed',String(v===''))}})}});apply();sumF()}});
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{{
 const nav=b.parentElement; nav.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
 if('f' in b.dataset)F=b.dataset.f; else if('g' in b.dataset)G=b.dataset.g; else if('m' in b.dataset)M=b.dataset.m; else P=b.dataset.p; apply(); sumF();
}}));
// フォロー中の作者の作品だけ（ログイン中で、1人以上フォローしているときだけチップを出す）
const fFol=document.getElementById('fFol');
fFol.addEventListener('click',()=>{{FOL=!FOL;fFol.setAttribute('aria-pressed',String(FOL));apply();sumF()}});
const fFast=document.getElementById('fFast');
fFast.addEventListener('click',()=>{{FAST=!FAST;fFast.setAttribute('aria-pressed',String(FAST));apply();sumF()}});
// PC：スマホで「PCで遊ぶ」に入れた作品が、まだ遊んでいないまま残っているとき、帯を出す。押すとその作品だけ並べる
let PCN=[];
function pclBand(){{const b=document.getElementById('pclBand');if(!b)return;b.hidden=!(PCN.length||PCL);b.textContent=PCL?'スマホで入れた作品だけ表示中（すべての作品にもどる）':'スマホで入れた作品 '+PCN.length+'本';b.setAttribute('aria-pressed',String(!!PCL))}}
document.getElementById('pclBand').addEventListener('click',()=>{{PCL=PCL?null:new Set(PCN);apply();sumF();pclBand()}});
addEventListener('load',()=>{{if(!(window.TPB&&TPB.pcl&&TPB.device==='pc'))return;TPB.pcl.pending().then(l=>{{PCN=l;pclBand()}})}});
addEventListener('load',()=>{{if(!(window.TPB&&TPB.follow))return;TPB.follow.mine().then(rows=>{{if(!rows||!rows.length)return;FOLSET=new Set(rows.map(r=>r.game_slug));fFol.hidden=false}})}});
</script>""" + LIST_JS.replace("__SB__", SB_URL).replace("__KEY__", SB_KEY).replace("__PICKS__", pick_data)
    (ROOT / "list.html").write_text(page("作品一覧｜テストプレイ部",
                                         "みんなのゲームを、5分でつまみ食い。遊んで、一言感想を送り合う場所。",
                                         f"{BASE}/list.html", f"{BASE}/og/site.png", body, ""), encoding="utf-8")

    # 作る人へ（作品を載せたい人向けの案内ページ）
    sample = next((g for g in games if g.get("updates")), games[0] if games else None)
    sample_link = f'<a href="./games/{e(sample["slug"])}/">{e(sample["title"])}の作品ページ</a>' if sample else "作品ページ"
    creators = f"""<div class="wrap">
<header class="bar"><a class="brand" href="./"><img src="assets/icon-192.png" alt="" width="32" height="32">テストプレイ部</a><span class="brand-tag" aria-hidden="true">作る人どうしで、遊び合う部室</span><span class="bar-r"><a class="btn ghost" href="./">▶ ショート</a><span data-me></span></span></header>
<main class="cols rside"><div class="maincol">
<section class="card hero-c">{wall_html(WALL, "")}<div class="body">
<p class="eyebrow">作品を載せたい人へ{" ・ いまは運営のお試し作品だけ。最初の作品を募集中です" if all_sample(games) else ""}</p>
<h1 data-headline><span class="hu-k">説明するより、</span><br>遊んでもらおう。</h1>
<ul class="checks why">
<li><b>遊んでもらえる</b>：学生でも社会人でも、趣味でも。小さく遊べる版を出すだけで、ほかの作り手が遊んでくれます。</li>
<li><b>感想がもらえる</b>：「もう一回遊びたい？」などの選ぶ質問と一言が、名前なしで届きます。</li>
<li><b>運営が必ず遊んで、感想を書く</b>：載った作品は、運営がかならず遊んで感想を送ります。まだ始めたばかりで部員は少ないぶん、一本一本をちゃんと見ます。</li>
<li><b>最初のメンバーとして、いっしょに広げる</b>：テストプレイ部は、まだできたばかりの小さな部室です。最初に来てくれた作り手と、どんな場所にしていくかを一緒に決めて、一緒に広げていきたいと思っています。ほしい機能や気になるところは、気軽に教えてください。</li>
<li><b>自分のゲームを宣伝できる</b>：「遊ぶ」を押した人を、itch.io や unityroom などの<b>自分のページに送れます</b>。閲覧数・フォロー・ウィッシュリストにつながります（サイトの中で遊んでもらう形も選べます。そのときも作品ページに自分のページへのリンクが出ます）。</li>
<li><b>数字が実績になる</b>：「面白いと思う」じゃなくて、「30人が遊んで、21人がもう一回やりたいと言った」と言えるようになります。ポートフォリオや企画書に、そのまま書けます。</li>
</ul>
<div class="lfhero"><b>最初の1本は投稿無料</b><span>はじめての応募は、ポイントなしで送れます。2本目からは30ポイント（感想を書くとたまります）。</span></div>
<div class="need"><b>必要なのは3つだけ</b><span>作品名 ・ 遊べるURL ・ 一言（何をするゲーム？）</span><small>完成していなくても大丈夫。最初の1面だけ、テスト部屋だけでもOKです。</small><small>ショートに出す動画か画像（動画60秒・50MBまで・任意。なければ運営が撮ります）</small></div>
<h2 class="flow-h">載るまでの流れ</h2>
<ol class="steps">
<li><b>応募フォームに3つを書いて送る</b><br>まだURLがない人は、<a href="#url">遊べるURLの作り方</a>へ。</li>
<li><b>運営が遊んでから、作品ページを作る</b><br>運営がひとりで見ているので、1週間ほどかかることがあります。1週間たっても載らなければ、Discordで声をかけてね。載ったらDiscordで紹介します。</li>
<li><b>数字と感想を見る</b><br><a href="./dev.html">開発者ページ</a>で、遊んだ人の数・遊んだ時間・感想が見られます。</li>
</ol>
<div class="row"><a class="btn" href="./submit.html">作品を応募する</a><a class="btn ghost" href="{e(DISCORD_INVITE)}" target="_blank" rel="noopener">Discordで声をかける</a></div>
</div></section>

<section class="card"><div class="body">
<h2>載せるとできること</h2>
<ul class="checks">
<li><b>遊べる作品ページ</b>：遊ぶボタン・動画・確かめたいことが1ページに。URLを1本貼るだけでポートフォリオになります</li>
<li><b>数字が自動で並ぶ</b>：遊んだ人の数、「また遊びたい」の割合、感想</li>
<li><b>テスト結果カード</b>：遊んだ人数・「もう一回やりたい」の割合・感想を1枚にまとめた公開ページ。画像で保存して、ポートフォリオや企画書に貼れます</li>
<li><b>直した記録が残る</b>：感想を読んで直すと「感想でアップデート」に残ります（例：{sample_link}）</li>
</ul>
<details class="mini"><summary>見本の画面を見る</summary>
<div class="shots">
<figure><button type="button" class="zoomb" aria-label="作品ページの見本を大きく見る"><img src="assets/guide/game.jpg" alt="作品ページの見本。動画、作った人、確かめたいこと、遊ぶボタンが並んでいる" loading="lazy" width="720" height="1280"></button><figcaption>作品ページ（数字は例です）</figcaption></figure>
<figure><button type="button" class="zoomb" aria-label="プロフィールの見本を大きく見る"><img src="assets/guide/profile.jpg" alt="プロフィールの見本。アイコン、名前、ひとこと、リンク、作品の一覧" loading="lazy" width="720" height="1280"></button><figcaption>プロフィール（数字は例です）</figcaption></figure>
<figure class="widefig"><button type="button" class="zoomb" aria-label="開発者ページの見本を大きく見る"><img src="assets/guide/dev.jpg" alt="開発者ページの見本。遊んだ人、遊んだ時間、どこで離れたか、感想の内わけがグラフで並ぶ" loading="lazy" width="1000" height="760"></button><figcaption>開発者ページ（数字は例です）。タップで大きく見られます</figcaption></figure>
</div></details>
</div></section>

<section class="card" id="neta"><div class="body">
<h2>ネタ帳にもどうぞ</h2>
<ul class="checks">
<li>ほかの作り手が、最初の30秒で何を見せているかが分かります</li>
<li>詰まったら、ほかの人の1面を遊んでみてください。説明の入れ方や最初の10秒の作り方で、差がつきます</li>
<li>感想を読むと、自分の作品に来そうな指摘が先に分かります</li>
</ul>
</div></section>

<section class="card"><div class="body folds">
<details class="fold" id="url"><summary>遊べるURLの作り方<small>タップでひらく</small></summary>
<p>「ダウンロードして遊ぶ」ではなく、<b>ブラウザで開いてすぐ遊べるURL</b>がおすすめです。遊ぶ人の数がまるで変わります。どれも無料です。</p>
<div class="ways">
<div class="way"><b>unityroom</b><span class="muted">Unityで作った人に。日本語でかんたん</span>
<ol><li>Unityで「WebGL」向けにビルドする（圧縮は Gzip にする）</li><li><a href="https://unityroom.com/" target="_blank" rel="noopener">unityroom</a>に登録して「ゲームを登録」</li><li>ビルドでできた4つのファイルをアップロード</li><li>公開して、ゲームのページのURLをコピー</li></ol></div>
<div class="way"><b>itch.io</b><span class="muted">Unity・Godot・GameMaker・ティラノなど何でも</span>
<ol><li>Web（HTML5）向けに書き出す</li><li>書き出したフォルダをZIPにする（index.html がいちばん上に来るように）</li><li><a href="https://itch.io/" target="_blank" rel="noopener">itch.io</a>で「Upload new project」→ 種類を「HTML」にしてZIPをアップロード</li><li>「This file will be played in the browser」にチェック</li><li>公開（Public）にして、ページのURLをコピー</li></ol></div>
<div class="way"><b>GitHub Pages</b><span class="muted">JavaScriptで作った人、GitHubを使っている人に</span>
<ol><li>index.html が入ったフォルダを、公開リポジトリにプッシュ</li><li>リポジトリの Settings → Pages を開く</li><li>「Deploy from a branch」で main を選んで保存</li><li>1〜2分待つと https://ユーザー名.github.io/リポジトリ名/ で遊べる</li></ol></div>
<div class="way"><b>そのほか</b><span class="muted">すでに置いてある人はそのURLでOK</span>
<ol><li>ふりーむ！・PLiCy・自分のサイトなど、ブラウザで遊べればどこでもOK</li><li>RPGツクールやティラノは「ブラウザ向け」に書き出す</li><li>Scratchは作品ページのURLをそのまま</li></ol></div>
</div>
<h3>うまくいかないとき</h3>
<ul>
<li><b>開いても真っ白</b>：ZIPのいちばん上に index.html があるか確かめる（フォルダの中にフォルダが入っていないか）</li>
<li><b>Unityで読み込みが止まる</b>：Player Settings の「Compression Format」を Gzip か Disabled にしてビルドし直す</li>
<li><b>重い・長い</b>：最初の1面だけ、テスト部屋だけの「小さい版」にする。200MB以下、読み込み30秒以内がめやす</li>
<li><b>スマホで動くかわからない</b>：わからなければ「PCのみ」で出してOK。あとから変えられます</li>
<li><b>URLがまだない</b>：Discordで聞いてくれれば、運営がいっしょに見ます</li>
</ul>
</details>
<details class="fold" id="points"><summary>ポイントのしくみ<small>タップでひらく</small></summary>
<p>テストプレイ部は、遊んで感想を送り合う場所です。ポイントは、ほかの人の作品に感想を送るとたまり、作品を応募するときに使います。</p>
<p class="lfp"><b>最初の1本は無料：</b>はじめての応募は、ポイントなしで送れます。ポイントがいるのは、2本目からです。見送りになったときは、無料がもう一度使えます。</p>
<h3>ためる</h3>
<ul class="checks">
<li>ログインして、<b>遊んだ作品</b>に、一言を<b>40字以上</b>（空白は数えません）で書いた感想を送ると、ポイントがつきます。</li>
<li>感想が少ない作品ほど多く：0〜2件の作品は <b>+10pt</b>、3〜9件は <b>+5pt</b>、10件以上は <b>+2pt</b>。</li>
<li>自分の作品、遊んでいない作品、同じ言葉のくり返しの感想には、つきません（感想は送れます）。</li>
<li>もらえるのは、1日 <b>50pt</b> までです。運営が感想を非表示にしたら、その分は取り消されます（表示に戻れば返ります）。</li>
</ul>
<h3>つかう</h3>
<ul class="checks">
<li>作品の応募：<b>30pt</b>（足りないときは、応募フォームにそう出ます）。見送りになったら返します。</li>
<li>載っている作品の<b>直しの依頼</b>：ポイントはいりません。</li>
</ul>
<p class="muted">数字（40字・50pt・30pt など）は、様子を見て運営が変えることがあります。いまのポイントは<a href="./me.html#pt">マイページ</a>で見られます。</p>
</details>
<details class="fold" id="mobile"><summary>スマホですぐ遊んでもらうには<small>タップでひらく</small></summary>
<p>スマホで遊ぶ人は、読み込みが長いと、ほとんどが待たずに閉じます。軽くすると、遊んでもらえる数が変わります。目安は<b>20MB以下</b>、できれば10MB以下（10MB以下で、スマホで遊べる作品には「すぐ遊べる」の印がつきます）。</p>
<h3>Unity（WebGL）を軽くするコツ</h3>
<ul>
<li><b>圧縮</b>：Player Settings → Publishing Settings の Compression Format を Brotli か Gzip にする。サーバーが対応していないと止まるので、unityroom や itch.io に置くときは Gzip が無難です</li>
<li><b>Code Optimization</b>：Disk Size（または Disk Size with LTO）にする。ビルドは遅くなるけれど、小さくなります</li>
<li><b>テクスチャ</b>：Max Size を 512 か 1024 に下げる。画面に小さくしか出ない絵は 256 でも十分。圧縮形式も確かめる</li>
<li><b>使わないパッケージを外す</b>：Package Manager の使っていないもの、Resources フォルダの使っていない素材を消す。ビルド後の Build Report で重いものを探せます</li>
<li><b>最初の1面だけの体験版</b>：全部入りより、1面だけで30秒〜1分遊べる小さい版を出す。気に入ってもらえたら、本編の公開ページを案内します</li>
<li>音楽は長いものを短くする、ステレオをモノラルにする、でも小さくなります</li>
</ul>
</details>
<details class="fold" id="planner"><summary>企画・プランナーの人へ<small>タップでひらく</small></summary>
<p>プログラムが書けなくても、企画の芯を遊んでもらえます。HTML で作った試作は、数KB〜数MBで、スマホですぐ遊べます。</p>
<ul>
<li>Twine、Bitsy、PICO-8、GDevelop や Construct の HTML5 書き出し、Scratch（TurboWarp Packager で HTML にする）、素の HTML/JS、どれでも大丈夫です</li>
<li>itch.io に HTML としてアップロードして「Embed game」の埋め込みコードを出し、応募フォームの「itch.io の埋め込みコード」に貼ると、このサイトの中で遊べます（ダウンロードもログインもいりません）</li>
<li>確かめたいことは、応募フォームの「企画の芯（ルール・アイデア）」を選んでください。ルール、手触り、1分で面白いか、を遊んでもらって確かめる場所として使ってほしいです。見た目や音が仮でも、大丈夫です</li>
</ul>
</details>
<details class="fold" id="faq"><summary>よくある質問<small>タップでひらく</small></summary>
<h3>お金はかかる？</h3><p>かかりません。載せるのも、遊ぶのも無料です。</p>
<h3>作品はだれのもの？</h3><p>作った人のものです。テストプレイ部は、遊べるURLへの入口と感想を集める場所を用意するだけです。</p>
<h3>あとで直したり、消したりできる？</h3><p>できます。ログインして、自分の作品の「⋮」→「直したいところを運営に送る」から送るか、Discordで運営に言ってください。</p>
<h3>どんな感想が届く？</h3><p>応募のとき「どんな感想がほしい？」（やさしめに・正直に・両方）を選べます。正直な感想を頼むと、作品は早く良くなります。やさしめを選んでも大丈夫です。選んだお願いは、ショートと作品ページ、感想シートに出ます。<br>「もう一回遊びたい？」「どこまで遊んだ？」などの選ぶ質問と、一言です。だれが書いたかは作った人には見えません。遊んでから書いてね。遊ばずに書いた、ふざけた感想や、作品をけなすだけの感想は運営が消します。<a href="./games/{e(sample["slug"]) if sample else ""}/">作品ページの例</a>で見え方を確かめられます。</p>
<h3>プロフィールは作れる？</h3><p><a href="./me.html">マイページ</a>で、名前・アイコン・ひとこと・X や itch.io などのリンクを書けます。例：<a href="./profile.html?u=unei">運営のプロフィール</a></p>
<h3>だれが運営しているの？</h3><p><b>たざろす</b>（ゲーム企画を目指す学生。テストプレイ部の発起人）です。連絡先は<a href="{e(DISCORD_INVITE)}" target="_blank" rel="noopener">Discord</a>。応募のこと、直したいところ、消してほしいときなど、なんでも声をかけてください。</p>
</details>
<details class="fold" id="rating"><summary>年齢制限のある作品について<small>タップでひらく</small></summary>
<p>ホラーや暴力表現のある作品（R15）、18歳以上向けの作品（R18）も載せられます。載せるときに、どちらにあたるかを教えてください。<b>年齢の確認は自己申告です。</b>高校生も来る場所なので、R18作品は表紙で隠し、作品の中身は外のサイトに置いてもらいます。</p>
<ul>
<li><b>R15</b>：作品に「R15」の印がつきます</li>
<li><b>R18</b>：見る人が18歳以上だと確認するまで、作品は表紙で隠れます。作品の画像や動画はこのサイトには置かず、共通の表紙を使います。ゲーム本体は、年齢制限のある作品を置けるサイトに置いてください</li>
<li>R18の作品は、Discordの新作通知と毎日のおすすめには流れません</li>
<li>未成年を性的に描いたもの、実在の人物を性的に描いたものは載せられません</li>
</ul>
</details>
</div></section>
</div>
<aside class="applycard" aria-label="作品を応募する">
<h2>作品を応募する</h2>
<div class="lfa"><b>最初の1本は投稿無料</b>ポイントなしで送れます。2本目からは30ポイント。</div>
<p>必要なのは3つだけ：作品名 ・ 遊べるURL ・ 一言。完成していなくても大丈夫です。</p>
<a class="btn big" href="./submit.html">作品を応募する</a>
<a class="btn ghost" href="{e(DISCORD_INVITE)}" target="_blank" rel="noopener">Discordで声をかける</a>
<small>運営がひとりで遊んでから載せます。1週間ほどかかることがあります。</small>
</aside>
</main>
<footer><a href="./list.html">← 作品一覧に戻る</a><a href="./submit.html">作品を応募する</a><a href="./me.html">マイページ</a><a href="./privacy.html">集める情報と使い道</a><a href="./terms.html">利用規約</a><a href="./dev.html">開発者ページ</a></footer>
</div>
<style>
.hero-c h1{{font-size:clamp(28px,6vw,40px);line-height:1.25;margin:4px 0 8px}}
.hero-c .body{{display:grid;gap:14px}}.hero-c p{{margin:0}}.lead2{{color:var(--muted)}}
.lfhero{{display:grid;gap:2px}}.lfhero b{{font-size:20px;font-family:var(--f-round)}}.lfhero span{{font-size:14px}}
.need{{display:grid;gap:2px;border:1px dashed var(--muted);border-radius:4px;padding:10px 14px;background:var(--paper)}}.need b{{font-size:16px}}.need small{{color:var(--muted);font-size:13px}}
.flow-h{{font-size:16px;margin:2px 0 -4px}}
.lfp{{padding:8px 12px}}
details.mini>summary{{cursor:pointer;min-height:44px;display:flex;align-items:center;color:var(--shu-ink);font-weight:700;font-size:14px}}
.folds details.fold{{border-top:1px solid var(--line)}}.folds details.fold:first-child{{border-top:0}}
.folds details.fold>summary{{font-size:17px;min-height:52px}}
.eyebrow{{color:var(--shu-ink);font-weight:700;font-size:13px;margin:0;letter-spacing:.06em}}
.checks{{list-style:none;padding:0;margin:0;display:grid;gap:10px}}
.checks li{{padding-left:26px;position:relative}}
.checks li::before{{content:"✓";position:absolute;left:0;color:var(--shu-ink);font-weight:800}}
.wrap h3{{font-size:15px;margin:16px 0 6px}}
.shots{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
.shots figure{{margin:0;display:grid;gap:4px}}
.shots img{{width:100%;height:auto;border-radius:10px;border:1px solid var(--line);display:block}}
.shots figcaption{{font-size:12px;color:var(--muted)}}
.shots .widefig{{grid-column:1/-1}}
.zoomb{{border:0;padding:0;background:none;cursor:zoom-in;display:block;width:100%}}
.zoomv{{position:fixed;inset:0;z-index:100;background:#000e;overflow:auto;display:grid;padding:56px 12px 12px;touch-action:pan-x pan-y pinch-zoom;overscroll-behavior:contain}}
.zoomv img{{width:auto;max-width:none;height:auto;margin:auto;border-radius:10px;display:block}}
.zoomv .zx{{position:fixed;right:12px;top:calc(8px + env(safe-area-inset-top));z-index:101;min-height:44px;padding:0 16px;border:0;border-radius:999px;background:#fff;color:#111;font:inherit;font-weight:700;cursor:pointer}}
</style>
<script>
(function(){{var v=null,last=null;
 function close(){{if(v){{v.remove();v=null;if(last)last.focus()}}}}
 document.addEventListener('click',function(e){{var b=e.target.closest&&e.target.closest('.zoomb');if(!b)return;last=b;
  v=document.createElement('div');v.className='zoomv';v.setAttribute('role','dialog');v.setAttribute('aria-modal','true');v.setAttribute('aria-label','見本を大きく見る（等倍。ドラッグやピンチで動かせます）');v.tabIndex=-1;
  var im=b.querySelector('img').cloneNode();im.removeAttribute('loading');im.removeAttribute('width');im.removeAttribute('height');
  var x=document.createElement('button');x.type='button';x.className='zx';x.textContent='✕ 閉じる';x.onclick=close;
  v.append(im,x);v.onclick=function(ev){{if(ev.target===v)close()}};document.body.append(v);x.focus()}});
 document.addEventListener('keydown',function(e){{if(e.key==='Escape')close()}});
}})();
</script>
<script>
(function(){{var ds=[].slice.call(document.querySelectorAll('details.fold[id]'));if(!ds.length)return;
 function byId(id){{return ds.filter(function(d){{return d.id===id}})[0]}}
 function openIf(){{var d=byId(location.hash.slice(1));if(d){{d.open=true;d.scrollIntoView()}}}}
 openIf();addEventListener('hashchange',openIf);
 document.addEventListener('click',function(e){{var a=e.target.closest&&e.target.closest('a[href^="#"]');if(!a)return;var d=byId(a.getAttribute('href').slice(1));if(d){{d.open=true;setTimeout(function(){{d.scrollIntoView({{behavior:'smooth'}})}},0)}}}});
}})();
</script>"""
    (ROOT / "creators.html").write_text(page("作品を載せたい人へ｜テストプレイ部",
                                             "説明するより、遊んでもらおう。小さく遊べる版を出すだけで、遊んだ人の数・感想・直した記録が残る作品ページができます。",
                                             f"{BASE}/creators.html", f"{BASE}/og/site.png", creators, ""), encoding="utf-8")

    # テスト結果カード（result.html?g=<slug>）：1ページ。数字は表示のときに public_result（022）から読む。R18 は JS も DB も数字を出さない
    result_body = (ROOT / "src/result.html").read_text(encoding="utf-8")
    result = page("テスト結果カード｜テストプレイ部",
                  "遊んでもらった記録から集計した、作品のテスト結果カード。遊んだ人数・もう一回やりたい割合・感想など。",
                  f"{BASE}/result.html", f"{BASE}/og/site.png", result_body, "")
    result = result.replace("<body>", '<body class="rc-page" data-noside>', 1).replace('<meta name="theme-color"', '<meta name="robots" content="noindex">\n<meta name="theme-color"', 1)
    (ROOT / "result.html").write_text(result, encoding="utf-8")

    # プライバシーの説明
    privacy = f"""<div class="wrap">
<header class="bar"><a class="brand" href="./"><img src="assets/icon-192.png" alt="" width="32" height="32">テストプレイ部</a><span class="brand-tag" aria-hidden="true">作る人どうしで、遊び合う部室</span><a class="btn ghost" href="./">▶ ショート</a></header>
<main class="prose">
<section class="card"><div class="body">
<h1 style="font-size:24px;margin:0 0 8px">集める情報と使い道</h1>
<p>テストプレイ部では、作品をよくするための数字と、荒らし対策のために、次の情報を集めています。広告のための追跡はしていません。</p>
<h2>運営者と連絡先</h2>
<p>運営者：舘崎 慶（たざろす。ゲーム企画を目指す学生。テストプレイ部の発起人）。連絡先は<a href="mailto:{CONTACT_MAIL}">{CONTACT_MAIL}</a>、または<a href="{e(DISCORD_INVITE)}" target="_blank" rel="noopener">Discord</a>です。サイトの使い方の決まりは<a href="./terms.html">利用規約</a>、守り方は<a href="./security.html">安全への取り組み</a>にあります。</p>
<h2>集めるもの</h2>
<ul>
<li><b>端末ごとのID</b>：ブラウザに保存するランダムな文字列です。名前やメールアドレスとはつながっていません</li>
<li><b>サイトを開いた日</b>：サイトを開いた日（1日1回、端末のIDと日付だけ）。運営が、何人が来たかを数えるために使います</li>
<li><b>遊んだ記録</b>：「遊ぶ」「いいね」「うーん」を押したこと（「うーん」は選んだ理由も）、遊んだ時間、PCかスマホか、時間帯</li>
<li><b>いいねと履歴</b>：いいねした作品と、見た・遊んだ作品（日時、遊んだ秒数）。この端末のブラウザに残し、ログインしているときは、あなたのアカウントにも保存します（ログインしたとき、この端末の記録をアカウントに引き継ぎます）。履歴は新しいものから最大500件までです</li>
<li><b>フォロー</b>：だれが、だれをフォローしているか（日時つき）。フォローするには、プロフィールが必要です。1人が1000人までで、短い間に何度も押すと、いったん止まります</li>
<li><b>第一印象</b>：ショートの動画を見て「遊んでみたい？」に答えた3段階と、100字までのひとこと（遊んでいなくても送れます）。端末のID、ログインしているときはアカウントと結びつきますが、作者や公開の画面には、人数とひとことだけが出て、だれが送ったかは出ません。同じ人が同じ作品に送れるのは1日1回です。ポイントやミッションには関係しません</li>
<li><b>PCで遊ぶリスト</b>：スマホで「PCで遊ぶリストに入れる」にした作品。ログインしていないときはこの端末のブラウザにだけ残し、ログインしているときは、あなたのアカウントにも保存します（ログインしたとき、この端末の分を引き継ぎます）。本人だけが見られ、200本までです。PCで遊ぶと、リストから外れます</li>
<li><b>感想</b>：送った内容と、送ったアカウント（ログインした人のみ）</li>
<li><b>この端末に残すもの（アプリとして使うとき）</b>：ホーム画面に追加して使えるよう、サイトの画面・CSS・JS・画像を、ブラウザの中（service worker のキャッシュ）に一時的に残します。ネットにつながらないときの表示と、読み込みを早くするためです。外のサーバーには送りません。ブラウザの設定で消せます。「先読みする」のオン・オフも、この端末の中だけに記録します</li>
<li><b>AIコーチ</b>：ログインして感想シートの一言を書いていると、手を止めたときに自動で、その文・作品の名前と説明・作者が選んだ「ほしい感想の温度」と目標が、Anthropic の Claude API に送られ、言いかえの提案が返ってきます。運営のデータベースに残るのは、使った回数と時刻だけです（文は残しません）。Anthropic の決まりでは、API に送られたデータは、原則として AI の学習には使われません</li>
<li><b>回数の数え表</b>：荒らしや大量の送信を止めるため、感想・いいねなどを送ったとき、1時間ごとの回数を「端末のID」「アカウント」「ネットワークの指紋」ごとに数えます。ネットワークの指紋は、IPアドレスに秘密の文字列と日付をまぜて作った16文字で、IPアドレスそのものは保存しません。日付が変わると別の指紋になり、数え表は2日で消えます</li>
<li><b>ログインの情報</b>：メールアドレス、またはDiscord・Googleのアカウントの名前とメールアドレス</li>
<li><b>プロフィール</b>：自分で書いた名前・ID・ひとこと・リンク・アイコンの画像（作った人だけ。だれでも見られます）</li>
<li><b>作品の応募</b>：応募フォームに書いた内容と、送ったアカウント。3Dモデルのファイル（.glb / .vrm）は、運営だけが見られる場所に置きます</li>
<li><b>3Dモデルの確認</b>：運営がモデルを確かめるとき、ブラウザでモデルを開いて測った数字（ポリゴン数・テクスチャ・骨など）と、自動で撮った画像（正面・横・後ろなど6枚まで）、フォームに書いた用途・目的を、Anthropic の Claude API に送り、見立てをもらいます。モデルのファイルそのものは送りません。見立ては運営だけが見られる場所に、新しい5回分まで残します</li>
<li><b>報告</b>：「報告する」で送った内容と、端末ごとのID（ログインしていればアカウントも）</li>
</ul>
<h2>使い道</h2>
<ul>
<li>ショートの並び順（あなたに合いそうな作品を先に出すため）</li>
<li>作った人に、作品の数字（遊んだ人の数・遊んだ時間・離れたところなど）と感想を届けるため</li>
<li>マイページの「いいね」「履歴」に出して、あとから見返せるようにするため</li>
<li>荒らしや、ふざけた感想への対策（感想の非表示・送れなくする措置）のため</li>
</ul>
<h2>だれに見えるか</h2>
<ul>
<li><b>作った人</b>：自分の作品の合計の数字と、感想の本文。だれが書いたかは見えません</li>
<li><b>テスト結果カード</b>：作者が「カードを作る」で開く公開ページ（result.html?g=作品ID）。遊んだ人数・遊んだ回数・遊んだ時間の真ん中・「もう一回遊びたい」と作者の質問の「はい」の割合・第一印象の割合・感想の件数・いいねの数・集計した期間が、URLを知っている人ならだれでも見られます。割合は、答えた人が5人になるまで出しません。作者が「カードに載せる」と選んだ感想（最大3件）は、先頭120字と日付だけが、名前・アカウント・端末のIDなしで載ります（選びなおし・外すのは作者がいつでもできます。非表示になった感想は出ません）。R18の作品、BANされた端末やアカウントの記録、作者自身の感想は含めません</li>
<li><b>運営</b>：上のすべて。感想を書いたアカウントの名前は、荒らし対策のためにだけ使います</li>
<li><b>みんな</b>：作品ページの感想の本文と、遊んだ人の数などの合計。プロフィールに自分で書いたもの</li>
<li><b>いいね</b>：自分だけが見られます。マイページで「いいねした作品を公開する」をオンにしたときだけ、公開プロフィールに出ます（最初はオフ。いつでもオフに戻せます）</li>
<li><b>履歴</b>：自分だけが見られます。公開されることはありません。運営向けの画面にも出しません</li>
<li><b>フォロー</b>：だれが、だれをフォローしているかは、本人と相手のフォロー中・フォロワーの一覧に出ます（名前・ID・アイコン・ひとことだけ）。数も公開プロフィールに出ます。ログインしていない人にも見えます</li>
<li>感想を書いた人のプロフィールが、感想の横に出ることはありません。報告は運営だけが見ます</li>
</ul>
<h2>保存する場所</h2>
<p>Supabase（東京のサーバー）に保存しています。サイトはGitHub Pagesで公開しています。データが消えたときに戻せるよう、データベースのバックアップを、パスワードで暗号化して30日間だけ保管します（GitHub の中。暗号を解く鍵は運営だけが持っています）。</p>
<p>プロフィールの動画はYouTubeから読み込みます（押したときだけ）。</p>
<p>新しいアカウント・作品の応募・通報・感想が届いたとき、運営あてのお知らせを、運営の Gmail（Google）に自動で送ります。メールに入るのは、名前・ID・作品名・感想の内容などで、メールアドレスは入れません。</p>
<p>英語で見ている人が「翻訳」ボタンを押すと、画面に出ている感想・作品の説明などの文を英語に訳します。パソコンの Chrome では端末の中で訳し、どこにも送りません。それ以外（スマホなど）では、その文を翻訳のため DeepL（ドイツの翻訳サービス）に送り、訳した結果をサーバーに保存して使い回します。回数の制限のため、IPアドレスをそのまま残さず、元に戻せない形（ハッシュ）にして1日だけ記録します。</p>
<p>文字のデザイン（フォント）はGoogle Fontsから読み込みます。このとき、Googleにアクセス元の情報（IPアドレスなど）が送られます。</p>
<h2>消してほしいとき</h2>
<p>自分の感想やアカウントの情報を消してほしいときは、<a href="mailto:{CONTACT_MAIL}">メール</a>か<a href="{e(DISCORD_INVITE)}" target="_blank" rel="noopener">Discord</a>で運営に連絡してください（バックアップの中の分も、30日で消えます）。ブラウザに保存されたIDや記録は、ブラウザのサイトデータを消すと消えます。</p>
<p>プロフィールとアイコンの画像は、<a href="./me.html">マイページ</a>でいつでも自分で直せます。</p>
<p>いいねは<a href="./me.html#likes">マイページの「いいね」</a>から1本ずつ外せます。履歴は<a href="./me.html#history">マイページの「履歴」</a>の「履歴を消す」で、まとめて消せます（このブラウザの記録も一緒に消えます）。フォローは、相手のプロフィールの「フォロー中」を押すと、いつでもやめられます。</p>
<p class="muted">2026年11月21日 AIコーチの説明を今の動きに直し、回数の数え表・バックアップ・連絡先を追記。同日 テスト結果カードについて追記（同日 フォローについて追記、いいね・履歴について追記）（2026年11月19日 作成・プロフィール／応募／報告について追記）</p>
</div></section>
</main>
<footer><a href="./list.html">← 作品一覧に戻る</a></footer>
</div>"""
    (ROOT / "privacy.html").write_text(page("集める情報と使い道｜テストプレイ部",
                                            "テストプレイ部が集める情報と、その使い道。",
                                            f"{BASE}/privacy.html", f"{BASE}/og/site.png", privacy, ""), encoding="utf-8")

    # ---- 利用規約 ----
    head = '<header class="bar"><a class="brand" href="./"><img src="assets/icon-192.png" alt="" width="32" height="32">テストプレイ部</a><span class="brand-tag" aria-hidden="true">作る人どうしで、遊び合う部室</span><a class="btn ghost" href="./">▶ ショート</a></header>'
    terms = f"""<div class="wrap">
{head}
<main class="prose">
<section class="card"><div class="body">
<h1 style="font-size:24px;margin:0 0 8px">利用規約</h1>
<p>テストプレイ部（このサイトと、公式のDiscordサーバー）を使うときの決まりです。遊ぶだけなら登録はいりません。ログインした人、作品を応募した人は、この規約に同意したものとします。</p>
<h2>1. 運営者と連絡先</h2>
<p>運営者：舘崎 慶（テストプレイ部の発起人。学生の個人運営です）。連絡先：<a href="mailto:{CONTACT_MAIL}">{CONTACT_MAIL}</a>、または<a href="{e(DISCORD_INVITE)}" target="_blank" rel="noopener">Discord</a>。</p>
<h2>2. 使える人</h2>
<ul>
<li>作品を遊ぶ・見るのは、だれでもできます</li>
<li>ログイン・感想・応募は、13歳以上の人ができます。18歳未満の人は、保護者の人に話してから使ってください</li>
<li>R18の印がついた作品は、18歳以上の人だけが遊べます</li>
</ul>
<h2>3. アカウント</h2>
<ul>
<li>ログインは Google・Discord・メールのいずれかで行います。テストプレイ部がパスワードを預かることはありません</li>
<li>ほかの人になりすましたり、ポイントやランキングのために複数のアカウントを使ったりしないでください</li>
<li>ログインしたままの端末をほかの人に使わせないなど、自分のアカウントは自分で守ってください</li>
</ul>
<h2 id="works">4. 応募した作品</h2>
<ul>
<li><b>作品の権利は、作った人のままです。</b>テストプレイ部のものにはなりません</li>
<li>応募した人は、テストプレイ部が作品を紹介するために、作品名・説明・画像・動画を、このサイト・公式Discord・運営のSNS（X・YouTube）で、無料で使うことを許可します。紹介のために、動画を短く切る・小さくする・サムネイルを作る、などの加工をすることがあります</li>
<li>応募フォームで「背景や宣伝にも使ってOK」にチェックした作品は、作品そのものの紹介のほかに、テストプレイ部というサイト全体の紹介（サイトの背景で作品の画面が流れる帯、サイトの宣伝画像・動画など）にも、画面を使うことがあります。チェックを外した作品は、この使い方をしません。あとから外したいときは、連絡をもらえれば、次にサイトを更新するときに外します</li>
<li>載せるのをやめたいときは、いつでも運営に連絡してください。サイトからはずします（すでに送られたSNSの投稿などは、できる範囲で消します）</li>
<li>応募できるのは、自分（またはチーム）で作った作品で、絵・音・フォント・コードなどの素材を、使ってよい条件で使っているものだけです</li>
<li>人のパソコンやアカウントに害をあたえるもの（ウイルス、情報をぬすむ仕組み、勝手に送金させる仕組みなど）を入れた作品は、応募できません</li>
<li>性的な表現が中心の作品は載せません。暴力・ホラーなどの表現が強い作品は、R18の印をつけて応募してください</li>
<li>ダウンロードして遊ぶ作品は、作った人の公開ページ（itch.io など）から配られます。中身の安全は、作った人が責任を持ちます</li>
</ul>
<h2>5. 感想</h2>
<ul>
<li>感想の文の権利は、書いた人のままです</li>
<li>書いた人は、作品の作者と運営が、作品をよくするために感想を読み、使うことを許可します。作者が選んだ感想は、テスト結果カードに名前なしで（先頭120字まで）載ることがあります</li>
<li>感想は作品へのもので、作った人を傷つけるためのものではありません。言いかたに迷ったら、AIコーチの提案も使ってください</li>
</ul>
<h2 id="ban">6. してはいけないこと</h2>
<ul>
<li>法律に反すること、人をけなす・差別する・おどす・しつこくからむこと</li>
<li>ほかの人の名前・住所・連絡先・写真などを、本人の許可なく書くこと</li>
<li>宣伝・同じ内容のくり返し・意味のない文の大量の送信</li>
<li>サイトやサーバーに勝手に入ろうとする、弱いところを悪用する、大量のアクセスで重くする、自動で大量に送る、など運営をじゃますること</li>
<li>ほかの人の作品や素材を、許可なく自分のものとして応募すること</li>
<li>そのほか、運営がテストプレイ部にふさわしくないと判断すること</li>
</ul>
<h2>7. 運営ができること</h2>
<ul>
<li>この規約に反する感想・プロフィール・作品は、知らせる前に非表示にしたり消したりすることがあります。くり返す場合は、その端末やアカウントから送れなくします</li>
<li>荒らしや、サイトへの攻撃に気づいたときは、サイト全体の送信を一時的に止めることがあります（遊ぶ・見るのはできます）</li>
<li>理由は、できる範囲でお知らせします</li>
</ul>
<h2>8. AIコーチ</h2>
<p>感想を書くときの提案は、AI（Anthropic の Claude）が作ります。まちがえることがあるので、送る前に自分で読んで確かめてください。送られる情報は<a href="./privacy.html">集める情報と使い道</a>にあります。1人が1日に使える回数には上限があります。</p>
<h2>9. ポイント</h2>
<p>ポイントは、テストプレイ部の中だけで使えるものです。お金や物には換えられません。もらえる数・使い道は、運営が変えることがあります。テストプレイ部が終わるときは、ポイントもなくなります。</p>
<h2>10. 保証と責任</h2>
<ul>
<li>テストプレイ部は無料で、学生が個人で動かしています。いつでも止まらずに動くこと、データが消えないことは約束できません（毎日バックアップを取るよう努めます）</li>
<li>載っているゲームの動き、ほかのサイト（itch.io などのゲームの公開ページ）やダウンロードしたファイルの中身は、テストプレイ部では保証できません</li>
<li>テストプレイ部を使ったことで起きた損害について、運営は、運営にわざと（故意）または大きな不注意（重大な過失）がある場合を除き、責任を負いません</li>
</ul>
<h2>11. 変更と終了</h2>
<p>この規約は変えることがあります。大きく変えるときは、サイトとDiscordで先にお知らせします。テストプレイ部を終えるときも、先にお知らせし、データの扱いを案内します。</p>
<h2>12. 弱いところを見つけたら</h2>
<p>サイトの安全上の問題に気づいたら、公開する前に運営に知らせてください。くわしくは<a href="./security.html#report">安全への取り組み</a>にあります。</p>
<h2>13. 法律</h2>
<p>この規約は日本の法律に従います。</p>
<p class="muted">2026年11月21日 制定</p>
</div></section>
</main>
<footer><a href="./list.html">← 作品一覧に戻る</a><a href="./privacy.html">集める情報と使い道</a><a href="./security.html">安全への取り組み</a></footer>
</div>"""
    (ROOT / "terms.html").write_text(page("利用規約｜テストプレイ部", "テストプレイ部を使うときの決まり。作品の権利、感想、してはいけないこと。",
                                          f"{BASE}/terms.html", f"{BASE}/og/site.png", terms, ""), encoding="utf-8")

    # ---- 安全への取り組み ----
    security = f"""<div class="wrap">
{head}
<main class="prose">
<section class="card"><div class="body">
<h1 style="font-size:24px;margin:0 0 8px">安全への取り組み</h1>
<p>絶対に安全なサイトはありません。だからテストプレイ部では、<b>入られにくくする</b>、<b>入られても被害を小さくする</b>、<b>すぐ止めて元に戻せる</b>、の3つで守っています。</p>
<h2>入られにくくする</h2>
<ul>
<li><b>パスワードを預かりません。</b>ログインは Google・Discord のアカウントか、メールに届くログイン用のリンクで行います。テストプレイ部から、あなたのパスワードがもれることはありません</li>
<li><b>通信はすべて暗号化しています</b>（HTTPS）</li>
<li><b>人のデータは、仕組みとして読めません。</b>データベースの1行1行に「だれが読めるか」の決まりをつけています（行レベルセキュリティ）。ほかの人の履歴やPCで遊ぶリストは、本人しか読めません。運営用の操作は、毎回サーバー側で運営かどうかを確かめます</li>
<li><b>読み込んでよい場所を決めています。</b>このサイトのページは、決められた場所（このサイトと、データを置いている Supabase など）以外からはスクリプトを読み込まず、データも送りません（Content-Security-Policy）</li>
<li><b>使っている部品は、このサイトの中に置いて版を固定しています。</b>外の配布元が書きかえられても、その影響を受けません</li>
<li><b>ほかの人のゲームは、このサイトと分けて動かします。</b>ほかの人のゲームは itch.io などの別の場所に置いてもらい、サイトの中で遊ぶときも、できることを絞った枠（sandbox）で開きます</li>
<li><b>書かれた文は、ただの文字として表示します。</b>感想やプロフィールにプログラムを書かれても動きません。リンクは https:// のものだけ出します</li>
<li><b>秘密の鍵は、サイトのコードに入れていません。</b>AIやDiscordにつなぐ鍵は、サーバー側の金庫（Supabase・GitHub のシークレット）にだけ置いています</li>
</ul>
<h2>入られても被害を小さくする</h2>
<ul>
<li><b>大事な情報を、そもそも持っていません。</b>パスワード・住所・電話番号・お金の情報は集めていません。集めているものは<a href="./privacy.html">集める情報と使い道</a>にすべて書いてあります</li>
<li><b>送れる回数に上限があります。</b>感想・いいね・応募などは、1時間あたりの回数を、端末・アカウント・ネットワークごとに数えて、多すぎると止めます。AIコーチは1人1日30回までです</li>
<li><b>応募された動画は、非公開の置き場に入ります。</b>運営だけが、10分で切れるリンクで確かめます</li>
</ul>
<h2>すぐ止めて、元に戻せる</h2>
<ul>
<li><b>緊急停止スイッチがあります。</b>荒らしや乗っ取りに気づいたら、運営がボタン1つで、サイト全体の送信を止められます。止めている間も、遊ぶ・見るのはできます</li>
<li><b>毎日バックアップを取ります。</b>データベースを暗号化して、30日分を保管します（準備中）</li>
<li><b>サイトの変更は、すべて記録が残ります。</b>サイトのコードは GitHub で公開していて、だれが・いつ・何を変えたかが残り、いつでも前の状態に戻せます</li>
</ul>
<h2>もし何かあったら</h2>
<p>情報がもれたなど、使っている人に関わる問題が分かったときは、分かったことと、あなたがすべきことを、サイトとDiscordですぐにお知らせします。</p>
<h2 id="report">弱いところを見つけたら</h2>
<p>サイトの安全上の問題に気づいたら、<a href="mailto:{CONTACT_MAIL}?subject=%E5%AE%89%E5%85%A8%E4%B8%8A%E3%81%AE%E5%95%8F%E9%A1%8C">{CONTACT_MAIL}</a> に知らせてください。直すまでは、ほかの人に公開しないでください。</p>
<ul>
<li>善意で知らせてくれた人を、責めたり訴えたりはしません</li>
<li>確かめるときは、自分のアカウントだけを使い、ほかの人のデータを見たり変えたりしないでください。サイトを重くする試し方もやめてください</li>
<li>直したら、知らせてくれた人に連絡します（希望すれば、お礼として名前をこのページに載せます）</li>
</ul>
<p class="muted">2026年11月21日 作成</p>
</div></section>
</main>
<footer><a href="./list.html">← 作品一覧に戻る</a><a href="./privacy.html">集める情報と使い道</a><a href="./terms.html">利用規約</a></footer>
</div>"""
    (ROOT / "security.html").write_text(page("安全への取り組み｜テストプレイ部", "テストプレイ部がサイトとデータをどう守っているか。入られにくくする・被害を小さくする・すぐ止めて戻せる。",
                                             f"{BASE}/security.html", f"{BASE}/og/site.png", security, ""), encoding="utf-8")

    # トップはショート風のフィード
    feed_games = [{k: v for k, v in g.items() if not (is_r18(g) and k in ("clip", "youtube", "cover", "thumb"))} for g in games]
    # どのページでも使うデータ（プロフィール・マイページ・メニュー用）
    shared = json.dumps({"base": BASE, "sbUrl": SB_URL, "sbKey": SB_KEY, "discord": DISCORD_INVITE, "allSample": all_sample(games), "games": feed_games, "creators": CREATORS},
                        ensure_ascii=False).replace("</", "<\\/")
    (ROOT / "assets/data.js").write_text("window.TPB_DATA=" + shared + ";\n", encoding="utf-8")
    data = json.dumps(feed_games, ensure_ascii=False).replace("</", "<\\/")
    feed = (ROOT / "feed_template.html").read_text(encoding="utf-8")
    feed = feed.replace("__ALLSAMPLE__", "true" if all_sample(games) else "false").replace("__GAMES__", data).replace("__BASE__", BASE).replace("__SB_URL__", SB_URL).replace("__SB_KEY__", SB_KEY).replace(
        "__DISCORD__", DISCORD_INVITE or "https://discord.com/channels/1572684471348498582/1572684778858348624")
    (ROOT / "index.html").write_text(feed, encoding="utf-8")
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")
    (ROOT / "manifest.webmanifest").write_text(json.dumps({
        "name": "テストプレイ部", "short_name": "テストプレイ部", "lang": "ja", "dir": "ltr",
        "description": "作る人どうしで、遊び合う部室。5分でつまみ食いして、感想を送れます。",
        "id": "./", "start_url": "./?source=pwa", "scope": "./", "display": "standalone", "orientation": "portrait-primary",
        "background_color": "#F6F1E7", "theme_color": "#2A241E", "categories": ["games", "entertainment"],
        "icons": [{"src": "assets/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                  {"src": "assets/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                  {"src": "assets/icon-maskable-192.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
                  {"src": "assets/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "offline.html").write_text(OFFLINE_HTML, encoding="utf-8")
    # 守り：すべてのページに「読み込んでよい場所」を入れる（自前のゲーム play/ は対象外）
    build_i18n()
    for f in list(ROOT.glob("*.html")) + list(ROOT.glob("games/*/index.html")) + [ROOT / "feed_template.html", ROOT / "src/result.html"]:
        if f.exists() and '<meta charset="utf-8">' in f.read_text(encoding="utf-8"):
            inject_security_meta(f)
            if f.name not in ("admin.html", "dev.html"):
                inject_i18n(f)
    # service worker：中身（HTML・JS・CSS・マニフェスト）のハッシュをバージョンにする。変わったら古いキャッシュは全部消える
    h = hashlib.sha1()
    for f in sorted(list(ROOT.glob("*.html")) + list(ROOT.glob("games/*/index.html")) + list(ROOT.glob("assets/*.js")) + list(ROOT.glob("assets/*.css")) + [ROOT / "manifest.webmanifest", ROOT / "src/sw.js"]):
        h.update(f.name.encode() + f.read_bytes())
    (ROOT / "sw.js").write_text((ROOT / "src/sw.js").read_text(encoding="utf-8").replace("__VERSION__", h.hexdigest()[:10]), encoding="utf-8")
    # 検索エンジン向けの一覧（R18の作品ページは入れない）
    urls = ["", "list.html", "creators.html", "privacy.html", "terms.html", "security.html"] + [f"profile.html?u={h}" for h in CREATORS] + [f"games/{g['slug']}/" for g in games if not is_r18(g)]
    (ROOT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + "".join(f"<url><loc>{e(BASE)}/{e(u)}</loc></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    print(f"built {len(games)} games -> {ROOT}")


if __name__ == "__main__":
    build()
