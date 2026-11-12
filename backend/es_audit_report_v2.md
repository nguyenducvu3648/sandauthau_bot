# Báo cáo kiểm tra Elasticsearch
- Index: `dauthaus_prod_526k_v2`
## 1. Phiên bản và kết nối
- Cluster: elasticsearch | Elasticsearch 9.5.5 (lucene 10.5.1)

## 2. Mapping các trường chính
- `publicDate`: type=date format=None
- `bidCloseDate`: type=date format=None
- `bidCode`: type=keyword
- `bidPrice`: type=long
- `investField`: type=text fields=keyword
- `embedding`: type=dense_vector dims=384 index=True similarity=cosine
- `search_text`: type=text
- `locations`: type=object
  - locations.type = object (nested = filter/aggregation phải dùng nested)
  - locations._id: text
  - locations.districtCode: text
  - locations.districtName: text
  - locations.provCode: text
  - locations.provName: text
  - locations.wardCode: text
  - locations.wardName: text

## 3. Độ phủ trường (số gói thiếu từng trường)
- Tổng số gói (_count): 452000
- `bidCode`: có 0 | thiếu 452000 (100.0%)
- `publicDate`: có 452000 | thiếu 0 (0.0%)
- `bidCloseDate`: có 452000 | thiếu 0 (0.0%)
- `bidPrice`: có 452000 | thiếu 0 (0.0%)
- `investField`: có 452000 | thiếu 0 (0.0%)
- `search_text`: có 452000 | thiếu 0 (0.0%)
- `embedding`: có 452000 | thiếu 0 (0.0%)
- mã tỉnh (provCode): có 432454 | thiếu 19546 (4.3%) -> gói thiếu mã tỉnh không bao giờ xuất hiện khi lọc địa điểm
- Lưu ý: gói thiếu embedding không tìm được bằng vector search.

## 4. Loại gói thầu (investField)
- HH: 179583
- XL: 151099
- PTV: 67780
- TV: 51878
- : 982
- HON_HOP: 677
- KHAC: 1
- (thiếu trường): 0
- Tổng các nhóm + thiếu = 452000 | tổng index = 452000

## 5. Bảng mã tỉnh trong ES
- Số mã tỉnh khác nhau: 0

| mã | số gói | tên trong ES (top) |
|---|---|---|

## 7. Tính duy nhất của mã gói thầu
- Số mã khác nhau (xấp xỉ khi lớn hơn 40.000): 0 | tổng gói: 452000
- Nếu số mã < số gói thì có mã trùng giữa các thông báo; đừng dùng bidCode làm khóa duy nhất cho RRF hoặc sort phụ khi chưa xử lý trùng.

## 8. Thử các kiểu sort (kiểm tra có lỗi 400 hay cảnh báo không)
- [sort ngày có time_zone + _id (cách đang dùng)] -> HTTP 400: [1:93] [field_sort] unknown field [time_zone]
- [sort ngày + _id] -> HTTP 400: Fielddata access on the _id field is disallowed, you can re-enable it by updating the dynamic cluster setting: indices.id_field_data.enabled
- [sort ngày (missing last) + khóa phụ mã gói thầu] -> OK, 3 gói đầu có publicDate = ['2025-08-27T09:17:35.400000', '2025-07-29T01:13:53.924000', '2025-07-25T10:44:04.179000']

## 9. Mẫu giá trị ngày thực tế (kiểm tra có offset múi giờ không)
- {'bidCloseDate': '2022-11-21T03:00:00', 'publicDate': '2022-11-10T09:17:05.770000'}
- {'bidCloseDate': '2022-11-17T09:30:00', 'publicDate': '2022-11-10T09:16:19.697000'}
- {'bidCloseDate': '2022-11-30T10:15:00', 'publicDate': '2022-11-10T09:19:05.872000'}
- Giá trị không có offset (không có 'Z' hoặc '+07:00') sẽ bị ES coi là UTC. Đối chiếu một gói với trang gốc để biết đó là giờ Việt Nam hay UTC.
