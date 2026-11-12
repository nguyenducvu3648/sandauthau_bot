# ES Audit Report
**ES Version:** 9.5.5
**Index:** dauthaus_prod_526k_v2

## Field Mapping
- `publicDate`: date
- `bidCloseDate`: date
- `bidPrice`: long
- `investField`: text
- `bidCode`: keyword
- `embedding`: dense_vector
- `locations`: object

## Document Stats
**Total docs:** 452,000

## Field Coverage
- `embedding`: 452,000/452,000 (100.0%)
- `locations.provName`: 432,454/452,000 (95.7%)
- `publicDate`: 452,000/452,000 (100.0%)
- `bidCloseDate`: 452,000/452,000 (100.0%)
- `bidPrice`: 452,000/452,000 (100.0%)
- `investField`: 452,000/452,000 (100.0%)

## investField Distribution
- `HH`: 179,583
- `XL`: 151,099
- `PTV`: 67,780
- `TV`: 51,878
- `(missing)`: 982
- `HON_HOP`: 677
- `KHAC`: 1
**Sum:** 452,000 (index total: 452,000)

## Province Codes in ES (72 unique)
- `Thành phố Hà Nội`: 69,036 docs → ❌ NO OWNER ⚠️
- `TP. Hồ Chí Minh`: 38,769 docs → ❌ NO OWNER ⚠️
- `Tỉnh Bà Rịa - Vũng Tàu`: 12,986 docs → ❌ NO OWNER ⚠️
- `Tỉnh Thanh Hoá`: 12,882 docs → ❌ NO OWNER ⚠️
- `Tỉnh Quảng Ninh`: 12,373 docs → ❌ NO OWNER ⚠️
- `Thành phố Hải Phòng`: 12,313 docs → ❌ NO OWNER ⚠️
- `Tỉnh Nghệ An`: 11,023 docs → ❌ NO OWNER ⚠️
- `Tỉnh Đồng Nai`: 9,447 docs → ❌ NO OWNER ⚠️
- `Thành phố Đà Nẵng`: 8,508 docs → ❌ NO OWNER ⚠️
- `Tỉnh Hưng Yên`: 8,136 docs → ❌ NO OWNER ⚠️
- `Tỉnh Quảng Nam`: 7,734 docs → ❌ NO OWNER ⚠️
- `Tỉnh Bắc Giang`: 7,652 docs → ❌ NO OWNER ⚠️
- `Tỉnh Đăk Lăk`: 7,392 docs → ❌ NO OWNER ⚠️
- `Tỉnh Thái Nguyên`: 7,168 docs → ❌ NO OWNER ⚠️
- `Tỉnh Hải Dương`: 6,841 docs → ❌ NO OWNER ⚠️
- `Tỉnh Vĩnh Phúc`: 6,584 docs → ❌ NO OWNER ⚠️
- `Tỉnh Thừa Thiên Huế`: 6,453 docs → ❌ NO OWNER ⚠️
- `Tỉnh Ninh Bình`: 6,370 docs → ❌ NO OWNER ⚠️
- `Tỉnh Khánh Hoà`: 6,321 docs → ❌ NO OWNER ⚠️
- `Tỉnh Lâm Đồng`: 6,164 docs → ❌ NO OWNER ⚠️
... +52 more codes

### ⚠️  Orphan Codes (20)
Codes in ES but not in provinces.json:
- `Thành phố Hà Nội`: 69,036 docs
- `TP. Hồ Chí Minh`: 38,769 docs
- `Tỉnh Bà Rịa - Vũng Tàu`: 12,986 docs
- `Tỉnh Thanh Hoá`: 12,882 docs
- `Tỉnh Quảng Ninh`: 12,373 docs
- `Thành phố Hải Phòng`: 12,313 docs
- `Tỉnh Nghệ An`: 11,023 docs
- `Tỉnh Đồng Nai`: 9,447 docs
- `Thành phố Đà Nẵng`: 8,508 docs
- `Tỉnh Hưng Yên`: 8,136 docs

### ⚠️  Zero-Doc Codes (65)
Codes in provinces.json but have 0 docs in ES:
- `101`: Hà Nội
- `701`: Hồ Chí Minh
- `401`: Thanh Hoá
- `717`: Bà Rịa - Vũng Tàu
- `225`: Quảng Ninh
- `103`: Hải Phòng
- `403`: Nghệ An
- `713`: Đồng Nai
- `501`: Đà Nẵng
- `109`: Hưng Yên

## bidCode Uniqueness
✓ No duplicate bidCodes

## Sort Compatibility Test
❌ `publicDate desc + _id`: BadRequestError(400, 'x_content_parse_exception', '[1:74] [field_sort] unknown field [time_zone]')
❌ `bidCloseDate asc + _id`: BadRequestError(400, 'x_content_parse_exception', '[1:75] [field_sort] unknown field [time_zone]')
❌ `bidPrice desc + _id`: BadRequestError(400, 'search_phase_execution_exception', 'Fielddata access on the _id field is disallowed, you can re-enable it by updating the dynamic cluster setting: indices.id_field_data.enabled')

## Date Format Sample
- publicDate: `2022-11-10T09:17:05.770000`
  bidCloseDate: `2022-11-21T03:00:00`
- publicDate: `2022-11-10T09:16:19.697000`
  bidCloseDate: `2022-11-17T09:30:00`
- publicDate: `2022-11-10T09:19:05.872000`
  bidCloseDate: `2022-11-30T10:15:00`
