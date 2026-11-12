# Implementation Plan - Search Quality Improvements

## Completed
- ✅ Mục 1: Fix đ→d normalization trong LocationService._deaccent()
- ✅ Mục 2: Topic extraction đã là phép trừ (rule_intent._strip_spans)
- ✅ Mục 3: Step 2c conflict detection không dùng LLM (chỉ regex)

## Todo

### Mục 4: Field folded + synonym dict
- [ ] Thêm analyzer asciifolding vào ES mapping
- [ ] Thêm field `search_text.folded` cho bid_name
- [ ] Tạo synonym dictionary cho BM25 (giao thông ↔ đường, cầu; y tế ↔ bệnh viện)
- [ ] Update search query để dùng folded field

### Mục 5: Đo P@10 với relevance terms
- [ ] Tạo `RELEVANT_TERMS` dict cho các câu semantic trong golden test
- [ ] Implement `precision_at_k()` function
- [ ] Chạy ablation: BM25 only | Vector only | Hybrid | Hybrid+expansion
- [ ] Generate report so sánh P@10 theo config

### Mục 6: Query expansion cho semantic queries
- [ ] Detect semantic queries (không có technical terms, BM25 score thấp)
- [ ] LLM prompt sinh 3-5 cụm từ kiểu tên gói thầu
- [ ] Chạy search cho từng cụm, merge bằng RRF
- [ ] Cache LLM expansion results

### Mục 7: Gợi ý thu hẹp cho câu rộng
- [ ] Detect too_broad queries (total > threshold, topic ngắn)
- [ ] Chạy aggregation để đếm theo investField, province, year
- [ ] Format gợi ý: "Có X gói [topic], chủ yếu [category]. Anh/chị muốn lọc theo tỉnh/năm/giá?"
- [ ] Trả top 10 + suggestion

### Mục 8: So sánh embedding models (chỉ khi P@10 chứng minh cần)
- [ ] Đợi kết quả mục 5
- [ ] Nếu vector search P@10 < 0.3: test bge-m3, multilingual-e5
- [ ] So sánh latency, license, infra cost
- [ ] Quyết định có cần fine-tune không

## Order of Execution
1. Mục 4 (folded field) - low cost, high impact cho typo/no-accent
2. Mục 5 (P@10 measurement) - cần làm để có evidence
3. Mục 6 (query expansion) - medium cost, giải quyết semantic gap
4. Mục 7 (narrowing suggestion) - medium cost, UX improvement
5. Mục 8 (embedding comparison) - chỉ làm nếu mục 5 chứng minh cần
