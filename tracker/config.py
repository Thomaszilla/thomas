"""追蹤設定：目的地、停留天數、搜尋範圍、降價門檻。改這裡就好。"""

ORIGIN = "TPE"
CURRENCY = "TWD"

# 出發日搜尋範圍：從今天往後幾週，每週抽 1 個出發日（每天輪替星期幾，一週內就會涵蓋週一到週日）
START_OFFSET_DAYS = 7
WEEKS_AHEAD = 26

# 停留天數（依地區）
STAY_DAYS = {"JP": 5, "KR": 5, "CN": 5, "US": 10, "EU": 10, "AU": 10}

# 每幾天更新一次（GitHub Actions 每天醒來，不是更新日就直接結束）
UPDATE_EVERY_DAYS = 3
UPDATE_PHASE = 1  # 台北日期 ordinal % 3 == 1 的那天更新（2026-12-10 起算）

# 降價通知：今天最低價 <= 過去 N 天最低價 * (1 - DROP_PCT)
DROP_LOOKBACK_DAYS = 30
DROP_PCT = 0.10

# 每次查詢間隔（秒），避免被 Google 擋
REQUEST_DELAY = (1.5, 3.5)

# 傳統（非廉價）航空：星宇、長榮、華航、國泰
FULL_SERVICE = {"JX": "星宇航空", "BR": "長榮航空", "CI": "中華航空", "CX": "國泰航空"}

REGION_NAMES = {"JP": "日本", "KR": "南韓", "CN": "中國", "US": "美國", "EU": "歐洲", "AU": "澳洲"}

# id, 中文名, 地區, 機場（多機場城市會每個都查，取最便宜）
DESTINATIONS = [
    ("tokyo", "東京", "JP", ["NRT", "HND"]),
    ("osaka", "大阪", "JP", ["KIX"]),
    ("nagoya", "名古屋", "JP", ["NGO"]),
    ("fukuoka", "福岡", "JP", ["FUK"]),
    ("sapporo", "札幌", "JP", ["CTS"]),
    ("okinawa", "沖繩", "JP", ["OKA"]),
    ("seoul", "首爾", "KR", ["ICN", "GMP"]),
    ("busan", "釜山", "KR", ["PUS"]),
    ("daegu", "大邱", "KR", ["TAE"]),
    ("jeju", "濟州島", "KR", ["CJU"]),
    ("shanghai", "上海", "CN", ["PVG", "SHA"]),
    ("beijing", "北京", "CN", ["PEK", "PKX"]),
    ("guangzhou", "廣州", "CN", ["CAN"]),
    ("shenzhen", "深圳", "CN", ["SZX"]),
    ("xiamen", "廈門", "CN", ["XMN"]),
    ("losangeles", "洛杉磯", "US", ["LAX"]),
    ("sanfrancisco", "舊金山", "US", ["SFO"]),
    ("newyork", "紐約", "US", ["JFK"]),
    ("seattle", "西雅圖", "US", ["SEA"]),
    ("chicago", "芝加哥", "US", ["ORD"]),
    ("houston", "休士頓", "US", ["IAH"]),
    ("boston", "波士頓", "US", ["BOS"]),
    ("london", "倫敦", "EU", ["LHR"]),
    ("paris", "巴黎", "EU", ["CDG"]),
    ("amsterdam", "阿姆斯特丹", "EU", ["AMS"]),
    ("frankfurt", "法蘭克福", "EU", ["FRA"]),
    ("munich", "慕尼黑", "EU", ["MUC"]),
    ("vienna", "維也納", "EU", ["VIE"]),
    ("prague", "布拉格", "EU", ["PRG"]),
    ("milan", "米蘭", "EU", ["MXP"]),
    ("sydney", "雪梨", "AU", ["SYD"]),
    ("melbourne", "墨爾本", "AU", ["MEL"]),
    ("brisbane", "布里斯本", "AU", ["BNE"]),
    ("perth", "伯斯", "AU", ["PER"]),
]
