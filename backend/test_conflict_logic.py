query = "tư vấn xây lắp"
q = query.lower()

categories = {
    "HH": ["hàng hóa", "mua sắm", "thiết bị", "máy móc", "vật tư"],
    "XL": ["xây lắp", "xây dựng", "thi công"],
    "TV": ["tư vấn", "thiết kế", "giám sát"]
}

matched = []
results = []
for cat, keywords in categories.items():
    for kw in keywords:
        if kw in q:
            results.append(f"Found '{kw}' -> {cat}")
            matched.append(cat)
            break

results.append(f"\nMatched categories: {matched}")
results.append(f"Conflict: {len(matched) >= 2}")

with open("conflict_logic_result.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(results))
