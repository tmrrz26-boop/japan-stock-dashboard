import io
import json
import urllib.request
from datetime import datetime, timedelta, timezone
import pandas as pd
import yfinance as yf
import ephem
from bs4 import BeautifulSoup

# ==========================================
# 1. 手動更新・フォールバック設定エリア
# ==========================================
MANUAL_CONFIG = {
    # 財務省CSV取得失敗時のフォールバック値
    "jp_10y_yield_fallback": 1.05,
    # 騰落レシオ取得失敗時のフォールバック値
    "toraku_ratio_fallback": "112.5%",
    # 日銀短観（大企業製造業DI）※四半期更新
    "tankan_di": "+14",
    "tankan_sub": "先行きDI: +15（改善継続）",
    "tankan_diff": "前回比: +2pt",
    # 米ISM製造業景況指数 ※月次更新
    "ism_mfg": "51.2",
    "ism_sub": "新規受注: 52.4（50超え拡大）",
    "ism_diff": "前回: 49.8",
    # 日米政治・金融イベント
    "politics_events": [
        {
            "date": "12/17-18",
            "title": "🏛️ 12/17-18｜FOMC ＆ 日銀金融政策決定会合",
            "body": "日銀の追加利上げ有無とFRBの利下げペース見通し。発表直前の持ち越しリスクを制限し、結果後の為替反応を確認。"
        }
    ]
}

# 東証8セクターの代替ETF（NEXT FUNDS 東証業種別ETF）
SECTOR_ETFS = [
    {"ticker": "1631.T", "name": "銀行・保険", "tag": "金利"},
    {"ticker": "1624.T", "name": "機械・鉄鋼・化学", "tag": "景気敏感"},
    {"ticker": "1625.T", "name": "電気機器・半導体", "tag": "外需成長"},
    {"ticker": "1629.T", "name": "商社・卸売", "tag": "バリュー"},
    {"ticker": "1622.T", "name": "自動車・輸送機器", "tag": "為替敏感"},
    {"ticker": "1626.T", "name": "情報・通信", "tag": "内需成長"},
    {"ticker": "1630.T", "name": "小売・陸運", "tag": "内需円高"},
    {"ticker": "1621.T", "name": "医薬品・食料品", "tag": "ディフェンシブ"},
]


# ==========================================
# 2. 自動取得関数群（日本10年債 / 騰落レシオ / yfinance）
# ==========================================
def fetch_jp_10y_yield():
    """財務省「国債金利情報（当月分CSV）」から最新の日本10年債利回りを取得"""
    url = "https://www.mof.go.jp/jgbs/reference/interest_rate/jgbcm.csv"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as res:
            raw_bytes = res.read()
        csv_text = raw_bytes.decode("cp932", errors="ignore")
        lines = [line for line in csv_text.splitlines() if line.strip()]

        header_idx = 0
        for i, line in enumerate(lines):
            if "10年" in line:
                header_idx = i
                break

        df = pd.read_csv(io.StringIO("\n".join(lines[header_idx:])))
        col_10y = [c for c in df.columns if "10年" in str(c)][0]
        date_col = df.columns[0]

        df[col_10y] = pd.to_numeric(df[col_10y], errors="coerce")
        df = df.dropna(subset=[col_10y])

        latest_val = round(float(df[col_10y].iloc[-1]), 3)
        latest_date = str(df[date_col].iloc[-1]).strip()
        prev_val = round(float(df[col_10y].iloc[-2]), 3) if len(df) >= 2 else latest_val
        diff_val = round(latest_val - prev_val, 3)

        print(f"[OK] 日本10年債利回り取得成功: {latest_val}% ({latest_date})")
        return latest_val, diff_val, latest_date
    except Exception as e:
        print(f"[WARN] 日本10年債利回りの自動取得に失敗（フォールバック使用）: {e}")
        return MANUAL_CONFIG["jp_10y_yield_fallback"], 0.0, "固定値"


def fetch_toraku_ratio():
    """東証プライム25日騰落レシオと最新基準日を確実に取得する"""
    url = "https://nikkei225jp.com/data/touraku.php"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as res:
            html = res.read().decode("utf-8", errors="ignore")

        soup = BeautifulSoup(html, "html.parser")
        table = soup.find("table")
        if not table:
            raise ValueError("テーブルが見つかりません")

        rows = table.find_all("tr")
        headers = [th.get_text(strip=True) for th in rows[0].find_all(["th", "td"])]
        idx_25 = next((i for i, h in enumerate(headers) if "25" in h), None)
        if idx_25 is None:
            raise ValueError("25日列が見つかりません")

        valid_vals = []
        for r in rows[1:]:
            cols = [td.get_text(strip=True) for td in r.find_all(["th", "td"])]
            if len(cols) > idx_25:
                date_text = cols[0]
                val_str = cols[idx_25].replace("%", "").replace(",", "").strip()
                try:
                    val_float = float(val_str)
                    valid_vals.append((date_text, val_float))
                    if len(valid_vals) >= 2:
                        break
                except ValueError:
                    continue

        if not valid_vals:
            raise ValueError("数値行が見つかりません")

        latest_date, latest_val = valid_vals[0]
        prev_val = valid_vals[1][1] if len(valid_vals) >= 2 else latest_val
        diff_val = round(latest_val - prev_val, 1)

        print(f"[OK] 東証プライム25日騰落レシオ取得成功: {latest_val}% ({latest_date})")
        return latest_val, diff_val, latest_date
    except Exception as e:
        print(f"[WARN] 騰落レシオ取得失敗: {e}")
        return None, 0.0, str(e)[:20]


def get_history_df(ticker: str, period: str = "6mo"):
    try:
        df = yf.Ticker(ticker).history(period=period)
        return df.dropna(subset=["Close"])
    except Exception as e:
        print(f"[WARN] {ticker} の取得に失敗: {e}")
        return None


def calc_return(df, trading_days: int) -> float:
    if df is None or len(df) <= trading_days:
        return 0.0
    latest = df["Close"].iloc[-1]
    past = df["Close"].iloc[-(trading_days + 1)]
    return round(((latest - past) / past) * 100, 1)


# ==========================================
# 3. 金融占星術（新月・満月・水星/火星逆行）自動計算
# ==========================================
def get_astro_events(base_dt: datetime):
    events = []
    chart_markers = {}

    planets = [
        ("水星", ephem.Mercury, "通信・システム障害やブレイクのダマシに警戒。利確は早め（1.5R目安）。"),
        ("火星", ephem.Mars, "ボラティリティ急拡大・突発的な急落スパイクに警戒。ロットを半分に抑制。")
    ]

    for p_name, p_class, advice in planets:
        retro_days = []
        for offset in range(-3, 18):
            target_dt = base_dt + timedelta(days=offset)
            d1 = ephem.Date(target_dt)
            d0 = ephem.Date(target_dt - timedelta(days=1))

            lon1 = float(ephem.Ecliptic(p_class(d1)).lon)
            lon0 = float(ephem.Ecliptic(p_class(d0)).lon)

            diff = lon1 - lon0
            if diff < -3.14:
                diff += 6.283185
            elif diff > 3.14:
                diff -= 6.283185

            if diff < 0:
                retro_days.append(target_dt)

        if retro_days:
            start_str = retro_days[0].strftime("%m/%d")
            end_str = retro_days[-1].strftime("%m/%d")
            events.append({
                "type": "overlap-alert" if p_name == "火星" else "astro",
                "title": f"⚠️ {start_str}〜{end_str}｜{p_name}逆行期間",
                "tag": "【金融占星術】",
                "body": advice
            })
            chart_markers[start_str] = f"[{p_name}逆行]"

    start_search = ephem.Date(base_dt - timedelta(days=3))
    end_search = base_dt + timedelta(days=18)

    nm = ephem.next_new_moon(start_search)
    nm_dt = ephem.Date(nm).datetime().replace(tzinfo=timezone.utc).astimezone(base_dt.tzinfo)
    if nm_dt <= end_search:
        d_str = nm_dt.strftime("%m/%d")
        events.append({
            "type": "astro",
            "title": f"🌑 {d_str}｜新月（トレンド転換・起点監視）",
            "tag": "【金融占星術】",
            "body": "海外投資家の資金フロー転換点になりやすい日。米国市場の方向性が東京市場の寄り付きに直結。"
        })
        chart_markers[d_str] = "[新月]"

    fm = ephem.next_full_moon(start_search)
    fm_dt = ephem.Date(fm).datetime().replace(tzinfo=timezone.utc).astimezone(base_dt.tzinfo)
    if fm_dt <= end_search:
        d_str = fm_dt.strftime("%m/%d")
        events.append({
            "type": "astro",
            "title": f"🌕 {d_str}｜満月（過熱ピーク・反転警戒）",
            "tag": "【金融占星術】",
            "body": "短期的なトレンドの到達点・利益確定売りが出やすいタイミング。高値追いを控え押し目待ち。"
        })
        chart_markers[d_str] = "[満月]"

    for pol in MANUAL_CONFIG["politics_events"]:
        events.append({
            "type": "politics",
            "title": pol["title"],
            "tag": "【日米金融・政治】",
            "body": pol["body"]
        })

    return events, chart_markers


# ==========================================
# 4. メイン処理：データ統合 ＆ data.js 出力
# ==========================================
def main():
    jst = timezone(timedelta(hours=9))
    now = datetime.now(jst)
    print(f"[{now.strftime('%Y-%m-%d %H:%M:%S')}] データ取得を開始します...")

    jp10y_now, jp10y_diff, jp10y_date = fetch_jp_10y_yield()
    toraku_val, toraku_diff, toraku_date = fetch_toraku_ratio()

    df_n225 = get_history_df("^N225", "3mo")
    df_sp500 = get_history_df("^GSPC", "3mo")
    df_usdjpy = get_history_df("JPY=X", "3mo")
    df_us10y = get_history_df("^TNX", "3mo")
    df_vix = get_history_df("^VIX", "1mo")

    usdjpy_now = round(df_usdjpy["Close"].iloc[-1], 2) if df_usdjpy is not None else 150.0
    usdjpy_mom = calc_return(df_usdjpy, 20)

    us10y_now = round(df_us10y["Close"].iloc[-1], 2) if df_us10y is not None else 4.20
    rate_diff = round(us10y_now - jp10y_now, 2)

    vix_now = round(df_vix["Close"].iloc[-1], 1) if df_vix is not None else 15.0
    vix_diff = round(df_vix["Close"].iloc[-1] - df_vix["Close"].iloc[-6], 1) if (df_vix is not None and len(df_vix) >= 6) else 0.0

    if toraku_val is not None:
        toraku_display = f"{toraku_val:.1f}%"
        toraku_sub = f"基準日: {toraku_date} / 120%超で過熱"
        toraku_diff_str = f"前日比: {toraku_diff:+.1f}pt"
        if toraku_val >= 120.0:
            toraku_right = "過熱圏・高値警戒"
            toraku_status = "down"
        elif toraku_val <= 80.0:
            toraku_right = "売られすぎ・底打ち圏"
            toraku_status = "up"
        else:
            toraku_right = "中立圏・押し目余地"
            toraku_status = "neutral"
    else:
        toraku_display = MANUAL_CONFIG["toraku_ratio_fallback"]
        toraku_sub = f"取得エラー({toraku_date}) / 固定値"
        toraku_diff_str = "120%超で過熱警戒"
        toraku_right = "要確認"
        toraku_status = "neutral"

    timeline_events, chart_markers = get_astro_events(now)

    labels = []
    nikkei_actual = []
    sp500_actual = []

    if df_n225 is not None and df_sp500 is not None:
        recent_n225 = df_n225.tail(15)
        for dt, row in recent_n225.iterrows():
            d_str = dt.strftime("%m/%d")
            marker = chart_markers.get(d_str, "")
            labels.append(f"{d_str}{marker}")
            nikkei_actual.append(round(row["Close"], 0))

            sp_sub = df_sp500[df_sp500.index <= dt]
            sp_val = round(sp_sub["Close"].iloc[-1], 0) if len(sp_sub) > 0 else None
            sp500_actual.append(sp_val)

    last_n225 = nikkei_actual[-1] if nikkei_actual else 39000
    nikkei_bull = [None] * (len(nikkei_actual) - 1) + [last_n225]
    nikkei_bear = [None] * (len(nikkei_actual) - 1) + [last_n225]

    for step in range(1, 6):
        future_dt = now + timedelta(days=step * 2)
        d_str = future_dt.strftime("%m/%d")
        marker = chart_markers.get(d_str, "")
        labels.append(f"{d_str}{marker}")
        nikkei_actual.append(None)
        sp500_actual.append(None)
        nikkei_bull.append(round(last_n225 * (1 + 0.004 * step), 0))
        nikkei_bear.append(round(last_n225 * (1 - 0.005 * step), 0))

    sectors_data = []
    for sec in SECTOR_ETFS:
        df_sec = get_history_df(sec["ticker"], "6mo")
        w1 = calc_return(df_sec, 5)
        m1 = calc_return(df_sec, 20)
        m3 = calc_return(df_sec, 60)
        sectors_data.append({
            "name": sec["name"],
            "tag": sec["tag"],
            "w1": w1,
            "m1": m1,
            "m3": m3
        })

    sorted_m1 = sorted(sectors_data, key=lambda x: x["m1"], reverse=True)
    top1, top2 = sorted_m1[0], sorted_m1[1]
    bottom1 = sorted_m1[-1]
    sector_obs = (
        f"💡 <strong>自動資金循環サマリー（1ヶ月騰落率基準）：</strong><br>"
        f"資金流入トップは<strong>「{top1['name']}（{top1['m1']:+.1f}%）」</strong>と"
        f"<strong>「{top2['name']}（{top2['m1']:+.1f}%）」</strong>。"
        f"一方、<strong>「{bottom1['name']}（{bottom1['m1']:+.1f}%）」</strong>から資金が流出中。"
    )

    is_weak_yen = usdjpy_now >= 150.0
    is_high_rate = (us10y_now >= 4.0) or (jp10y_now >= 1.0)
    if is_weak_yen and is_high_rate:
        active_matrix = 0
    elif is_weak_yen and not is_high_rate:
        active_matrix = 1
    elif not is_weak_
