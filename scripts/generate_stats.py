import datetime
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "docarmojoao4")
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(REPO_ROOT, "assets")


def http_get(url, accept="application/vnd.github+json"):
    headers = {
        "User-Agent": "docarmojoao4-unplugged-stats",
        "Accept": accept,
    }
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_json(url):
    return json.loads(http_get(url))


def fetch_contributions_year(year):
    url = f"https://github.com/users/{USERNAME}/contributions?from={year}-01-01&to={year}-12-31"
    raw = http_get(url, accept="text/html")

    id_to_date = {}
    for m in re.finditer(r'<td\b[^>]*>', raw):
        tag = m.group(0)
        dm = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', tag)
        im = re.search(r'id="([^"]+)"', tag)
        if dm and im:
            id_to_date[im.group(1)] = dm.group(1)

    day_counts = {}
    for m in re.finditer(r'<tool-tip\b[^>]*for="([^"]+)"[^>]*>(.*?)</tool-tip>', raw, re.S):
        tip_for = m.group(1)
        text = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        date_str = id_to_date.get(tip_for)
        if not date_str:
            continue
        cm = re.search(r"(\d[\d,]*)\s+contribution", text)
        count = int(cm.group(1).replace(",", "")) if cm else 0
        day_counts[date_str] = count

    return day_counts


def fmt_date(d):
    return d.strftime("%b %d, %Y").replace(" 0", " ")


def fmt_range(start_d, end_d):
    if not start_d or not end_d:
        return "No active streak"
    if start_d == end_d:
        return fmt_date(start_d)
    if start_d.year == end_d.year:
        s = start_d.strftime("%b %d").replace(" 0", " ")
        e = end_d.strftime("%b %d, %Y").replace(" 0", " ")
        return f"{s} – {e}"
    return f"{fmt_date(start_d)} – {fmt_date(end_d)}"


def compute_streaks(all_days):
    if not all_days:
        return 0, 0, None, None, 0, None, None, 0

    today = datetime.date.today()
    sorted_dates = sorted(d for d in all_days.keys() if d <= today)
    if not sorted_dates:
        return 0, 0, None, None, 0, None, None, 0

    total_all = sum(all_days[d] for d in sorted_dates)
    one_year_ago = today - datetime.timedelta(days=364)
    last_year_total = sum(all_days[d] for d in sorted_dates if d >= one_year_ago)

    # Longest streak
    longest = 0
    longest_start = None
    longest_end = None
    run = 0
    run_start = None
    prev_d = None

    for d in sorted_dates:
        if all_days[d] > 0:
            if prev_d and (d - prev_d).days == 1 and run > 0:
                run += 1
            else:
                run = 1
                run_start = d
            if run >= longest:
                longest = run
                longest_start = run_start
                longest_end = d
        else:
            run = 0
            run_start = None
        prev_d = d

    # Current streak (if today is 0, check up to yesterday)
    anchor = today if all_days.get(today, 0) > 0 else (today - datetime.timedelta(days=1))
    curr = 0
    curr_end = None
    curr_start = None
    cursor = anchor
    while all_days.get(cursor, 0) > 0:
        if curr == 0:
            curr_end = cursor
        curr_start = cursor
        curr += 1
        cursor -= datetime.timedelta(days=1)

    return total_all, last_year_total, curr_start, curr_end, curr, longest_start, longest_end, longest


def render_stats_svg(public_repos, lang_count, join_year, last_year_contribs, top_langs, updated_str):
    palette = ["#f5ce3e", "#e84c6f", "#8e9cd9", "#f07c29", "#ece8e1", "#7a8c62"]
    bar_rows = []
    start_y = 69
    row_step = 28
    max_bar_w = 236

    for idx, (lang, pct) in enumerate(top_langs[:6]):
        y = start_y + idx * row_step
        color = palette[idx % len(palette)]
        bar_w = max(10, round((pct / 100.0) * max_bar_w, 1))
        safe_lang = html.escape(lang.upper())
        bar_rows.append(
            f'  <text x="454" y="{y + 10}" font-family="Georgia, Times New Roman, serif" font-size="11.5" font-weight="700" letter-spacing="1.2" fill="#f2efe9">{safe_lang}</text>\n'
            f'  <rect x="562" y="{y}" width="{max_bar_w}" height="12" rx="6" fill="#1a1f3d" stroke="#36284c" stroke-width="0.9"/>\n'
            f'  <rect x="562" y="{y}" width="{bar_w}" height="12" rx="6" fill="{color}"/>\n'
            f'  <text x="862" y="{y + 10}" text-anchor="end" font-family="Courier New, Courier, monospace" font-size="11.5" fill="#b8c1e6">{pct:.1f}%</text>'
        )

    bars_markup = "\n".join(bar_rows)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 256" width="900" height="256" role="img" aria-label="Session Archive — GitHub Stats and Top Languages">
  <defs>
    <linearGradient id="sbg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#131834"/>
      <stop offset="60%" stop-color="#0c0f20"/>
      <stop offset="100%" stop-color="#29132b"/>
    </linearGradient>
    <linearGradient id="sbeam" x1="0%" y1="100%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#e33d68" stop-opacity="0"/>
      <stop offset="55%" stop-color="#e33d68" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#ff8aa6" stop-opacity="0.42"/>
    </linearGradient>
  </defs>

  <rect x="4" y="4" width="892" height="248" rx="7" fill="url(#sbg)"/>
  <polygon points="725,4 855,4 765,252 635,252" fill="url(#sbeam)"/>

  <!-- Moldura dupla + rabisco estilo capa do álbum -->
  <rect x="4" y="4" width="892" height="248" rx="7" fill="none" stroke="#040509" stroke-width="2.5"/>
  <rect x="11" y="11" width="878" height="234" rx="5" fill="none" stroke="#3c2647" stroke-width="0.9"/>
  <path d="M 8 6 Q 450 2 892 7" fill="none" stroke="#ece8e1" stroke-width="1" opacity="0.42"/>
  <path d="M 8 250 Q 450 254 892 249" fill="none" stroke="#e33d68" stroke-width="1.2" opacity="0.58"/>
  <path d="M 6 10 Q 3 128 7 246" fill="none" stroke="#ece8e1" stroke-width="0.9" opacity="0.3"/>
  <path d="M 894 10 Q 897 128 893 246" fill="none" stroke="#e33d68" stroke-width="0.9" opacity="0.4"/>

  <!-- Cabeçalhos das colunas -->
  <text x="36" y="38" font-family="Courier New, Courier, monospace" font-size="11" font-weight="700" letter-spacing="2.8" fill="#9ba6d6">SESSION ARCHIVE</text>
  <text x="454" y="38" font-family="Courier New, Courier, monospace" font-size="11" font-weight="700" letter-spacing="2.6" fill="#9ba6d6">LANGUAGES PLAYED · BY CODE VOLUME</text>

  <!-- Divisória central -->
  <line x1="426" y1="26" x2="426" y2="230" stroke="#452847" stroke-width="1.1"/>

  <!-- Coluna esquerda: métricas -->
  <g>
    <text x="38" y="84" font-family="Georgia, serif" font-size="12" fill="#f5ce3e">✦</text>
    <text x="58" y="88" font-family="Georgia, Times New Roman, serif" font-size="25" font-weight="700" fill="#f5ce3e">{public_repos}</text>
    <text x="138" y="85" font-family="Georgia, Times New Roman, serif" font-style="italic" font-size="14" fill="#dcd8cf">public tracks (repositories)</text>

    <text x="38" y="128" font-family="Georgia, serif" font-size="12" fill="#ff6b8b">✦</text>
    <text x="58" y="132" font-family="Georgia, Times New Roman, serif" font-size="25" font-weight="700" fill="#f5ce3e">{lang_count}</text>
    <text x="138" y="129" font-family="Georgia, Times New Roman, serif" font-style="italic" font-size="14" fill="#dcd8cf">languages played</text>

    <text x="38" y="172" font-family="Georgia, serif" font-size="12" fill="#8e9cd9">✦</text>
    <text x="58" y="176" font-family="Georgia, Times New Roman, serif" font-size="25" font-weight="700" fill="#f5ce3e">{join_year}</text>
    <text x="138" y="173" font-family="Georgia, Times New Roman, serif" font-style="italic" font-size="14" fill="#dcd8cf">on stage since</text>

    <text x="38" y="216" font-family="Georgia, serif" font-size="12" fill="#f5ce3e">✦</text>
    <text x="58" y="220" font-family="Georgia, Times New Roman, serif" font-size="25" font-weight="700" fill="#f5ce3e">{last_year_contribs}</text>
    <text x="138" y="217" font-family="Georgia, Times New Roman, serif" font-style="italic" font-size="14" fill="#dcd8cf">contributions in the last year</text>
  </g>

  <!-- Coluna direita: barras de linguagens -->
{bars_markup}

  <text x="862" y="238" text-anchor="end" font-family="Georgia, Times New Roman, serif" font-style="italic" font-size="10.5" fill="#7d86b0">public repositories · updated {updated_str}</text>
</svg>
'''


def render_streak_svg(total_all, join_date_str, curr_streak, curr_range, longest_streak, longest_range):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 174" width="900" height="174" role="img" aria-label="Live Streak — Total Contributions, Current Streak, Longest Streak">
  <defs>
    <linearGradient id="kbg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#131834"/>
      <stop offset="52%" stop-color="#0c0f20"/>
      <stop offset="100%" stop-color="#29132b"/>
    </linearGradient>
    <linearGradient id="ringGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#e32934"/>
      <stop offset="48%" stop-color="#f07219"/>
      <stop offset="100%" stop-color="#fae243"/>
    </linearGradient>
    <radialGradient id="ringGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#f07219" stop-opacity="0.3"/>
      <stop offset="55%" stop-color="#e33d68" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#0c0f20" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="flameHalo" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#fff6cc" stop-opacity="0.95"/>
      <stop offset="45%" stop-color="#f59e38" stop-opacity="0.4"/>
      <stop offset="100%" stop-color="#e33d68" stop-opacity="0"/>
    </radialGradient>
    <style>
      .sflame {{
        animation: sFlicker 1.9s ease-in-out infinite;
        transform-box: fill-box;
        transform-origin: center bottom;
      }}
      .sglow {{
        animation: sBreathe 3.2s ease-in-out infinite;
      }}
      @keyframes sFlicker {{
        0%, 100% {{ transform: scale(1, 1) skewX(0deg); opacity: 0.95; }}
        30% {{ transform: scale(1.12, 1.2) skewX(-5deg); opacity: 1; }}
        65% {{ transform: scale(0.92, 0.88) skewX(5deg); opacity: 0.82; }}
      }}
      @keyframes sBreathe {{
        0%, 100% {{ opacity: 0.65; }}
        50% {{ opacity: 1; }}
      }}
    </style>
  </defs>

  <rect x="4" y="4" width="892" height="166" rx="7" fill="url(#kbg)"/>

  <!-- Moldura dupla + rabisco -->
  <rect x="4" y="4" width="892" height="166" rx="7" fill="none" stroke="#040509" stroke-width="2.5"/>
  <rect x="11" y="11" width="878" height="152" rx="5" fill="none" stroke="#3c2647" stroke-width="0.9"/>
  <path d="M 8 6 Q 450 2 892 7" fill="none" stroke="#ece8e1" stroke-width="1" opacity="0.42"/>
  <path d="M 8 168 Q 450 172 892 167" fill="none" stroke="#e33d68" stroke-width="1.2" opacity="0.58"/>
  <path d="M 6 10 Q 3 87 7 164" fill="none" stroke="#ece8e1" stroke-width="0.9" opacity="0.3"/>
  <path d="M 894 10 Q 897 87 893 164" fill="none" stroke="#e33d68" stroke-width="0.9" opacity="0.4"/>

  <!-- Divisórias verticais -->
  <line x1="300" y1="28" x2="300" y2="146" stroke="#452847" stroke-width="1"/>
  <line x1="600" y1="28" x2="600" y2="146" stroke="#452847" stroke-width="1"/>

  <!-- Coluna 1: Total Contributions -->
  <text x="155" y="42" text-anchor="middle" font-family="Georgia, serif" font-size="13" fill="#f5ce3e">✦</text>
  <text x="155" y="92" text-anchor="middle" font-family="Georgia, Times New Roman, serif" font-size="38" font-weight="700" fill="#f5ce3e">{total_all}</text>
  <text x="155" y="121" text-anchor="middle" font-family="Courier New, Courier, monospace" font-size="11" font-weight="700" letter-spacing="2" fill="#f2efe9">TOTAL CONTRIBUTIONS</text>
  <text x="155" y="142" text-anchor="middle" font-family="Georgia, Times New Roman, serif" font-style="italic" font-size="12" fill="#9ba6d6">{html.escape(join_date_str)} – Present</text>

  <!-- Coluna 2: Current Streak (Anel com chama de vela) -->
  <circle cx="450" cy="68" r="56" fill="url(#ringGlow)" class="sglow"/>
  <circle cx="450" cy="68" r="36" fill="none" stroke="url(#ringGrad)" stroke-width="3.2"/>
  <circle cx="450" cy="31" r="11" fill="#0d1022"/>
  <circle cx="450" cy="29" r="14" fill="url(#flameHalo)" class="sglow"/>
  <g class="sflame">
    <path d="M 450 18 C 455 24, 455 32, 450 35 C 445 32, 445 24, 450 18 Z" fill="#f07219"/>
    <path d="M 450 23 C 452.5 27, 452.5 32, 450 34 C 447.5 32, 447.5 27, 450 23 Z" fill="#fff6cc"/>
  </g>
  <text x="450" y="79" text-anchor="middle" font-family="Georgia, Times New Roman, serif" font-size="33" font-weight="700" fill="#f5ce3e">{curr_streak}</text>
  <text x="450" y="125" text-anchor="middle" font-family="Courier New, Courier, monospace" font-size="11" font-weight="700" letter-spacing="2" fill="#f5ce3e">CURRENT STREAK</text>
  <text x="450" y="145" text-anchor="middle" font-family="Georgia, Times New Roman, serif" font-style="italic" font-size="12" fill="#9ba6d6">{html.escape(curr_range)}</text>

  <!-- Coluna 3: Longest Streak -->
  <text x="745" y="42" text-anchor="middle" font-family="Georgia, serif" font-size="13" fill="#ff6b8b">✦</text>
  <text x="745" y="92" text-anchor="middle" font-family="Georgia, Times New Roman, serif" font-size="38" font-weight="700" fill="#f5ce3e">{longest_streak}</text>
  <text x="745" y="121" text-anchor="middle" font-family="Courier New, Courier, monospace" font-size="11" font-weight="700" letter-spacing="2" fill="#f2efe9">LONGEST STREAK</text>
  <text x="745" y="142" text-anchor="middle" font-family="Georgia, Times New Roman, serif" font-style="italic" font-size="12" fill="#9ba6d6">{html.escape(longest_range)}</text>
</svg>
'''


def main():
    user = fetch_json(f"https://api.github.com/users/{USERNAME}")
    public_repos = int(user.get("public_repos", 0))
    created_at = user.get("created_at", "2025-01-01T00:00:00Z")
    join_date = datetime.date.fromisoformat(created_at[:10])
    join_year = join_date.year

    repos = fetch_json(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&type=owner")
    lang_bytes = {}
    for r in repos:
        if r.get("fork"):
            continue
        if r.get("name", "").lower() == USERNAME.lower():
            continue
        lurl = r.get("languages_url")
        if not lurl:
            continue
        try:
            ldata = fetch_json(lurl)
            for k, v in ldata.items():
                lang_bytes[k] = lang_bytes.get(k, 0) + int(v)
        except Exception:
            pass

    total_bytes = sum(lang_bytes.values()) or 1
    sorted_langs = sorted(lang_bytes.items(), key=lambda kv: kv[1], reverse=True)
    top_langs = [(k, (v / total_bytes) * 100.0) for k, v in sorted_langs]
    lang_count = len(sorted_langs)

    # Fetch contributions across all years from join_year to today
    today = datetime.date.today()
    all_days = {}
    for yr in range(join_year, today.year + 1):
        try:
            yr_days = fetch_contributions_year(yr)
            for ds, cnt in yr_days.items():
                d = datetime.date.fromisoformat(ds)
                all_days[d] = cnt
        except Exception as e:
            print(f"Warning: failed fetching {yr}: {e}", file=sys.stderr)

    (
        total_all,
        last_year_total,
        curr_start,
        curr_end,
        curr_streak,
        longest_start,
        longest_end,
        longest_streak,
    ) = compute_streaks(all_days)

    updated_str = today.isoformat()
    stats_svg = render_stats_svg(
        public_repos=public_repos,
        lang_count=lang_count,
        join_year=join_year,
        last_year_contribs=last_year_total,
        top_langs=top_langs,
        updated_str=updated_str,
    )
    streak_svg = render_streak_svg(
        total_all=total_all,
        join_date_str=fmt_date(join_date),
        curr_streak=curr_streak,
        curr_range=fmt_range(curr_start, curr_end),
        longest_streak=longest_streak,
        longest_range=fmt_range(longest_start, longest_end),
    )

    os.makedirs(ASSETS_DIR, exist_ok=True)
    with open(os.path.join(ASSETS_DIR, "unplugged-stats.svg"), "w", encoding="utf-8", newline="\n") as f:
        f.write(stats_svg)
    with open(os.path.join(ASSETS_DIR, "unplugged-streak.svg"), "w", encoding="utf-8", newline="\n") as f:
        f.write(streak_svg)

    print(f"Generated stats: repos={public_repos}, langs={lang_count}, since={join_year}, last_year={last_year_total}, total={total_all}, curr={curr_streak}, longest={longest_streak}")
    print("Top langs:", [(k, round(p, 1)) for k, p in top_langs[:6]])


if __name__ == "__main__":
    main()
