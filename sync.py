import json
import re
from datetime import datetime
import requests
from bs4 import BeautifulSoup

TARGET_URL = "https://d.myyxhy.top/index.html"
OUTPUT_FILE = "data.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    )
}

def extract_int(text: str) -> int:
    """从文本中提取纯数字（去除逗号）"""
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else 0

def fetch_and_parse():
    print(f"[{datetime.now().isoformat()}] 正在请求: {TARGET_URL}")
    resp = requests.get(TARGET_URL, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"

    soup = BeautifulSoup(resp.text, "html.parser")
    full_text = soup.get_text(" ", strip=True)

    # 1. 提取同步时间
    sync_match = re.search(r"同步时间:\s*([\d-]+\s+[\d:]+)", full_text)
    sync_time = sync_match.group(1) if sync_match else datetime.now().strftime("%Y-%m-%d %H:%M")

    # 2. 提取在库商品总数
    total_match = re.search(r"([\d,]+)\s*在库爆款商品总数", full_text)
    total_asins = extract_int(total_match.group(1)) if total_match else 0

    # 3. 提取各站点及榜单明细
    sites_meta = [
        {"code": "US", "flag": "🇺🇸", "name": "美国站 (US)"},
        {"code": "UK", "flag": "🇬🇧", "name": "英国站 (UK)"},
        {"code": "DE", "flag": "🇩🇪", "name": "德国站 (DE)"},
        {"code": "FR", "flag": "🇫🇷", "name": "法国站 (FR)"},
        {"code": "JP", "flag": "🇯🇵", "name": "日本站 (JP)"},
        {"code": "CA", "flag": "🇨🇦", "name": "加拿大站 (CA)"},
        {"code": "IT", "flag": "🇮🇹", "name": "意大利站 (IT)"},
        {"code": "ES", "flag": "🇪🇸", "name": "西班牙站 (ES)"},
        {"code": "1688", "flag": "🇨🇳", "name": "1688 货源中心 (1688)"},
    ]

    marketplaces = []
    # 通过文本正则切分站点块，兼容前端 DOM 类名变动
    for i, meta in enumerate(sites_meta):
        site_pattern = re.escape(meta["name"]) + r"\s*共\s*([\d,]+)\s*件商品"
        m_site = re.search(site_pattern, full_text)
        if not m_site:
            continue

        site_total = extract_int(m_site.group(1))
        start_pos = m_site.end()

        # 找到下一个站点作为截取终点
        end_pos = len(full_text)
        if i + 1 < len(sites_meta):
            next_m = re.search(re.escape(sites_meta[i + 1]["name"]), full_text[start_pos:])
            if next_m:
                end_pos = start_pos + next_m.start()

        block_text = full_text[start_pos:end_pos]

        # 匹配单个榜单：例如 "FBA 60天新品榜 ... 4,238 件 最新 12-25 (1)"
        board_pattern = re.compile(
            r"(FBA|FBM|1688)\s*"
            r"([^\s·]+(?:\s+[^\s·]+)*?)\s+"
            r"((?:FBA|FBM|1688)\s+[^·]+·\s*[^\d]+?)\s*"
            r"([\d,]+)\s*件\s*"
            r"最新\s*([\d-]+)\s*\((\d+)\)"
        )

        boards = []
        for bm in board_pattern.finditer(block_text):
            b_type, b_name, b_desc, b_count, b_date, b_inc = bm.groups()
            boards.append({
                "type": b_type.strip(),
                "name": b_name.strip(),
                "desc": b_desc.strip(),
                "count": extract_int(b_count),
                "latest_date": b_date.strip(),
                "daily_new": int(b_inc)
            })

        marketplaces.append({
            "code": meta["code"],
            "flag": meta["flag"],
            "name": meta["name"],
            "total": site_total,
            "boards": boards
        })

    # 4. 提取所有 <a> 链接中的原始榜单/CSV 下载地址（用于前端跳转或下载）
    csv_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if ".csv" in href.lower():
            full_url = href if href.startswith("http") else f"https://d.myyxhy.top/{href.lstrip('/')}"
            csv_links.append({
                "title": a.get_text(strip=True),
                "url": full_url
            })

    result = {
        "sync_time": sync_time,
        "updated_at_utc": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "total_asins": total_asins,
        "marketplace_count": len(marketplaces),
        "board_count": sum(len(m["boards"]) for m in marketplaces),
        "marketplaces": marketplaces,
        "csv_links": csv_links
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"同步完成！共抓取 {result['marketplace_count']} 个站点，{result['board_count']} 个榜单，总商品数 {total_asins}。")

if __name__ == "__main__":
    fetch_and_parse()
