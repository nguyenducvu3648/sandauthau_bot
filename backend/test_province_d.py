"""Test d->d normalization cho cac tinh bat dau bang D."""
from app.services.location_service import LocationService

provinces_with_d = [
    "Da Nang",
    "Dien Bien",
    "Dong Nai",
    "Dong Thap",
    "Dak Lak",
    "Dak Nong"
]

results = []
for prov in provinces_with_d:
    codes = LocationService.get_province_codes(prov)
    results.append(f"{prov}: {codes[0] if codes else 'FAIL'}")

    no_accent = prov.lower()
    codes_no = LocationService.get_province_codes(no_accent)
    results.append(f"  {no_accent}: {codes_no[0] if codes_no else 'FAIL'}")

with open("test_province_d_output.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(results))

print("Output saved to test_province_d_output.txt")
