#!/usr/bin/env python3
"""Static site generator for the UPLEAT daily trend archive.

Reads data/YYYY-MM-DD.json files (each {"intl": {...}, "domestic": {...}},
day-grouped with categories of articles) and flattens them into a single
reverse-chronological feed on index.html (search, category pills, load-more).
There is no separate per-article detail page — each list row shows the full
insight inline, a link to the original source, and comments open in a
floating right-side panel (Notion-style) instead of navigating away.

Articles whose source JSON marks them `duplicate: true` (same URL already
published within the rolling 7-day dedup window) are skipped entirely.

Each article looks for a generated thumbnail at assets/thumbs/{id}.{ext}
(jpg/jpeg/png/webp). If present it's used as the row's thumbnail; otherwise a
flat category-tinted placeholder is shown instead.

Usage: python3 build.py
"""
import json
import glob
import os
import re
import shutil
import html as htmllib

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
ARTICLES_DIR = os.path.join(ROOT, "articles")
ASSETS_DIR = os.path.join(ROOT, "assets", "thumbs")
THUMB_EXTS = (".jpg", ".jpeg", ".png", ".webp")
COMMENTS_WORKER_URL = "https://upleat-trend-comments.dkdldb3144.workers.dev"

CATEGORY_ORDER = ["ai", "ux", "design", "fin", "biz"]
CATEGORY_LABEL = {
    "ai": "AI",
    "ux": "UX",
    "design": "DESIGN",
    "biz": "TECH & BIZ",
    "fin": "FINANCE",
}
CATEGORY_COLOR = {
    "ai": "#8F8CF5",
    "ux": "#F2A93B",
    "design": "#F2767A",
    "biz": "#2BC9AE",
    "fin": "#5B8DEF",
}
CATEGORY_EMOJI = {
    "ai": "🧠",
    "ux": "🧭",
    "design": "🎨",
    "biz": "📈",
    "fin": "💳",
}

STYLE = """
:root{
  --accent:#1868E0;
  --accent-dim:#EAF2FE;
  --ink:#111214;
  --sub:#525252;
  --sub2:#8B8B8B;
  --line:#E5E5E5;
  --bg:#FFFFFF;
  --card:#FFFFFF;
  --shadow:0 4px 10px rgba(16,24,40,.07), 0 1px 2px rgba(16,24,40,.04);
}
*{box-sizing:border-box;}
html{scroll-behavior:smooth;}
html,body{margin:0;padding:0;}
body{
  background:var(--bg);
  color:var(--ink);
  font-family:"IBM Plex Sans KR","Apple SD Gothic Neo",-apple-system,BlinkMacSystemFont,sans-serif;
  line-height:1.6;
  -webkit-font-smoothing:antialiased;
}
.wrap{max-width:1440px;margin:0 auto;padding:36px 20px 80px;}
a{color:inherit;text-decoration:none;}

header.site{margin-bottom:22px;}
.header-row{display:flex;align-items:center;justify-content:space-between;gap:20px;flex-wrap:wrap;}
.region-tab-row{display:flex;gap:20px;flex:0 0 auto;}
.region-tab-btn{appearance:none;cursor:pointer;font-family:inherit;border:none;background:none;color:var(--sub);font-size:14px;font-weight:600;padding:4px 0;transition:color .12s ease;}
.region-tab-btn.active{color:var(--ink);font-weight:700;}
.region-tab-btn:hover:not(.active){color:var(--ink);}
h1{font-size:28px;font-weight:700;margin:0 0 10px;letter-spacing:-.01em;}
.note{font-size:13px;color:var(--sub);background:#F7F7F7;padding:14px 16px;margin:16px 0 0;line-height:1.7;}

/* 헤더 + 검색 + 카테고리 탭 (Figma: News Website Design) */
.nl-head{background:#020809;}
.nl-head-row{display:flex;align-items:center;justify-content:space-between;gap:32px;padding-top:44px;padding-bottom:44px;}
.nl-logo{font-family:"PT Sans Narrow","IBM Plex Sans KR",sans-serif;font-weight:700;font-size:52px;line-height:1;color:#F7F7F4;letter-spacing:.005em;white-space:nowrap;}
.nl-search{display:flex;flex:0 1 752px;min-width:0;height:40px;margin:0;}
.nl-search input{flex:1;min-width:0;height:100%;border:none;border-radius:0;background:rgba(253,253,253,.3);color:#FDFDFD;font-family:inherit;font-size:15px;padding:0 17px;-webkit-appearance:none;appearance:none;}
.nl-search input::placeholder{color:rgba(253,253,253,.5);}
.nl-search input:focus{outline:none;background:rgba(253,253,253,.38);box-shadow:inset 0 0 0 2px #0029D2;}
.nl-search input::-webkit-search-cancel-button{filter:invert(1);}
.nl-search-btn{flex:0 0 116px;height:100%;border:none;border-radius:0;background:#0029D2;color:#F7F7F4;font-family:"PT Sans Narrow",sans-serif;font-weight:700;font-size:19px;letter-spacing:.02em;cursor:pointer;}
.nl-search-btn:hover{background:#1a3fe0;}
.nl-search-btn:focus-visible{outline:2px solid #F7F7F4;outline-offset:-4px;}
.nl-nav{position:sticky;top:0;z-index:40;background:#020809;margin-bottom:36px;}
.nl-nav-bar{display:flex;align-items:stretch;justify-content:space-between;gap:0;height:50px;padding-top:0;padding-bottom:0;}
.nl-tabs{display:flex;align-items:stretch;background:#1A1A1A;flex:1;padding-left:30px;overflow-x:auto;scrollbar-width:none;}
.nl-tabs::-webkit-scrollbar{display:none;}
.pill-btn{display:flex;align-items:center;padding:0 20px;font-family:"PT Sans Narrow","IBM Plex Sans KR",sans-serif;font-weight:700;font-size:17px;line-height:1;color:#FDFDFD;white-space:nowrap;transition:background .12s ease;}
.pill-btn:hover:not(.active){background:#2a2a2a;}
.pill-btn.active{background:#0029D2;}
.pill-btn:focus-visible{outline:2px solid #F7F7F4;outline-offset:-4px;}
@media (max-width:760px){
  .nl-head-row{flex-direction:column;align-items:stretch;gap:18px;padding-top:24px;padding-bottom:20px;}
  .nl-logo{font-size:38px;}
  .nl-search{flex:none;}
  .nl-search-btn{flex-basis:88px;font-size:17px;}
  .nl-tabs{padding-left:0;}
  .pill-btn{padding:0 16px;font-size:16px;}
  .nl-date{display:none;}
  .nl-tabs{min-width:0;}
  .nl-nav-right{padding-left:12px;}
  .theme-toggle{width:30px;padding:0;justify-content:center;}
  .theme-toggle .theme-label{display:none;}
}

/* article feed — left-thumbnail / right-content list rows, full insight inline */
.feed-list{display:flex;flex-direction:column;}
.feed-item{border-bottom:1px solid var(--line);}
.feed-item:first-child{border-top:none;}

/* scroll-reveal: fade+rise applied site-wide as content enters the viewport (JS adds the class, flips .in-view via IntersectionObserver) */
.scroll-reveal{opacity:0;transform:translateY(22px);transition:opacity .6s cubic-bezier(.2,.6,.2,1), transform .6s cubic-bezier(.2,.6,.2,1);}
.scroll-reveal.in-view{opacity:1;transform:translateY(0);}
@media (prefers-reduced-motion: reduce){.scroll-reveal{opacity:1;transform:none;transition:none;}}
.feed-row{display:flex;gap:24px;padding:24px 0;align-items:flex-start;}
.feed-thumb{flex:0 0 200px;width:200px;aspect-ratio:16/10;background:#F2F2F2;overflow:hidden;position:relative;display:flex;align-items:center;justify-content:center;}
@media (max-width:640px){.feed-row{flex-direction:column;gap:14px;}.feed-thumb{flex:0 0 auto;width:100%;aspect-ratio:16/9;}}
.feed-thumb img{width:100%;height:100%;object-fit:cover;display:block;}
.feed-thumb-emoji{font-size:28px;opacity:.5;}
.feed-content{flex:1;min-width:0;display:flex;flex-direction:column;}
.feed-top-row{display:flex;align-items:center;gap:10px;margin-bottom:9px;}
.feed-eyebrow{display:inline-flex;align-items:center;gap:4px;background:var(--ink);color:#fff;font-size:10.5px;font-weight:700;letter-spacing:.04em;padding:4px 9px;border-radius:4px;}
.feed-hashtag{font-size:12px;font-weight:700;color:var(--accent);}
.feed-title-row{display:flex;align-items:center;gap:7px;margin:0 0 6px;}
.badge-new{flex:0 0 auto;display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:3px;background:#E0352B;color:#fff;font-size:10px;font-weight:800;line-height:1;}
.feed-title{font-size:20px;font-weight:700;line-height:1.4;letter-spacing:-.008em;color:var(--ink);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;}
.feed-item:hover .feed-title{color:var(--accent);}
.feed-summary{font-size:16px;color:var(--sub);line-height:1.7;margin:0 0 10px;}
.feed-summary b{color:var(--accent);}
.feed-meta{display:flex;align-items:center;gap:7px;margin-top:auto;flex-wrap:wrap;}
.feed-src-name{font-size:11px;font-weight:600;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.feed-dot{font-size:11px;color:var(--sub2);flex:0 0 auto;}
.feed-date{font-size:11px;color:var(--sub2);flex:0 0 auto;}
.comment-fab{display:inline-flex;align-self:flex-start;align-items:center;gap:5px;cursor:pointer;font-family:inherit;background:#fff;border:1px solid var(--line);border-radius:999px;padding:7px 13px;font-size:12px;font-weight:600;color:var(--sub);margin-bottom:10px;}
.comment-fab:hover{border-color:var(--accent);color:var(--accent);}
.comment-fab svg{width:14px;height:14px;flex:0 0 auto;}
.hidden-initial{display:none;}

.loadmore-wrap{text-align:center;margin-top:36px;}
.loadmore-btn{appearance:none;cursor:pointer;font-family:inherit;background:var(--card);border:1px solid var(--line);color:var(--sub);font-weight:700;font-size:14px;padding:13px 0;width:100%;border-radius:10px;box-shadow:var(--shadow);}
.loadmore-btn:hover{border-color:var(--accent);color:var(--accent);}
.no-results{font-size:14px;color:var(--sub);padding:40px 0;text-align:center;}

/* "최근 핵심 인사이트" — full-width strip below the grid, same 4-col system as the feed */
.rail-strip{margin-top:52px;padding-top:28px;border-top:1px solid var(--line);}
.rail-strip h3{font-size:14px;margin:0 0 18px;font-weight:700;}
.rail-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:32px;}
@media (max-width:860px){.rail-grid{grid-template-columns:repeat(2,1fr);gap:24px;}}
@media (max-width:560px){.rail-grid{grid-template-columns:1fr;gap:24px;}}
.rail-item{padding:0;}
.rail-text{font-size:12.5px;color:var(--ink);line-height:1.5;cursor:pointer;}
.rail-text b{color:var(--accent);}
.rail-date{display:block;font-size:11px;color:var(--sub2);margin-top:4px;}

.scrolltop{position:fixed;right:20px;bottom:calc(96px + env(safe-area-inset-bottom, 0px));width:44px;height:44px;border-radius:50%;background:var(--ink);color:#fff;border:none;cursor:pointer;font-size:16px;box-shadow:0 6px 16px rgba(0,0,0,.2);opacity:0;pointer-events:none;transition:opacity .2s ease, transform .2s ease, bottom .2s ease;z-index:50;}
@media (max-width:640px){.scrolltop{bottom:calc(74px + env(safe-area-inset-bottom, 0px));right:16px;width:40px;height:40px;font-size:15px;}}
.scrolltop.show{opacity:1;pointer-events:auto;}
.scrolltop:hover{transform:translateY(-2px);}
/* hide the scroll-top button while a floating panel covers that corner of the screen (it now sits higher, in the panels' footprint) */
.comment-panel.open ~ .scrolltop,
.ai-panel.open ~ .scrolltop{opacity:0;pointer-events:none;}

/* floating comment panel (Notion-style) */
.comment-panel-overlay{position:fixed;inset:0;background:transparent;z-index:99;display:none;}
.comment-panel-overlay.open{display:block;}
.comment-panel{position:fixed;top:90px;right:24px;width:400px;max-width:calc(100vw - 32px);max-height:calc(100vh - 114px);background:#fff;border-radius:16px;box-shadow:0 20px 48px rgba(16,24,40,.18), 0 2px 10px rgba(16,24,40,.08);z-index:100;opacity:0;transform:translateY(-10px) scale(.98);pointer-events:none;transition:opacity .18s ease, transform .18s cubic-bezier(.4,0,.2,1);display:flex;flex-direction:column;overflow:hidden;}
.comment-panel.open{opacity:1;transform:translateY(0) scale(1);pointer-events:auto;}
@media (max-width:640px){.comment-panel{top:auto;bottom:0;right:0;left:0;width:100%;max-width:100%;max-height:80vh;border-radius:16px 16px 0 0;transform:translateY(16px);}
.comment-panel.open{transform:translateY(0);}}
.comment-panel-header{display:flex;align-items:flex-start;gap:12px;padding:18px 18px 14px;border-bottom:1px solid var(--line);}
.comment-panel-title{flex:1;font-size:14px;font-weight:700;line-height:1.5;margin:0;}
.comment-panel-close{flex:0 0 auto;appearance:none;cursor:pointer;background:none;border:none;font-size:22px;color:var(--sub2);line-height:1;padding:0;}
.comment-panel-close:hover{color:var(--ink);}
.comment-panel-body{flex:1;min-height:0;overflow-y:auto;padding:18px;}

/* comments (reused inside the floating panel) */
.comments-count{color:var(--sub2);font-weight:600;}
.comment-identity{font-size:12.5px;color:var(--sub2);margin-bottom:12px;}
.comment-identity strong{color:var(--accent);}
.comment-form{margin-bottom:24px;}
.comment-textarea{width:100%;min-height:76px;padding:12px 14px;border:1px solid var(--line);border-radius:8px;font-family:inherit;font-size:14px;color:var(--ink);resize:vertical;}
.comment-textarea:focus{outline:none;border-color:var(--accent);}
.comment-submit-btn{appearance:none;cursor:pointer;font-family:inherit;margin-top:10px;background:var(--ink);color:#fff;border:none;font-weight:700;font-size:13.5px;padding:10px 20px;border-radius:8px;}
.comment-submit-btn:hover{background:var(--accent);}
.comment-submit-btn:disabled{opacity:.5;cursor:default;}
.comment-list{display:flex;flex-direction:column;gap:16px;}
.comment-item{padding-bottom:16px;border-bottom:1px solid var(--line);}
.comment-item:last-child{border-bottom:none;padding-bottom:0;}
.comment-head{display:flex;align-items:center;gap:8px;margin-bottom:6px;flex-wrap:wrap;}
.comment-name{font-size:13px;font-weight:700;color:var(--ink);}
.comment-date{font-size:11.5px;color:var(--sub2);}
.comment-body{font-size:14px;color:#2E3238;line-height:1.7;white-space:pre-wrap;word-break:break-word;}
.comment-empty{font-size:13px;color:var(--sub2);padding:12px 0;}

/* Nexty AI 트렌드 Q&A floating button + panel */
.ai-ask-wrap{position:fixed;right:20px;bottom:calc(20px + env(safe-area-inset-bottom, 0px));z-index:50;display:flex;align-items:center;}
@media (max-width:640px){.ai-ask-wrap{bottom:calc(16px + env(safe-area-inset-bottom, 0px));right:16px;}}
.ai-ask-fab{position:static;display:inline-flex;align-items:center;gap:9px;appearance:none;cursor:pointer;font-family:inherit;background:var(--accent);color:#fff;border:none;border-radius:999px;padding:9px 20px 9px 9px;font-size:15px;font-weight:700;box-shadow:0 6px 16px rgba(0,0,0,.22);transition:transform .2s ease;}
.ai-ask-fab:hover{transform:translateY(-2px);}
.nexty-avatar{width:60px;height:60px;margin:-7px;flex:0 0 auto;display:block;background:url(assets/brand/nexty-pixel-idle.png) 0 0/5760px 60px no-repeat;image-rendering:pixelated;animation:nexty-sprite 3.2s steps(96) infinite;}
.nexty-avatar.thinking{background-image:url(assets/brand/nexty-pixel-think.png);}
@keyframes nexty-sprite{to{background-position-x:-5760px;}}
/* callout pops to the left of the pill, so the column above it stays free for the scroll-top button */
.nexty-callout{position:absolute;right:calc(100% + 10px);top:50%;white-space:nowrap;background:#fff;color:var(--ink);font-size:13.5px;font-weight:700;padding:9px 14px;border-radius:10px;box-shadow:0 6px 16px rgba(0,0,0,.16);opacity:0;translate:6px -50%;pointer-events:none;animation:nexty-callout-pop 8s ease-in-out infinite;}
.nexty-callout::after{content:'';position:absolute;right:-5px;top:50%;margin-top:-5px;width:10px;height:10px;background:#fff;rotate:45deg;}
@keyframes nexty-callout-pop{0%,55%{opacity:0;translate:6px -50%;}62%,80%{opacity:1;translate:0 -50%;}88%,100%{opacity:0;translate:6px -50%;}}
@media (max-width:640px){
.ai-ask-fab{gap:7px;padding:5px 15px 5px 5px;font-size:13.5px;box-shadow:0 4px 12px rgba(0,0,0,.2);}
.ai-ask-fab .nexty-avatar{margin:-11px;}
.nexty-callout{font-size:12.5px;padding:7px 11px;}
}
.ai-ask-wrap.panel-open{display:none;}
@media (prefers-reduced-motion: reduce){.nexty-avatar{animation:none;}.nexty-callout{animation:none;opacity:0;}}
.ai-panel-overlay{position:fixed;inset:0;background:transparent;z-index:99;display:none;}
.ai-panel-overlay.open{display:block;}
.ai-panel{position:fixed;right:20px;bottom:160px;top:auto;width:400px;max-width:calc(100vw - 32px);max-height:calc(100vh - 186px);background:#fff;border-radius:16px;box-shadow:0 20px 48px rgba(16,24,40,.18), 0 2px 10px rgba(16,24,40,.08);z-index:100;opacity:0;transform:translateY(10px) scale(.98);transform-origin:bottom right;pointer-events:none;transition:opacity .18s ease, transform .18s cubic-bezier(.4,0,.2,1);display:flex;flex-direction:column;overflow:hidden;}
.ai-panel.open{opacity:1;transform:translateY(0) scale(1);pointer-events:auto;}
@media (max-width:640px){.ai-panel{top:auto;bottom:0;right:0;left:0;width:100%;max-width:100%;max-height:80vh;border-radius:16px 16px 0 0;transform:translateY(16px);}
.ai-panel.open{transform:translateY(0);}}
.ai-panel-header{display:flex;align-items:flex-start;gap:12px;padding:18px 18px 14px;border-bottom:1px solid var(--line);}
.ai-panel-avatar.nexty-avatar{margin:-10px -12px -12px;}
.ai-panel-title{flex:1;font-size:16.5px;font-weight:700;line-height:1.5;margin:0;}
.ai-panel-sub{font-size:13px;color:var(--sub2);margin:2px 0 0;}
.ai-panel-close{flex:0 0 auto;appearance:none;cursor:pointer;background:none;border:none;font-size:26px;color:var(--sub2);line-height:1;padding:0;}
.ai-panel-close:hover{color:var(--ink);}
.ai-panel-body{flex:1;min-height:0;overflow-y:auto;padding:18px;display:flex;flex-direction:column;gap:14px;}
.ai-msg{font-size:15.5px;line-height:1.7;white-space:pre-wrap;word-break:break-word;}
.ai-msg strong{font-weight:700;color:var(--accent);}
.ai-suggestions{display:flex;flex-wrap:wrap;gap:8px;}
.ai-suggestion-chip{appearance:none;cursor:pointer;font-family:inherit;background:var(--accent-dim);color:var(--accent);border:1px solid transparent;border-radius:999px;padding:8px 14px;font-size:13.5px;font-weight:600;text-align:left;transition:background .15s ease;}
.ai-suggestion-chip:hover{background:#DCE9FD;}
.ai-msg-user{align-self:flex-end;max-width:85%;background:var(--ink);color:#fff;border-radius:12px 12px 2px 12px;padding:9px 13px;}
.ai-msg-bot{align-self:flex-start;max-width:92%;background:#F2F2F2;color:var(--ink);border-radius:12px 12px 12px 2px;padding:9px 13px;}
.ai-msg-bot.loading{color:var(--sub2);font-style:italic;}
.ai-panel-form{display:flex;gap:8px;padding:14px 18px;border-top:1px solid var(--line);flex:0 0 auto;}
.ai-panel-input{flex:1;min-width:0;padding:11px 14px;border:1px solid var(--line);border-radius:8px;font-family:inherit;font-size:15.5px;color:var(--ink);}
.ai-panel-input:focus{outline:none;border-color:var(--accent);}
.ai-panel-send{flex:0 0 auto;appearance:none;cursor:pointer;font-family:inherit;background:var(--ink);color:#fff;border:none;font-weight:700;font-size:15px;padding:11px 18px;border-radius:8px;}
.ai-panel-send:hover{background:var(--accent);}
.ai-panel-send:disabled{opacity:.5;cursor:default;}

/* 공지 바 + 모달 */
.notice-bar{display:flex;align-items:center;gap:12px;width:100%;appearance:none;cursor:pointer;font-family:inherit;text-align:left;background:var(--accent-dim);border:1px solid #BCD4FA;border-radius:10px;padding:16px 18px;margin:16px 0 0;color:var(--ink);font-size:15px;line-height:1.5;transition:background .15s ease, box-shadow .15s ease;}
.notice-bar:hover{box-shadow:0 4px 14px rgba(24,104,224,.15);}
.notice-bar{animation:notice-pulse 2.8s ease-in-out infinite;}
.notice-bar:hover{animation-play-state:paused;}
@keyframes notice-pulse{0%,100%{box-shadow:0 0 0 0 rgba(24,104,224,0);border-color:#BCD4FA;}50%{box-shadow:0 0 0 4px rgba(24,104,224,.14);border-color:#8DB6F5;}}
.notice-tag{animation:notice-tag-blink 2.8s ease-in-out infinite;}
@keyframes notice-tag-blink{0%,100%{opacity:1;}50%{opacity:.55;}}
.notice-bar.seen,.notice-bar.seen .notice-tag{animation:none;}
@media (prefers-reduced-motion: reduce){.notice-bar,.notice-tag{animation:none;}}
.notice-bar:hover{background:#DCE9FD;}
.notice-bar:focus-visible{outline:2px solid var(--accent);outline-offset:2px;}
.notice-tag{flex:0 0 auto;background:var(--accent);color:#fff;font-size:12px;font-weight:700;letter-spacing:.04em;padding:4px 10px;border-radius:5px;}
.notice-text{flex:1 1 auto;min-width:0;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.notice-new{width:8px;height:8px;border-radius:50%;background:#E5484D;flex:0 0 auto;}
.notice-bar.seen .notice-new{display:none;}
.notice-more{flex:0 0 auto;color:#fff;background:var(--accent);font-weight:700;font-size:13px;padding:7px 14px;border-radius:999px;}
@media (max-width:640px){.notice-text{white-space:normal;}.notice-more{display:none;}}
.notice-modal{border:none;padding:0;border-radius:16px;width:min(640px, calc(100vw - 32px));max-height:min(86vh, 860px);box-shadow:0 24px 60px rgba(16,24,40,.25);color:var(--ink);background:#fff;}
.notice-modal::backdrop{background:rgba(17,18,20,.45);}
.notice-modal[open]{display:flex;flex-direction:column;}
.notice-head{display:flex;align-items:flex-start;gap:12px;padding:22px 22px 14px;border-bottom:1px solid var(--line);}
.notice-head-txt{flex:1;min-width:0;}
.notice-date{font-size:12px;color:var(--sub2);font-weight:600;}
.notice-title{font-size:19px;font-weight:700;line-height:1.4;margin:4px 0 0;letter-spacing:-.01em;}
.notice-close{flex:0 0 auto;appearance:none;cursor:pointer;background:none;border:none;font-size:26px;color:var(--sub2);line-height:1;padding:0;}
.notice-close:hover{color:var(--ink);}
.notice-body{overflow-y:auto;padding:18px 22px 24px;font-size:14px;line-height:1.7;}
.notice-body h3{font-size:14.5px;font-weight:700;margin:22px 0 8px;}
.notice-body h3:first-child{margin-top:0;}
.notice-body p{margin:0 0 8px;color:var(--sub);}
.notice-body b{color:var(--accent);}
.notice-why{background:#F7F7F7;border-radius:10px;padding:14px 16px;color:var(--sub);font-size:13.5px;}
.notice-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:10px;}
.notice-list li{display:flex;gap:10px;}
.notice-num{flex:0 0 22px;height:22px;border-radius:50%;background:var(--ink);color:#fff;font-size:12px;line-height:1;font-weight:700;display:flex;align-items:center;justify-content:center;margin-top:1px;}
.notice-list strong{display:block;font-weight:700;color:var(--ink);}
.notice-list li > div > span{color:var(--sub);font-size:13.5px;}
.src-group{margin:0 0 12px;}
.src-label{font-size:12px;font-weight:700;color:var(--ink);margin:0 0 6px;}
.src-chips{display:flex;flex-wrap:wrap;gap:6px;}
.src-chip{font-size:12px;color:var(--sub);border:1px solid var(--line);border-radius:999px;padding:3px 10px;}


/* ================================================================
   U PLEAT Design System layer (upleat.com 기준)
   - surface #101010 · text #E0E0E0 · muted #999 / #7A7A7A
   - brand blue #0029D2 (작은 표시·버튼에만)
   - IBM Plex Sans KR(-0.03em) · Geist Mono(라벨) · Inter Light(디스플레이)
   라이트가 기본, <html data-theme="dark">일 때 다크 토큰 적용.
   ================================================================ */
/* 라이트(기본) — upleat.com 밝은 섹션 톤 */
:root{
  --bg:#F3F3F3; --card:#FFFFFF; --raise:#E9E9E9;
  --ink:#1F1F1F; --ink-strong:#101010; --sub:#7A7A7A; --sub2:#999999;
  --line:#E0E0E0; --line-strong:#D4D4D4;
  --on-ink:#FFFFFF; --body2:#3A3A3A;
  --accent:#0029D2; --accent-hover:#1A3FE0; --accent-dim:rgba(0,41,210,.05); --accent-line:rgba(0,41,210,.3);
  --notice-hover:rgba(0,41,210,.09); --pulse:rgba(0,41,210,.16); --pulse-border:#5C78F0;
  --pop-shadow:0 20px 48px rgba(16,16,16,.14), 0 2px 8px rgba(16,16,16,.06); --backdrop:rgba(16,16,16,.4);
  --shadow:none;
  --mono:"Geist Mono",ui-monospace,monospace;
  --display:"Inter","IBM Plex Sans KR",sans-serif;
  color-scheme:light;
}
/* 다크 — upleat.com 기본 화면 톤 */
:root[data-theme="dark"]{
  --bg:#101010; --card:#161616; --raise:#1F1F1F;
  --ink:#E0E0E0; --ink-strong:#FFFFFF; --sub:#999999; --sub2:#7A7A7A;
  --line:rgba(229,229,229,.14); --line-strong:rgba(229,229,229,.3);
  --on-ink:#101010; --body2:#CFCFCF;
  --accent-dim:rgba(0,41,210,.16); --accent-line:rgba(0,41,210,.55);
  --notice-hover:rgba(0,41,210,.24); --pulse:rgba(0,41,210,.28); --pulse-border:#3D5BFF;
  --pop-shadow:0 20px 48px rgba(0,0,0,.6); --backdrop:rgba(0,0,0,.65);
  color-scheme:dark;
}
body{background:var(--bg);color:var(--ink);letter-spacing:-.02em;}
::selection{background:var(--accent);color:#fff;}

/* 헤더 — upleat.com 내비게이션처럼 배경과 이어지는 미니멀 바 */
.nl-head{background:var(--bg);}
.nl-head-row{padding-top:30px;padding-bottom:26px;}
.nl-logo{display:inline-flex;align-items:baseline;gap:12px;font-size:inherit;}
.nl-logo-mark{font-family:var(--display);font-weight:700;font-size:22px;letter-spacing:.02em;color:var(--ink-strong);}
.nl-logo-sub{font-family:var(--mono);font-size:13px;color:var(--sub);letter-spacing:0;}
.nl-search{flex:0 1 420px;height:40px;border-bottom:1px solid var(--line-strong);}
.nl-search input{background:transparent;color:var(--ink);font-size:15px;padding:0 4px;letter-spacing:-.03em;}
.nl-search input::placeholder{color:var(--sub2);}
.nl-search input:focus{background:transparent;box-shadow:none;}
.nl-search:focus-within{border-bottom-color:var(--ink);}
.nl-search-btn{flex:0 0 auto;background:transparent;color:var(--ink);font-family:var(--mono);font-weight:500;font-size:13px;letter-spacing:.04em;padding:0 4px 0 16px;}
.nl-search-btn:hover{background:transparent;color:var(--ink-strong);}
.nl-nav{background:var(--bg);border-bottom:1px solid var(--line);margin-bottom:0;}
.nl-tabs{background:transparent;padding-left:0;gap:36px;}
.nl-nav-bar{height:52px;}
.nl-date{font-family:var(--mono);font-size:13px;color:var(--sub2);letter-spacing:0;white-space:nowrap;}
.nl-nav-right{display:flex;align-items:center;gap:18px;}
.theme-toggle{display:inline-flex;align-items:center;gap:7px;height:30px;padding:0 12px 0 10px;border:1px solid var(--line-strong);border-radius:999px;background:transparent;color:var(--ink);font-family:var(--mono);font-size:12px;letter-spacing:0;cursor:pointer;transition:border-color .15s ease, background .15s ease;}
.theme-toggle:hover{border-color:var(--ink);}
.theme-toggle:focus-visible{outline:2px solid var(--accent);outline-offset:2px;}
.theme-toggle svg{display:block;flex:0 0 14px;width:14px;height:14px;}
.theme-toggle .ic-sun{display:none;}
:root[data-theme="dark"] .theme-toggle .ic-sun{display:block;}
:root[data-theme="dark"] .theme-toggle .ic-moon{display:none;}
.pill-btn{padding:0;font-family:"IBM Plex Sans KR",sans-serif;font-weight:400;font-size:16px;letter-spacing:-.03em;color:var(--sub);position:relative;}
.pill-btn:hover:not(.active){background:transparent;color:var(--ink);}
.pill-btn.active{background:transparent;color:var(--ink-strong);}
.pill-btn.active::after{content:"";position:absolute;left:0;right:0;bottom:-1px;height:2px;background:var(--accent);}
@media (max-width:760px){
  .nl-head-row{padding-top:20px;padding-bottom:14px;gap:14px;}
  .nl-logo-mark{font-size:20px;}
  .nl-search{flex:none;}
  .nl-tabs{gap:24px;}
  .pill-btn{font-size:15px;}
}

/* 페이지 타이틀 — Journal 헤더 구성 */
.page-hero{display:grid;grid-template-columns:1fr 1fr;align-items:end;gap:32px;padding:72px 0 56px;}
.page-title{font-family:var(--display);font-weight:300;font-size:clamp(56px, 8vw, 96px);line-height:.95;letter-spacing:-.03em;color:var(--ink);margin:0;}
.page-desc{font-size:16px;line-height:1.6;letter-spacing:-.03em;color:var(--ink);margin:0 0 10px;word-break:keep-all;}
@media (max-width:760px){.page-hero{grid-template-columns:1fr;gap:18px;padding:40px 0 32px;}}
header.site{margin-bottom:0;}
.header-row{border-top:1px solid var(--line);padding:18px 0;}
.feed-count{font-family:var(--mono);font-size:13px;color:var(--sub2);}
.region-tab-row{gap:24px;}
.region-tab-btn{font-family:var(--mono);font-size:13px;font-weight:400;color:var(--sub2);letter-spacing:0;}
.region-tab-btn.active{color:var(--ink-strong);font-weight:500;}
.region-tab-btn:hover:not(.active){color:var(--ink);}

/* 공지 바 / 모달 */
.notice-bar{background:var(--accent-dim);border:1px solid var(--accent-line);border-radius:4px;color:var(--ink);}
.notice-bar:hover{background:var(--notice-hover);box-shadow:none;}
@keyframes notice-pulse{0%,100%{box-shadow:0 0 0 0 rgba(0,41,210,0);border-color:var(--accent-line);}50%{box-shadow:0 0 0 4px var(--pulse);border-color:var(--pulse-border);}}
.notice-tag{border-radius:2px;font-family:var(--mono);font-weight:500;}
.notice-more{border-radius:999px;}
.notice-modal{background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:6px;box-shadow:var(--pop-shadow);}
.notice-modal::backdrop{background:var(--backdrop);}
.notice-head{border-bottom-color:var(--line);}
.notice-date{font-family:var(--mono);color:var(--sub2);}
.notice-close:hover{color:var(--ink-strong);}
.notice-why{background:var(--raise);color:var(--sub);border-radius:4px;}
.notice-body p,.notice-list li > div > span{color:var(--sub);}
.notice-body b{color:var(--ink-strong);}
.notice-list strong{color:var(--ink);}
.notice-num{background:var(--ink);color:var(--on-ink);}
.src-label{font-family:var(--mono);font-weight:500;color:var(--ink);}
.src-chip{border-color:var(--line-strong);color:var(--sub);border-radius:4px;}

/* 피드 — Journal 목록처럼 헤어라인 행 */
.feed-item{border-bottom:1px solid var(--line);}
.feed-thumb{background:var(--raise);border-radius:4px;}
.feed-thumb img{filter:saturate(.9);}
.feed-eyebrow{background:transparent;color:var(--sub);font-family:var(--mono);font-size:13px;font-weight:400;letter-spacing:0;padding:0;border-radius:0;}
.feed-hashtag{font-family:var(--mono);font-size:13px;font-weight:400;color:var(--sub2);}
.feed-title{font-weight:500;letter-spacing:-.03em;color:var(--ink);}
.feed-item:hover .feed-title{color:var(--ink-strong);text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:5px;}
.feed-summary{color:var(--sub);letter-spacing:-.03em;}
.feed-summary b{color:var(--ink);font-weight:600;}
.badge-new{background:var(--accent);border-radius:2px;font-family:var(--mono);font-weight:500;}
.feed-src-name{font-family:var(--mono);font-weight:400;color:var(--sub);}
.feed-date,.feed-dot{font-family:var(--mono);color:var(--sub2);}
.comment-fab{background:transparent;border-color:var(--line-strong);color:var(--sub);}
.comment-fab:hover{border-color:var(--ink);color:var(--ink);}
.loadmore-btn{background:transparent;border:1px solid var(--line-strong);color:var(--ink);border-radius:999px;box-shadow:none;font-weight:500;}
.loadmore-btn:hover{border-color:var(--ink);color:var(--ink-strong);}
.no-results{font-family:var(--mono);}
.rail-strip{border-top-color:var(--line);}
.rail-strip h3{font-family:var(--mono);font-weight:500;color:var(--sub);}
.rail-text{color:var(--ink);}
.rail-text b{color:var(--ink-strong);}
.rail-date{font-family:var(--mono);}
.scrolltop{background:var(--ink);color:var(--on-ink);box-shadow:none;}

/* 댓글 패널 */
.comment-panel{background:var(--card);border:1px solid var(--line);border-radius:6px;box-shadow:var(--pop-shadow);}
.comment-panel-header{border-bottom-color:var(--line);}
.comment-identity strong{color:var(--ink-strong);}
.comment-textarea{background:var(--raise);color:var(--ink);border-color:var(--line);border-radius:4px;}
.comment-textarea:focus{border-color:var(--ink);}
.comment-submit-btn{background:var(--accent);color:#fff;border-radius:999px;}
.comment-submit-btn:hover{background:var(--accent-hover);}
.comment-item{border-bottom-color:var(--line);}
.comment-body{color:var(--body2);}
.comment-date{font-family:var(--mono);}

/* Nexty AI 패널 */
.nexty-callout{background:var(--card);color:var(--ink);box-shadow:var(--pop-shadow);}
.nexty-callout::after{background:var(--card);}
.ai-panel{background:var(--card);border:1px solid var(--line);border-radius:6px;box-shadow:var(--pop-shadow);}
.ai-panel-header{border-bottom-color:var(--line);}
.ai-suggestion-chip{background:var(--raise);color:var(--ink);border-color:var(--line);}
.ai-suggestion-chip:hover{background:var(--accent-dim);border-color:var(--accent-line);}
.ai-msg strong{color:var(--ink-strong);}
.ai-msg-user{background:var(--ink);color:var(--on-ink);}
.ai-msg-bot{background:var(--raise);color:var(--ink);}
.ai-panel-form{border-top-color:var(--line);}
.ai-panel-input{background:var(--raise);color:var(--ink);border-color:var(--line);border-radius:4px;}
.ai-panel-input:focus{border-color:var(--ink);}
.ai-panel-send{background:var(--accent);color:#fff;border-radius:999px;}
"""

SCROLLTOP_SCRIPT = """
<button class="scrolltop" id="scrolltop" aria-label="맨 위로">↑</button>
<script>
(function(){
  var btn = document.getElementById('scrolltop');
  window.addEventListener('scroll', function(){
    if (window.scrollY > 400) btn.classList.add('show'); else btn.classList.remove('show');
  });
  btn.addEventListener('click', function(){
    if (window.__lenis) window.__lenis.scrollTo(0, { duration: 1.1 });
    else window.scrollTo({top:0, behavior:'smooth'});
  });
})();
</script>
"""

LENIS_SCRIPT = """
<script src="https://unpkg.com/lenis@1.3.27/dist/lenis.min.js"></script>
<script>
(function(){
  if (!window.Lenis) return;
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  var lenis = new Lenis({
    duration: 1.1,
    easing: function (t) { return Math.min(1, 1.001 - Math.pow(2, -10 * t)); },
    wheelMultiplier: 1,
    touchMultiplier: 1.2,
    smoothWheel: true
  });
  window.__lenis = lenis;
  function raf(time){
    lenis.raf(time);
    requestAnimationFrame(raf);
  }
  requestAnimationFrame(raf);
})();
</script>
"""

FEED_SCRIPT = """
<script>
(function(){
  var PAGE_SIZE = 12;
  var items = Array.prototype.slice.call(document.querySelectorAll('.feed-item'));
  var loadBtn = document.getElementById('loadMoreBtn');
  var noResults = document.getElementById('noResults');
  var searchInput = document.getElementById('searchInput');
  var searchForm = searchInput ? searchInput.closest('form') : null;
  var pillBtns = Array.prototype.slice.call(document.querySelectorAll('.pill-btn'));
  var regionBtns = Array.prototype.slice.call(document.querySelectorAll('.region-tab-btn'));

  var params = new URLSearchParams(location.search);
  var state = { cat: params.get('cat') || 'all', region: params.get('region') || 'all', q: (params.get('q') || '').trim().toLowerCase(), visible: PAGE_SIZE };
  if (searchInput && params.get('q')) searchInput.value = params.get('q');
  pillBtns.forEach(function(b){ b.classList.toggle('active', b.dataset.cat === state.cat); });
  regionBtns.forEach(function(b){ b.classList.toggle('active', b.dataset.region === state.region); });

  function matches(item){
    if (state.cat !== 'all' && item.dataset.cat !== state.cat) return false;
    if (state.region !== 'all' && item.dataset.region !== state.region) return false;
    if (state.q && item.dataset.search.indexOf(state.q) === -1) return false;
    return true;
  }

  function render(){
    var shown = 0, matched = 0;
    items.forEach(function(item){
      var ok = matches(item);
      if (ok) matched++;
      var within = ok && shown < state.visible;
      item.style.display = ok ? '' : 'none';
      item.classList.toggle('hidden-initial', ok && !within);
      if (within) shown++;
    });
    var hasMore = matched > state.visible;
    loadBtn.style.display = hasMore ? '' : 'none';
    noResults.style.display = (matched === 0) ? '' : 'none';
    return hasMore;
  }

  function loadMore(){
    state.visible += PAGE_SIZE;
    render();
  }

  if (searchForm) searchForm.addEventListener('submit', function(e){ e.preventDefault(); });
  searchInput.addEventListener('input', function(){
    state.q = this.value.trim().toLowerCase();
    state.visible = PAGE_SIZE;
    render();
  });
  pillBtns.forEach(function(btn){
    btn.addEventListener('click', function(e){
      e.preventDefault();
      pillBtns.forEach(function(b){ b.classList.remove('active'); });
      btn.classList.add('active');
      state.cat = btn.dataset.cat;
      state.visible = PAGE_SIZE;
      render();
    });
  });
  regionBtns.forEach(function(btn){
    btn.addEventListener('click', function(){
      regionBtns.forEach(function(b){ b.classList.remove('active'); });
      btn.classList.add('active');
      state.region = btn.dataset.region;
      state.visible = PAGE_SIZE;
      render();
    });
  });
  loadBtn.addEventListener('click', loadMore);

  render();

  // auto-expand as the user scrolls near the load-more button, no click needed
  var sentinel = document.getElementById('loadMoreWrap') || loadBtn;
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function(entries){
      entries.forEach(function(entry){
        if (entry.isIntersecting && loadBtn.style.display !== 'none') loadMore();
      });
    }, { rootMargin: '600px 0px' });
    io.observe(sentinel);
  }
  // backup check on scroll in case IntersectionObserver misses a fast/jump scroll
  var scrollCheckQueued = false;
  window.addEventListener('scroll', function(){
    if (scrollCheckQueued || loadBtn.style.display === 'none') return;
    scrollCheckQueued = true;
    requestAnimationFrame(function(){
      scrollCheckQueued = false;
      if (loadBtn.style.display === 'none') return;
      var r = sentinel.getBoundingClientRect();
      if (r.top < window.innerHeight + 600) loadMore();
    });
  }, { passive: true });
})();
</script>
"""

SCROLL_REVEAL_SCRIPT = """
<script>
(function(){
  var targets = Array.prototype.slice.call(document.querySelectorAll('.feed-item, .rail-item'));
  if (!targets.length) return;
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  targets.forEach(function(el){ el.classList.add('scroll-reveal'); });
  if (reduceMotion || !('IntersectionObserver' in window)) {
    targets.forEach(function(el){ el.classList.add('in-view'); });
    return;
  }
  var io = new IntersectionObserver(function(entries){
    entries.forEach(function(entry){
      if (entry.isIntersecting) {
        entry.target.classList.add('in-view');
        io.unobserve(entry.target);
      }
    });
  }, { threshold: 0.08, rootMargin: '0px 0px -40px 0px' });
  targets.forEach(function(el){ io.observe(el); });
})();
</script>
"""

COMMENT_PANEL_SCRIPT = """
<div class="comment-panel-overlay" id="commentPanelOverlay"></div>
<aside class="comment-panel" id="commentPanel">
  <div class="comment-panel-header">
    <h3 class="comment-panel-title" id="commentPanelTitle"></h3>
    <button class="comment-panel-close" id="commentPanelClose" aria-label="닫기">&times;</button>
  </div>
  <div class="comment-panel-body" data-lenis-prevent>
    <p class="comment-identity">지금 <strong class="anon-name" id="panelAnonName">익명</strong>으로 댓글을 남길 수 있어요.</p>
    <form class="comment-form" id="commentPanelForm">
      <textarea class="comment-textarea" id="commentPanelTextarea" placeholder="의견을 남겨주세요" maxlength="2000" required></textarea>
      <button type="submit" class="comment-submit-btn">댓글 등록</button>
    </form>
    <div class="comment-list" id="commentPanelList"></div>
    <p class="comment-empty" id="commentPanelEmpty" style="display:none">아직 댓글이 없어요. 첫 댓글을 남겨보세요.</p>
  </div>
</aside>
<script>
(function(){
  var WORKER_URL = "%s";
  var ANIMALS = ["여우","너구리","고양이","강아지","수달","판다","펭귄","부엉이","다람쥐","햄스터","토끼","고슴도치","코알라","캥거루","라마","알파카","플라밍고","두더지","미어캣","오소리","비버","사막여우","북극곰","바다표범","돌고래","수리부엉이","삵","담비","산양","꽃사슴"];

  function getAnonName(){
    try {
      var saved = localStorage.getItem('upleat_anon_name');
      if (saved) return saved;
    } catch(e){}
    var name = '익명의 ' + ANIMALS[Math.floor(Math.random() * ANIMALS.length)];
    try { localStorage.setItem('upleat_anon_name', name); } catch(e){}
    return name;
  }

  function escapeHtml(s){
    var div = document.createElement('div');
    div.textContent = s;
    return div.innerHTML;
  }

  function pad2(n){ return (n < 10 ? '0' : '') + n; }

  function formatDate(iso){
    try {
      var d = new Date(iso);
      return d.getFullYear() + '.' + pad2(d.getMonth()+1) + '.' + pad2(d.getDate()) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
    } catch(e){ return ''; }
  }

  function kstDateStr(d){
    var kst = new Date(d.getTime() + (9 * 60 - d.getTimezoneOffset()) * 60000);
    return kst.getFullYear() + '-' + pad2(kst.getMonth()+1) + '-' + pad2(kst.getDate());
  }

  function isToday(iso){
    try { return kstDateStr(new Date(iso)) === kstDateStr(new Date()); } catch(e){ return false; }
  }

  var anonName = getAnonName();
  document.getElementById('panelAnonName').textContent = anonName;

  var overlay = document.getElementById('commentPanelOverlay');
  var panel = document.getElementById('commentPanel');
  var titleEl = document.getElementById('commentPanelTitle');
  var listEl = document.getElementById('commentPanelList');
  var emptyEl = document.getElementById('commentPanelEmpty');
  var form = document.getElementById('commentPanelForm');
  var textarea = document.getElementById('commentPanelTextarea');
  var submitBtn = form.querySelector('.comment-submit-btn');
  var currentPageId = null;

  function updateCountBadge(pageId, n, hasToday){
    var item = document.querySelector('.feed-item[data-id="' + pageId + '"]');
    if (!item) return;
    var btn = item.querySelector('.comment-fab');
    if (!btn) return;
    btn.querySelector('.cc-num').textContent = n > 0 ? n : '';
    var badge = btn.querySelector('.comment-fab-new');
    if (badge) badge.style.display = hasToday ? 'inline-flex' : 'none';
  }

  function renderList(comments){
    if (!comments.length){
      listEl.innerHTML = '';
      emptyEl.style.display = '';
      return;
    }
    emptyEl.style.display = 'none';
    listEl.innerHTML = comments.map(function(c){
      var newBadge = isToday(c.created_at) ? '<span class="badge-new">N</span>' : '';
      return '<div class="comment-item"><div class="comment-head"><span class="comment-name">' + escapeHtml(c.name) + '</span>' + newBadge + '<span class="comment-date">' + formatDate(c.created_at) + '</span></div><div class="comment-body">' + escapeHtml(c.body) + '</div></div>';
    }).join('');
  }

  function loadComments(pageId){
    fetch(WORKER_URL + '/api/comments?page=' + encodeURIComponent(pageId))
      .then(function(r){ return r.json(); })
      .then(function(data){
        var comments = data.comments || [];
        if (pageId === currentPageId) renderList(comments);
        updateCountBadge(pageId, comments.length, comments.some(function(c){ return isToday(c.created_at); }));
      })
      .catch(function(){ /* fail quietly */ });
  }

  function openPanel(pageId, title){
    currentPageId = pageId;
    titleEl.textContent = title || '';
    listEl.innerHTML = '';
    emptyEl.style.display = 'none';
    textarea.value = '';
    panel.classList.add('open');
    overlay.classList.add('open');
    loadComments(pageId);
  }

  function closePanel(){
    panel.classList.remove('open');
    overlay.classList.remove('open');
    currentPageId = null;
  }

  document.querySelectorAll('.comment-fab').forEach(function(btn){
    btn.addEventListener('click', function(e){
      e.preventDefault();
      e.stopPropagation();
      openPanel(btn.dataset.id, btn.dataset.title);
    });
    btn.addEventListener('keydown', function(e){
      if (e.key === 'Enter' || e.key === ' '){
        e.preventDefault();
        e.stopPropagation();
        openPanel(btn.dataset.id, btn.dataset.title);
      }
    });
  });
  document.querySelectorAll('.rail-text[data-id]').forEach(function(el){
    el.addEventListener('click', function(e){
      e.preventDefault();
      openPanel(el.dataset.id, el.dataset.title);
    });
  });

  document.getElementById('commentPanelClose').addEventListener('click', closePanel);
  overlay.addEventListener('click', closePanel);
  document.addEventListener('keydown', function(e){
    if (e.key === 'Escape' && panel.classList.contains('open')) closePanel();
  });

  form.addEventListener('submit', function(e){
    e.preventDefault();
    var body = textarea.value.trim();
    if (!body || !currentPageId) return;
    var pageId = currentPageId;
    submitBtn.disabled = true;
    fetch(WORKER_URL + '/api/comments', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ page: pageId, name: anonName, body: body })
    }).then(function(r){ return r.json(); })
      .then(function(res){
        if (res.ok){
          textarea.value = '';
          loadComments(pageId);
        }
      })
      .catch(function(){})
      .finally(function(){ submitBtn.disabled = false; });
  });

  // initial comment-count badges for every row in the feed
  fetch(WORKER_URL + '/api/comments/counts')
    .then(function(r){ return r.json(); })
    .then(function(data){
      var counts = data.counts || {};
      Object.keys(counts).forEach(function(pageId){
        var c = counts[pageId];
        updateCountBadge(pageId, c.n, isToday(c.latest));
      });
    })
    .catch(function(){ /* fail quietly */ });
})();
</script>
""" % COMMENTS_WORKER_URL

AI_ASK_SCRIPT = """
<div class="ai-ask-wrap" id="aiAskWrap">
  <span class="nexty-callout">저한테 물어보세요!</span>
  <button class="ai-ask-fab" id="aiAskFab">
    <span class="nexty-avatar" role="img" aria-label="Nexty"></span>
    Nexty에게 묻기
  </button>
</div>
<div class="ai-panel-overlay" id="aiPanelOverlay"></div>
<aside class="ai-panel" id="aiPanel">
  <div class="ai-panel-header">
    <span class="ai-panel-avatar nexty-avatar" id="aiPanelAvatar" role="img" aria-label="Nexty"></span>
    <div style="flex:1">
      <h3 class="ai-panel-title">Nexty</h3>
      <p class="ai-panel-sub">최근 며칠간의 트렌드 기사를 바탕으로 답해요</p>
    </div>
    <button class="ai-panel-close" id="aiPanelClose" aria-label="닫기">&times;</button>
  </div>
  <div class="ai-panel-body" id="aiPanelBody" data-lenis-prevent>
    <div class="ai-msg ai-msg-bot">안녕하세요, 저는 Nexty예요! 최근 UPLEAT 트렌드 기사에 대해 궁금한 걸 물어보세요.</div>
    <div class="ai-suggestions" id="aiSuggestions">
      <button type="button" class="ai-suggestion-chip" data-q="오늘 AI 쪽 트렌드 뭐가 있었어?">오늘 AI 쪽 트렌드 뭐가 있었어?</button>
      <button type="button" class="ai-suggestion-chip" data-q="최근 UX 트렌드 알려줘">최근 UX 트렌드 알려줘</button>
      <button type="button" class="ai-suggestion-chip" data-q="국내 소식만 요약해줘">국내 소식만 요약해줘</button>
    </div>
  </div>
  <form class="ai-panel-form" id="aiPanelForm">
    <input class="ai-panel-input" id="aiPanelInput" type="text" placeholder="질문을 입력하세요" maxlength="300" required autocomplete="off">
    <button type="submit" class="ai-panel-send">전송</button>
  </form>
</aside>
<script>
(function(){
  var WORKER_URL = "%s";
  var wrap = document.getElementById('aiAskWrap');
  var fab = document.getElementById('aiAskFab');
  var overlay = document.getElementById('aiPanelOverlay');
  var panel = document.getElementById('aiPanel');
  var body = document.getElementById('aiPanelBody');
  var form = document.getElementById('aiPanelForm');
  var input = document.getElementById('aiPanelInput');
  var sendBtn = form.querySelector('.ai-panel-send');

  function escapeHtml(s){
    var div = document.createElement('div');
    div.textContent = s;
    return div.innerHTML;
  }

  function addMsg(text, who){
    var div = document.createElement('div');
    div.className = 'ai-msg ai-msg-' + who;
    div.innerHTML = escapeHtml(text).replace(/\\n/g, '<br>');
    body.appendChild(div);
    body.scrollTop = body.scrollHeight;
    return div;
  }

  function parseBoldSegments(text){
    var segments = [];
    var re = /\\*\\*(.+?)\\*\\*/g;
    var lastIndex = 0;
    var m;
    while ((m = re.exec(text)) !== null) {
      if (m.index > lastIndex) segments.push({ text: text.slice(lastIndex, m.index), bold: false });
      segments.push({ text: m[1], bold: true });
      lastIndex = re.lastIndex;
    }
    if (lastIndex < text.length) segments.push({ text: text.slice(lastIndex), bold: false });
    return segments;
  }

  function typeIntoElement(el, text){
    el.textContent = '';
    var segments = parseBoldSegments(text);
    var segIdx = 0, charIdx = 0;
    var container = null;
    var CHARS_PER_TICK = 2;
    var TICK_MS = 16;
    function tick(){
      var n = 0;
      while (segIdx < segments.length && n < CHARS_PER_TICK) {
        var seg = segments[segIdx];
        if (charIdx >= seg.text.length) {
          segIdx++; charIdx = 0; container = null;
          continue;
        }
        var target = el;
        if (seg.bold) {
          if (!container) {
            container = document.createElement('strong');
            el.appendChild(container);
          }
          target = container;
        }
        var ch = seg.text.charAt(charIdx);
        if (ch === '\\n') {
          target.appendChild(document.createElement('br'));
        } else {
          target.appendChild(document.createTextNode(ch));
        }
        charIdx++; n++;
      }
      body.scrollTop = body.scrollHeight;
      if (segIdx < segments.length) setTimeout(tick, TICK_MS);
    }
    tick();
  }

  function openPanel(){
    panel.classList.add('open');
    overlay.classList.add('open');
    wrap.classList.add('panel-open');
    setTimeout(function(){ input.focus(); }, 50);
  }

  function closePanel(){
    panel.classList.remove('open');
    overlay.classList.remove('open');
    wrap.classList.remove('panel-open');
  }

  fab.addEventListener('click', openPanel);
  document.getElementById('aiPanelClose').addEventListener('click', closePanel);
  overlay.addEventListener('click', closePanel);
  document.addEventListener('keydown', function(e){
    if (e.key === 'Escape' && panel.classList.contains('open')) closePanel();
  });

  function askQuestion(q){
    q = q.trim();
    if (!q) return;
    var suggestions = document.getElementById('aiSuggestions');
    if (suggestions) suggestions.style.display = 'none';
    addMsg(q, 'user');
    input.value = '';
    sendBtn.disabled = true;
    var loadingEl = addMsg('생각 중...', 'bot');
    loadingEl.classList.add('loading');
    var nextyAv = document.getElementById('aiPanelAvatar'); if (nextyAv) nextyAv.classList.add('thinking');
    fetch(WORKER_URL + '/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q })
    }).then(function(r){ return r.json().then(function(data){ return { ok: r.ok, data: data }; }); })
      .then(function(res){
        loadingEl.classList.remove('loading');
        if (nextyAv) nextyAv.classList.remove('thinking');
        var answer = res.ok && res.data.answer ? res.data.answer.trim() : '';
        if (answer) {
          typeIntoElement(loadingEl, answer);
        } else if (res.data && res.data.error === 'daily limit reached') {
          loadingEl.textContent = '오늘 질문 가능 횟수를 모두 사용했어요. 내일 다시 시도해주세요.';
        } else {
          loadingEl.textContent = '답변을 가져오지 못했어요. 잠시 후 다시 시도해주세요.';
        }
        body.scrollTop = body.scrollHeight;
      })
      .catch(function(){
        loadingEl.classList.remove('loading');
        if (nextyAv) nextyAv.classList.remove('thinking');
        loadingEl.textContent = '네트워크 오류로 답변을 가져오지 못했어요.';
      })
      .finally(function(){ sendBtn.disabled = false; });
  }

  form.addEventListener('submit', function(e){
    e.preventDefault();
    askQuestion(input.value);
  });

  document.querySelectorAll('.ai-suggestion-chip').forEach(function(chip){
    chip.addEventListener('click', function(){
      askQuestion(chip.dataset.q || chip.textContent);
    });
  });
})();
</script>
""" % COMMENTS_WORKER_URL

HEAD = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist+Mono:wght@400;500&family=IBM+Plex+Sans+KR:wght@400;500;600;700&family=Inter:wght@300;400;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://unpkg.com/lenis@1.3.27/dist/lenis.css">
<script>(function(){{var t;try{{t=localStorage.getItem("upleat-theme");}}catch(e){{}}document.documentElement.setAttribute("data-theme",t==="dark"?"dark":"light");}})();</script>
<style>{style}</style>
</head>
<body>
<header class="nl-head">
  <div class="nl-head-row wrap">
    <a class="nl-logo" href="index.html" aria-label="U PLEAT Daily Trend 홈"><span class="nl-logo-mark">U PLEAT</span><span class="nl-logo-sub">Daily Trend</span></a>
    <form class="nl-search" action="index.html" method="get" role="search">
      <input id="searchInput" name="q" type="search" placeholder="날짜, 키워드, 기사 제목으로 검색" aria-label="기사 검색">
      <button type="submit" class="nl-search-btn">SEARCH</button>
    </form>
  </div>
</header>
<nav class="nl-nav" aria-label="카테고리">
  <div class="nl-nav-bar wrap">
    <div class="nl-tabs">{gnb_pills}</div>
    <div class="nl-nav-right">
      <span class="nl-date">{datelabel}</span>
      <button type="button" class="theme-toggle" id="themeToggle" aria-pressed="false" aria-label="다크 모드로 전환">
        <svg class="ic-moon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>
        <svg class="ic-sun" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
        <span class="theme-label">DARK</span>
      </button>
    </div>
  </div>
</nav>
"""

FOOT = """
{lenis}
{scrolltop}
</body>
</html>
"""


def esc(s):
    return htmllib.escape(s, quote=False) if s else ""


def esc_attr(s):
    return htmllib.escape(s, quote=True) if s else ""


def strip_tags(s):
    return re.sub(r"</?b>", "", s or "")


def first_paragraph(text_html):
    """The insight's first <br><br>-separated paragraph, <b> emphasis kept intact."""
    return re.split(r"<br\s*/?>\s*<br\s*/?>", text_html or "", maxsplit=1)[0]


def find_thumb(article_id):
    """Return the root-relative path to a generated thumbnail, or None."""
    for ext in THUMB_EXTS:
        if os.path.exists(os.path.join(ASSETS_DIR, article_id + ext)):
            return f"assets/thumbs/{article_id}{ext}"
    return None


def resolve_thumb(article):
    """(src, is_local). Prefers a locally generated thumbnail, falls back to the
    source article's own og:image (hotlinked), else (None, False)."""
    local = find_thumb(article["id"])
    if local:
        return local, True
    if article.get("src_image"):
        return article["src_image"], False
    return None, False


def render_gnb_pills():
    pills = ['<a class="pill-btn" data-cat="all" href="index.html">전체</a>']
    for key in CATEGORY_ORDER:
        pills.append(f'<a class="pill-btn" data-cat="{key}" href="index.html?cat={key}">{CATEGORY_LABEL[key]}</a>')
    return "".join(pills)


def build_articles(days):
    """Flatten day-grouped data into individual non-duplicate articles, newest first."""
    articles = []
    for d in days:
        date = d["intl"]["date"]
        date_label = d["intl"]["dateLabel"]
        for region_key, region_label in (("intl", "해외"), ("domestic", "국내")):
            for cat in d[region_key]["categories"]:
                kept_idx = 0
                for item in cat["items"]:
                    if item.get("duplicate"):
                        continue
                    kept_idx += 1
                    slug = f"{date}-{'i' if region_key == 'intl' else 'd'}-{cat['key']}-{kept_idx}"
                    articles.append({
                        "id": slug,
                        "date": date,
                        "dateLabel": date_label,
                        "region_key": region_key,
                        "region": region_label,
                        "cat_key": cat["key"],
                        "cat_label": cat["label"],
                        "title": item["title"],
                        "url": item["url"],
                        "source": item.get("source", ""),
                        "pubDate": item.get("pubDate"),
                        "insight": item["insight"],
                        "src_image": item.get("image"),
                    })
    return articles


COMMENT_ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"></path></svg>'


def render_feed_item(a, today_date):
    color = CATEGORY_COLOR[a["cat_key"]]
    emoji = "🌐" if a["region_key"] == "intl" else "🇰🇷"
    short_date = a["date"][5:].replace("-", ".")
    search_bits = esc_attr(" ".join([a["title"], strip_tags(a["insight"]), a["source"], a["dateLabel"]])).lower()

    thumb, _ = resolve_thumb(a)
    if thumb:
        thumb_html = f'<img src="{thumb}" alt="" loading="lazy">'
    else:
        thumb_html = f'<span class="feed-thumb-emoji">{CATEGORY_EMOJI.get(a["cat_key"], "📡")}</span>'

    new_badge = '<span class="badge-new">N</span>' if a["date"] == today_date else ""

    return f'''<article class="feed-item" data-cat="{a['cat_key']}" data-region="{a['region_key']}" data-id="{a['id']}" data-title="{esc_attr(a['title'])}" data-search="{search_bits}">
<a class="feed-row" href="{a['url']}" target="_blank" rel="noopener">
  <div class="feed-thumb" style="background:{color}22">{thumb_html}</div>
  <div class="feed-content">
    <div class="feed-top-row">
      <div class="feed-eyebrow"><span>{emoji}</span><span>{a['region']}</span></div>
      <span class="feed-hashtag">#{esc(a['cat_label'])}</span>
    </div>
    <div class="feed-title-row"><h2 class="feed-title">{a['title']}</h2>{new_badge}</div>
    <div class="feed-summary">{first_paragraph(a['insight'])}</div>
    <span class="comment-fab" role="button" tabindex="0" data-id="{a['id']}" data-title="{esc_attr(a['title'])}" aria-label="댓글 보기">{COMMENT_ICON_SVG}<span class="cc-num"></span><span class="badge-new comment-fab-new" style="display:none">N</span></span>
    <div class="feed-meta">
      <span class="feed-src-name">{esc(a['source'])}</span><span class="feed-dot">&middot;</span><span class="feed-date">{short_date}</span>
    </div>
  </div>
</a>
</article>'''


def render_rail(articles, limit=4):
    items = []
    for i, a in enumerate(articles[:limit]):
        m = re.search(r"<b>(.*?)</b>", a["insight"])
        phrase = esc(m.group(1)) if m else esc(strip_tags(a["insight"])[:30])
        items.append(f'''<div class="rail-item" style="transition-delay:{i * 70}ms">
<span class="rail-text" data-id="{a['id']}" data-title="{esc_attr(a['title'])}"><b>{phrase}</b><span class="rail-date">{a['dateLabel']}</span></span>
</div>''')
    return f'''<div class="rail-strip">
<h3>최근 핵심 인사이트</h3>
<div class="rail-grid">{"".join(items)}</div>
</div>'''

NOTICE_SOURCES = [
    ("해외 · UX", ["NN/g", "Baymard", "MeasuringU", "Smashing Magazine", "UX Collective", "UX Planet"]),
    ("해외 · DESIGN", ["Figma", "Apple Developer", "Fast Company Design", "Dezeen", "Creative Bloq", "Sidebar", "Muzli"]),
    ("해외 · AI", ["OpenAI", "Google AI", "MIT Technology Review", "The Verge", "TechCrunch"]),
    ("해외 · TECH & BIZ", ["TechCrunch", "The Verge"]),
    ("해외 · FINANCE", ["Finextra", "Tearsheet", "Banking Dive", "Payments Dive", "Fintech Business Weekly", "TechCrunch Fintech"]),
    ("국내 · UX", ["토스 테크", "카카오 테크", "당근", "LY(라인)", "뱅크샐러드", "무신사", "오픈서베이", "요즘IT"]),
    ("국내 · DESIGN", ["디자인프레스", "월간 디자인", "디자인컴파스"]),
    ("국내 · AI", ["AI타임스", "전자신문", "ZDNet Korea"]),
    ("국내 · TECH & BIZ", ["바이라인네트워크", "플래텀", "벤처스퀘어", "아웃스탠딩"]),
    ("국내 · FINANCE", ["대한금융신문", "DI Today", "파이낸셜뉴스", "조선비즈", "매일경제"]),
]
NOTICE_ID = "2026-12-03-finance"


def render_notice():
    groups = "".join(
        '<div class="src-group"><div class="src-label">%s</div><div class="src-chips">%s</div></div>'
        % (label, "".join('<span class="src-chip">%s</span>' % htmllib.escape(n) for n in names))
        for label, names in NOTICE_SOURCES
    )
    total = len({n for _, names in NOTICE_SOURCES for n in names})
    return f"""<button type="button" class="notice-bar" id="noticeBar" data-notice="{NOTICE_ID}" aria-haspopup="dialog">
  <span class="notice-tag">공지</span>
  <span class="notice-text">12월 4일부터 FINANCE 카테고리가 생깁니다 — 디지털 금융·핀테크 소식을 따로 모아 봅니다</span>
  <span class="notice-new" aria-hidden="true"></span>
  <span class="notice-more">자세히 보기 ›</span>
</button>
<dialog class="notice-modal" id="noticeModal" aria-labelledby="noticeTitle">
  <div class="notice-head">
    <div class="notice-head-txt">
      <div class="notice-date">2026.12.03 · 공지</div>
      <h2 class="notice-title" id="noticeTitle">FINANCE 카테고리가 생깁니다</h2>
    </div>
    <button type="button" class="notice-close" id="noticeClose" aria-label="닫기">×</button>
  </div>
  <div class="notice-body" data-lenis-prevent>
    <h3>왜 나누나요</h3>
    <div class="notice-why">지금까지 금융 소식은 TECH &amp; BIZ에 섞여 있었고, 금융연구소 리포트도 그쪽으로 들어갔어요. 은행·카드·증권 앱과 결제 서비스가 어떻게 바뀌는지 <b>한곳에서 따로 볼 수 있게</b> 카테고리를 나눕니다.</div>

    <h3>무엇을 다루나요</h3>
    <ol class="notice-list">
      <li><span class="notice-num">1</span><div><strong>디지털 금융 중심으로 싣습니다</strong><span>은행·카드·보험·증권 앱과 서비스 개편, 결제, 핀테크, AI 금융(에이전트 결제, AI 대출 심사), 디지털 금융 규제를 다룹니다.</span></div></li>
      <li><span class="notice-num">2</span><div><strong>디지털 경험과 상관없는 기사는 뺍니다</strong><span>금융사 인사, 실적, 주가·시황, 정부 예산 같은 기사는 싣지 않습니다.</span></div></li>
      <li><span class="notice-num">3</span><div><strong>금융연구소 리포트는 FINANCE로 옮깁니다</strong><span>하나·KB·신한 금융연구소, 자본시장연구원, 한국금융연구원 리포트 중 금융 주제는 이제 FINANCE에 실립니다.</span></div></li>
      <li><span class="notice-num">4</span><div><strong>수집 기준은 그대로입니다</strong><span>최근 30일 이내 기사만, 같은 소식은 60일 안에 한 번만 싣고, 해외·국내 각각 최대 3개까지입니다.</span></div></li>
    </ol>

    <h3>고정 매체 목록 ({total}곳)</h3>
    {groups}

    <h3>지난 공지 · 11월 23일</h3>
    <p>11월 24일부터 최근 30일 이내 기사만 싣고, 같은 회사의 같은 소식은 매체가 달라도 한 번만 싣습니다. 위 고정 매체의 RSS를 먼저 확인하고, 국내 UX는 서비스 개편 사례와 기업 블로그의 디자인·리서치 글까지 넓혔습니다.</p>
  </div>
</dialog>"""


NOTICE_SCRIPT = """
<script>
(function(){
  var bar = document.getElementById('noticeBar');
  var modal = document.getElementById('noticeModal');
  if (!bar || !modal) return;
  var key = 'upleat-notice-seen:' + bar.dataset.notice;
  try { if (localStorage.getItem(key)) bar.classList.add('seen'); } catch (e) {}
  function open(){
    if (typeof modal.showModal === 'function') modal.showModal(); else modal.setAttribute('open', '');
    document.documentElement.style.overflow = 'hidden';
    bar.classList.add('seen');
    try { localStorage.setItem(key, '1'); } catch (e) {}
  }
  function close(){ if (modal.open) modal.close(); }
  bar.addEventListener('click', open);
  document.getElementById('noticeClose').addEventListener('click', close);
  modal.addEventListener('close', function(){ document.documentElement.style.overflow = ''; bar.focus(); });
  modal.addEventListener('click', function(e){ if (e.target === modal) close(); });
})();
</script>
"""



THEME_SCRIPT = """
<script>
(function(){
  var root = document.documentElement, btn = document.getElementById('themeToggle');
  if (!btn) return;
  var label = btn.querySelector('.theme-label');
  function sync(){
    var dark = root.getAttribute('data-theme') === 'dark';
    btn.setAttribute('aria-pressed', dark ? 'true' : 'false');
    btn.setAttribute('aria-label', dark ? '라이트 모드로 전환' : '다크 모드로 전환');
    label.textContent = dark ? 'LIGHT' : 'DARK';
  }
  sync();
  btn.addEventListener('click', function(){
    var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-theme', next);
    try { localStorage.setItem('upleat-theme', next); } catch (e) {}
    sync();
  });
})();
</script>
"""


def build():
    files = sorted(glob.glob(os.path.join(DATA_DIR, "*.json")))
    days = []
    for fp in files:
        with open(fp, encoding="utf-8") as f:
            days.append(json.load(f))
    days.sort(key=lambda d: d["intl"]["date"], reverse=True)

    articles = build_articles(days)

    # no more per-article detail pages — remove any left over from earlier builds
    if os.path.isdir(ARTICLES_DIR):
        shutil.rmtree(ARTICLES_DIR)

    today_date = articles[0]["date"] if articles else None
    feed_html = "".join(render_feed_item(a, today_date) for a in articles)
    rail_html = render_rail(articles)

    index_body = f'''<div class="wrap">
<header class="site">
<div class="page-hero">
  <h1 class="page-title">Daily Trend</h1>
  <p class="page-desc">AI · UX · 디자인 · 금융 · 테크 소식을 매일 아침 정리합니다.<br>기사마다 원문과 핵심 인사이트를 함께 남깁니다.</p>
</div>
<div class="header-row">
  <span class="feed-count">ARCHIVE — {len(articles)}</span>
  <div class="region-tab-row" id="regionTabRow">
    <button class="region-tab-btn active" data-region="all">전체</button>
    <button class="region-tab-btn" data-region="domestic">국내</button>
    <button class="region-tab-btn" data-region="intl">해외</button>
  </div>
</div>
{render_notice()}
</header>

<div class="feed-list" id="feedList">
{feed_html}
</div>
<div class="no-results" id="noResults" style="display:none">검색 결과가 없습니다.</div>
<div class="loadmore-wrap" id="loadMoreWrap"><button class="loadmore-btn" id="loadMoreBtn">더보기</button></div>

{rail_html}
</div>'''

    with open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8") as f:
        f.write(
            HEAD.format(title="UPLEAT 데일리 트렌드 아카이브", style=STYLE, gnb_pills=render_gnb_pills(), datelabel=htmllib.escape(days[0]["intl"]["dateLabel"]) if days else "")
            + index_body
            + FEED_SCRIPT
            + SCROLL_REVEAL_SCRIPT
            + COMMENT_PANEL_SCRIPT
            + AI_ASK_SCRIPT
            + NOTICE_SCRIPT
            + THEME_SCRIPT
            + FOOT.format(lenis=LENIS_SCRIPT, scrolltop=SCROLLTOP_SCRIPT)
        )

    print(f"Built index.html ({len(articles)} articles from {len(days)} day-files), no detail pages")


if __name__ == "__main__":
    build()
