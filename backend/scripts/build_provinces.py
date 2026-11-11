"""Sinh lại file provinces từ dữ liệu ES thực tế.

Nguyên tắc:
- Mỗi tỉnh giữ ĐÚNG 1 mã chính (mã có doc_count cao nhất trong ES).
- Mã không tồn tại trong ES bị loại bỏ.
- Aliases lấy từ provinces_v2.json + provinces.json (bản cũ) theo MÃ,
  không theo tên (tránh rò rỉ alias giữa các tỉnh).
- Trùng tên (Khánh Hoà/Khánh Hòa, Thanh Hóa/Thanh Hoá) được gộp 1 entry.

Output: backend/config/provinces.json
"""
import json
import os
import re
import subprocess
import sys
import unicodedata

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.join(os.path.dirname(__file__), "..")
CONFIG = os.path.join(ROOT, "config")
ES_CODES_FILE = os.path.join(ROOT, "es_codes.json")

SPECIAL_CODES = {
    "824": "Toàn quốc",
    "825": "Ngoài lãnh thổ Việt Nam",
}
# Mã không phải tỉnh, hoặc thuộc tỉnh khác -> bỏ qua
SKIP_CODES = {"46"}  # Huế cũ, đã gộp vào Thừa Thiên Huế (411)


def deaccent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm(s):
    s = deaccent(s.lower())
    s = re.sub(r"\s+", " ", s).strip()
    return s


def norm_prov(s):
    """Chuẩn hóa tên tỉnh để gộp trùng: bỏ prefix hành chính."""
    s = norm(s)
    s = re.sub(r"^(tinh|thanh pho|tp\.?|thành phố)\s+", "", s)
    return s.strip()


def load_git_old():
    """Lấy provinces.json cũ (bản trong git HEAD) để bổ sung alias."""
    try:
        out = subprocess.run(
            ["git", "show", "HEAD:backend/config/provinces.json"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        )
        if out.returncode == 0 and out.stdout.strip():
            return json.loads(out.stdout)
    except Exception:
        pass
    return {}


def main():
    with open(ES_CODES_FILE, "r", encoding="utf-8") as f:
        es = json.load(f)

    es_info = {}
    for b in es["aggregations"]["codes"]["buckets"]:
        names = b["names"]["buckets"]
        es_info[b["key"]] = {
            "total": b["doc_count"],
            "dominant": names[0]["key"],
            "dominant_count": names[0]["doc_count"],
        }

    # ---- 1. Tên hiển thị theo mã, từ tên chiếm ưu thế trong ES
    code_to_prov = {}
    for code, info in es_info.items():
        if code in SPECIAL_CODES:
            code_to_prov[code] = SPECIAL_CODES[code]
        else:
            code_to_prov[code] = re.sub(r"^(Tỉnh|Thành phố|TP\.?)\s+", "", info["dominant"]).strip()

    # ---- 2. Gom alias theo MÃ
    # code -> set(alias)
    alias_by_code = {}

    with open(os.path.join(CONFIG, "provinces_v2.json"), "r", encoding="utf-8") as f:
        v2 = json.load(f)

    # Mỗi tỉnh trong v2 -> mã ES chính (mã đầu tiên có trong ES)
    for name, data in v2.items():
        codes = data.get("codes", [])
        es_codes = [c for c in codes if c in es_info]
        if not es_codes:
            continue
        primary = es_codes[0]
        pool = {name}
        pool.update(data.get("aliases", []))
        pool.update(data.get("search_keys", []))
        alias_by_code.setdefault(primary, set()).update(pool)

    # File cũ (git HEAD): key "code" (mã 2 chữ số) -> tên + aliases
    old = load_git_old()
    # map tên cũ -> mã ES chính qua v2
    name_to_es = {}
    for name, data in v2.items():
        es_codes = [c for c in data.get("codes", []) if c in es_info]
        if es_codes:
            name_to_es[norm_prov(name)] = es_codes[0]
    for name, data in old.items():
        code = data.get("code")
        es_code = name_to_es.get(norm_prov(name))
        if not es_code:
            continue
        pool = {name}
        pool.update(data.get("aliases", []))
        alias_by_code.setdefault(es_code, set()).update(pool)

    # ---- 3. Gom tỉnh theo tên chuẩn hóa, chọn mã nhiều docs nhất
    prov_codes = {}
    for code, prov in code_to_prov.items():
        if code in SPECIAL_CODES or code in SKIP_CODES:
            continue
        key = norm_prov(prov)
        count = es_info[code]["total"]
        cur = prov_codes.get(key)
        if cur is None or count > cur[1]:
            prov_codes[key] = (code, count)

    # ---- 4. Sinh output
    out = {}
    for key, (code, count) in sorted(prov_codes.items(), key=lambda kv: -kv[1][1]):
        display = code_to_prov[[c for c, p in code_to_prov.items() if norm_prov(p) == key][0]]
        pool = alias_by_code.get(code, set())
        # Dedupe theo norm nhưng giữ biến thể không dấu (rule_intent match
        # bằng alias.lower(), KHÔNG bỏ dấu -> cần "thanh hoa" cho "Thanh Hoá")
        variants = {}
        for a in pool:
            k = norm(a)
            if k not in variants:
                variants[k] = a
            elif a == k and variants[k] != k:
                # ưu tiên bản KHÔNG dấu (rule_intent match alias.lower() không bỏ dấu)
                variants[k] = a
        # luôn có biến thể không dấu
        display_norm = norm_prov(display)
        variants.setdefault(display_norm, display_norm)
        aliases = sorted(variants.values())
        # tên chính đã match qua key nên không cần trong aliases
        aliases = [a for a in aliases if a != display]
        out[display] = {
            "codes": [code],
            "aliases": aliases,
            "search_keys": [],
            "doc_count": count,
        }
        if not aliases and code not in SPECIAL_CODES:
            print(f"  [!] {display} ({code}) không có alias. pool={alias_by_code.get(code)}")

    for code, name in SPECIAL_CODES.items():
        if code in es_info:
            out[name] = {
                "codes": [code],
                "aliases": [name, name.lower()],
                "search_keys": [],
                "doc_count": es_info[code]["total"],
            }

    path = os.path.join(CONFIG, "provinces.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    total = sum(v["doc_count"] for v in out.values())
    print(f"Đã ghi {path}")
    print(f"Số tỉnh: {len(out)} | tổng docs: {total:,}")
    no_alias = [n for n, v in out.items() if not v["aliases"]]
    print(f"Tỉnh không có alias ({len(no_alias)}): {', '.join(no_alias)}")
    print(f"\nMã bị loại (không có trong ES): {sorted(set(json.load(open(os.path.join(CONFIG,'provinces_v2.json'),encoding='utf-8')).get('Hà Nội',{}).get('codes',[])) - set(es_info))}")
    for name, data in sorted(out.items(), key=lambda x: -x[1]["doc_count"])[:15]:
        print(f"  {name:<26} {data['codes'][0]:>4} {data['doc_count']:>8,}  alias={len(data['aliases'])}")


if __name__ == "__main__":
    main()
