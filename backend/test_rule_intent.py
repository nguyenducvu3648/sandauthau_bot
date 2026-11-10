"""Self-check rule_intent: filter/sort/tham chiếu/tín hiệu cần LLM. Không cần server."""
from app.services import rule_intent as R

PROV = {"Hà Nội": ["101", "01"], "Hải Phòng": ["103", "31"], "Hà Nam": ["107"],
        "Đà Nẵng": ["501"], "TP.HCM": ["701", "79"]}

# --- filter cơ bản
r = R.parse("gói thầu xây dựng trên 10 tỷ", PROV)
assert r["filters"]["price_min"] == 10_000_000_000, r
assert "price_max" not in r["filters"], r
assert "xây dựng" in r["topic"], r
assert not r["needs_llm"], r

r = R.parse("gói thầu tư vấn giám sát ở Hải Phòng dưới 1 tỷ", PROV)
assert r["filters"]["price_max"] == 1_000_000_000, r
assert r["filters"]["location"]["include"] == ["103", "31"], r
assert "tư vấn giám sát" in r["topic"], r

r = R.parse("mua sắm máy tính năm 2024", PROV)
assert r["filters"]["year"] == 2024 and "máy tính" in r["topic"], r

r = R.parse("thầu từ 500 triệu đến 3 tỷ", PROV)
assert r["filters"]["price_min"] == 500_000_000, r
assert r["filters"]["price_max"] == 3_000_000_000, r

# --- status (vấn đề 1: trước đây mất hẳn)
assert R.parse("gói thầu đang mở thầu ở Đà Nẵng", PROV)["filters"]["status"] == "open"
assert R.parse("gói thầu còn hạn nộp hồ sơ", PROV)["filters"]["status"] == "open"
assert R.parse("gói thầu đã đóng ở Hà Nội", PROV)["filters"]["status"] == "closed"

# --- sort (vấn đề 1: trước đây mất hẳn)
assert R.parse("gói đắt nhất ở TP.HCM", PROV)["sort"] == "price_desc"
assert R.parse("gói thầu rẻ nhất", PROV)["sort"] == "price_asc"
assert R.parse("gói thầu mới nhất", PROV)["sort"] == "newest"
assert R.parse("gói sắp hết hạn", PROV)["sort"] == "deadline_asc"

# "đắt nhất ở TP.HCM" = lọc tỉnh + sort giá giảm
r = R.parse("gói đắt nhất ở TP.HCM", PROV)
assert r["filters"]["location"]["include"] == ["701", "79"] and r["sort"] == "price_desc", r

# Hà Nam không bị Hà Nội ăn trước (longest match)
assert R.parse("gói thầu ở Hà Nam", PROV)["filters"]["location"]["include"] == ["107"]

# --- tín hiệu cần LLM: luật KHÔNG được im lặng bỏ qua
for q in ["gói thầu xây lắp, không phải tư vấn",
          "so sánh gói A với gói B",
          "có bao nhiêu gói ở Hà Nội",
          "gói thầu đóng trong tháng này"]:
    assert R.parse(q, PROV)["needs_llm"], q

assert not R.parse("thiết bị y tế ở Hà Nội", PROV)["needs_llm"]

# --- tham chiếu (vấn đề 3)
assert R.detect_reference("gói đó đóng thầu khi nào?") == 0
assert R.detect_reference("nó giá bao nhiêu") == 0
assert R.detect_reference("gói thứ 2 giá bao nhiêu") == 2
assert R.detect_reference("gói 3 ở đâu") == 3
assert R.detect_reference("cái đầu tiên của ai") == 1
assert R.detect_reference("gói cuối cùng") == -1
assert R.detect_reference("thiết bị y tế ở Hà Nội") is None
assert R.detect_reference("tìm gói thầu xây dựng") is None

# --- thuộc tính trả lời bằng template
assert R.detect_attribute("gói đó đóng thầu khi nào?") == "close_date"
assert R.detect_attribute("nó giá bao nhiêu") == "price"
assert R.detect_attribute("chủ đầu tư là ai") == "entity"
assert R.detect_attribute("gói đó ở đâu") == "location"
assert R.detect_attribute("tìm gói thầu xây dựng") is None

# --- topic rỗng khi câu chỉ có filter
r = R.parse("thiết bị y tế", PROV)
assert r["filters"] == {} and r["topic"] == "thiết bị y tế", r

# --- alias thật từ provinces_v2.json (HCM, Sài Gòn), và alias ngắn không khớp bừa
from app.services.location_service import LocationService

REAL = LocationService._load_provinces()
assert R.parse("gói thầu ở TP.HCM", REAL)["filters"]["location"]["include"] == ["701", "79"]
assert R.parse("gói thầu ở Sài Gòn", REAL)["filters"]["location"]["include"] == ["701", "79"]
assert R.parse("gói thầu ở Hà Nội", REAL)["filters"]["location"]["include"][0] == "101"
# "hp" trong "thiết bị hpc" không được gán thành Hải Phòng
assert "location" not in R.parse("mua thiết bị hpc", REAL)["filters"]

# Nhiều tỉnh trong 1 câu -> bóc hết, không chỉ 1.
# Mã đối chiếu trực tiếp với ES (eval_100.json ghi sai mã mấy tỉnh này).
inc = R.parse("thầu ở Hải Phòng và Quảng Ninh", REAL)["filters"]["location"]["include"]
assert "103" in inc and "225" in inc, inc
inc = R.parse("thầu ở Bắc Giang, Bắc Ninh", REAL)["filters"]["location"]["include"]
assert "221" in inc and "223" in inc, inc
# Một tỉnh khớp qua nhiều alias chỉ tính 1 lần
inc = R.parse("gói thầu ở Hà Nội, thủ đô", REAL)["filters"]["location"]["include"]
assert inc.count("101") == 1, inc

print("OK - test_rule_intent passed")
