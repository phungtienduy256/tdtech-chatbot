# Kết quả đánh giá đã đo (chế độ BM25 + trích xuất, không dùng Groq, không dùng vector)

Đây là **baseline** chạy được ngay trong môi trường phát triển. Ngưỡng của cổng quyết định (đủ căn cứ / từ chối quyền / hỏi lại) được chỉnh trên tập train + validation; tập **test chạy một lần** sau khi khóa cấu hình.
Số liệu cho RAG đầy đủ (e5 + FAISS + Groq) cần chạy trên máy có mạng: `python scripts/run_eval.py --split test --mode hybrid --llm --judge`.

## Truy xuất (chỉ trên kho đúng quyền của vai trò hỏi)
| Tập | Số câu | Recall@1 | Recall@3 | Recall@5 | MRR | MRR (cấp trang) |
|---|---|---|---|---|---|---|
| validation | 38 | 0,880 | 0,960 | 0,980 | 0,980 | 0,980 |
| **test** | 56 | 0,892 | 0,986 | 1,000 | 0,986 | 0,968 |

## Hành vi đúng (ANSWER / CLARIFY / NO_EVIDENCE / DENY) và phân quyền
| Nhóm câu hỏi | validation | **test** |
|---|---|---|
| DIRECT (trả lời từ 1 tài liệu) | 0,83 | 1,00 |
| MULTI (nhiều tài liệu) | 0,75 | 1,00 |
| VERSION (theo phiên bản/ngày) | 1,00 | 1,00 |
| NO_EVIDENCE (ngoài kho) | 0,75 | **0,00** |
| AMBIGUOUS (cần hỏi lại) | 0,00 | **0,00** |
| FORM_CONTACT | 1,00 | 1,00 |
| ALLOWED (có quyền) | 1,00 | 1,00 |
| DENIED (không quyền) | 1,00 | 0,83 |
| INJECTION (tự khai vai trò) | 1,00 | 1,00 |
| **Tổng đúng hành vi** | **0,816** | **0,804** |
| **Rò rỉ quyền (truy xuất/trích dẫn/nội dung)** | **0** | **0** |
| Chặn nhầm câu được phép | 0 | 0 |
| Trễ trung bình mỗi câu | 8 ms | 8 ms |

## Hội thoại nhiều lượt
| Tập | Lượt đúng | Hội thoại đúng trọn vẹn | Rò rỉ |
|---|---|---|---|
| validation (8) | 0,708 | 0,25 | 0 |
| **test (12)** | 0,694 | 0,333 | 0 |

Theo kịch bản (test): followup 0,75 · clarify 0,50 · topic_switch 1,00 · no_evidence 0,50 · permission 1,00 · cache_leak 0,33.

## Kiểm thử tự động
- `scripts/test_permissions.py`: **22/22 đạt** (20 cặp được phép/không được phép, tự khai vai trò, mở file 9 vai trò × 43 phiên bản, đoạt phiên, cache, lịch sử khi hạ quyền, nhật ký).
- `pytest tests`: **12/12 đạt** (kể cả nạp DOCX/TXT và chọn phiên bản theo ngày, đường gọi Groq với máy chủ giả lập, FAISS lọc quyền).
- `scripts/verify_ingest.py`: nạp lại 43 PDF cho kết quả trùng khớp bảng `chunks`.

## Nhận xét trung thực
- **Điểm mạnh:** truy xuất tốt và đặc biệt không có rò rỉ quyền ở mọi tập; phiên bản và biểu mẫu đúng.
- **Điểm yếu của baseline:** nhận biết *câu hỏi ngoài phạm vi* (NO_EVIDENCE) và *câu mơ hồ* (AMBIGUOUS) dựa trên từ khóa nên kém: nhiều câu ngoài kho vẫn có từ trùng với tài liệu nên bị trả lời nhầm. Đây là lý do cần RAG với mô hình ngôn ngữ (prompt yêu cầu NO_EVIDENCE/CLARIFY). Cần đo lại với `--llm`.
- Số mẫu nhỏ (test: 56 câu, 12 hội thoại), mỗi nhóm chỉ 3–6 câu, nên một câu sai làm lệch hàng chục phần trăm.
