import os
import re
import requests
import bs4
from models import HolidayInfo
from datetime import datetime, date

# 符合 "115/12/01"、"01/04" 等日期格式（可選民國年）
DATE_PATTERN = re.compile(r'(?:(\d{2,3})/)?(\d{1,2})/(\d{1,2})')
# 符合 "東部及跨線: "、"西部幹線：" 等區域前綴
REGION_PATTERN = re.compile(r'^\s*([^\d:：]+?)\s*[:：]')


def fetch_tra_holiday_info() -> list[HolidayInfo]:
    # 取得台鐵公告連假售票資訊
    verify_ssl = os.getenv("VERIFY_SSL") == "true"
    response = requests.get("https://www.railway.gov.tw/tra-tip-web/tip/tip00C/tipC21/view?subCode=8ae4cac28d0e8e3d018d131085d908fe", verify=verify_ssl)
    soup = bs4.BeautifulSoup(response.text, "html.parser")

    # 取得表格區塊
    holidays = []
    article = soup.find('div', class_="adm-article")
    news = article.find("table") if isinstance(article, bs4.Tag) else None
    if not isinstance(news, bs4.Tag):
        raise RuntimeError("台鐵網頁結構已變更，找不到連假售票資訊表格")
    year = None            # 目前推算的西元年（表格依售票日期排序，遇到月份變小即跨年）
    last_month = None
    prev_name = None       # 合併儲存格（rowspan）時沿用上一列的假期名稱與期間
    prev_period = None

    for item in news.find_all("tr"):
        tds = [clean_text(td.get_text()) for td in item.find_all("td")]
        if len(tds) >= 4:
            holiday_name, presale_text, period = tds[0], tds[1], tds[3]
            prev_name, prev_period = holiday_name, period
        elif len(tds) >= 2 and prev_name is not None and prev_period is not None:
            # 例如春節「西部幹線」列，名稱與假期欄位被上一列合併
            holiday_name, presale_text, period = prev_name, tds[0], prev_period
        else:
            # 標題列（th）或無法辨識的列
            continue

        match = DATE_PATTERN.search(presale_text)
        if not match:
            continue
        roc_year, month, day = match.group(1), int(match.group(2)), int(match.group(3))

        if roc_year:
            year = int(roc_year) + 1911
        elif year is None:
            year = datetime.today().year
        elif last_month is not None and month < last_month:
            year += 1
        last_month = month

        region = REGION_PATTERN.match(presale_text)
        if region:
            holiday_name = f"{holiday_name}({region.group(1)})"

        holidays.append(HolidayInfo("tra", holiday_name, period, date(year, month, day)))
    return holidays


def clean_text(text: str) -> str:
    # 移除 &nbsp; 與多餘空白
    return re.sub(r'\s+', ' ', text.replace('\xa0', ' ')).strip()
