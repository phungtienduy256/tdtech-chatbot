# Trợ lý tài liệu nội bộ TD Tech (RAG tiếng Việt, có phân quyền)

Chatbot web giúp nhân viên hỏi đáp nhiều lượt trên tài liệu nội bộ: **trả lời có dẫn nguồn (tên tài liệu, phiên bản, trang, đoạn bằng chứng)**,
**báo khi chưa đủ căn cứ**, **hỏi lại khi câu hỏi mơ hồ**, và **chỉ dùng tài liệu mà tài khoản được phép xem**.

**Công nghệ:** Python · FastAPI (backend) · Streamlit (giao diện) · SQLite · BM25 (baseline) + multilingual-e5-small + FAISS (RAG, tùy chọn) · Groq API (mô hình ngôn ngữ).

---
## 1. Cài đặt (làm một lần)

Cần Python 3.10 trở lên. Mở Terminal (Windows: PowerShell) tại thư mục dự án:

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows        |   macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
```

**(Tùy chọn, khuyến nghị) bật tìm kiếm vector để so sánh với baseline:**
```bash
pip install -r requirements-dense.txt
python scripts/build_index.py     # tải mô hình ~470 MB lần đầu, rồi dựng chỉ mục FAISS
```

**Tài khoản thử và khóa Groq**
```bash
python scripts/create_users.py    # tạo 11 tài khoản thử (CHỈ chạy lần đầu: lệnh này xóa và tạo lại toàn bộ tài khoản)
python scripts/hello_groq.py      # kiểm tra khóa Groq và xem danh sách mô hình
```
Khóa Groq và tên mô hình nằm trong tệp `.env`. Nếu `hello_groq.py` báo tên mô hình không có trong danh sách, hãy sửa `GROQ_MODEL`.

## 2. Chạy

Cách nhanh: `start.bat` (Windows) hoặc `./start.sh` (macOS/Linux).
Hoặc chạy tay, **hai cửa sổ Terminal**:
```bash
uvicorn app.main:app --port 8000         # cửa sổ 1: backend (tài liệu API: http://localhost:8000/docs)
streamlit run ui/streamlit_app.py        # cửa sổ 2: giao diện, mở http://localhost:8501
```
Nếu chưa có khóa Groq hoặc mất mạng, hệ thống **tự chuyển sang chế độ trích xuất** (lấy nguyên câu có căn cứ từ tài liệu) và vẫn dùng được.

## 3. Tài khoản thử (mật khẩu chung `TDTech@2026`)
| Tên đăng nhập | Vai trò | Xem được |
|---|---|---|
| nhanvien1, nhanvien2 | Nhân viên | Tài liệu chung |
| nhansu1 | Nhân sự | Chung + tài liệu Nhân sự |
| cntt1 | CNTT | Chung + tài liệu CNTT |
| ketoan1 | Kế toán | Chung + tài liệu Kế toán |
| kinhdoanh1 | Kinh doanh | Chung + tài liệu Kinh doanh |
| phapche1 | Pháp chế | Chung + tài liệu Pháp chế |
| quanly1 | Trưởng phòng | Chung + nhóm “Dành cho quản lý” |
| quanly_kt | Trưởng phòng Kế toán | Quản lý + Kế toán |
| bgd1 | Ban giám đốc | Tất cả |
| admin | Quản trị | **Không đọc nội dung**; quản lý tài khoản, nguồn tài liệu, nhật ký |

**Thử ngay:** đăng nhập `nhanvien1`, hỏi *“Chênh lệch số liệu bao nhiêu thì phải giải trình bằng văn bản?”* → bị từ chối. Đăng xuất, vào `ketoan1`, hỏi lại đúng câu đó → có đáp án kèm trích dẫn.

## 4. Dùng giao diện
- **Đăng nhập:** nhập tài khoản hoặc bấm nút đăng nhập nhanh.
- **Trò chuyện:** gõ câu hỏi ở ô dưới cùng, hoặc bấm một câu gợi ý. Mỗi câu trả lời có nhãn (*Có căn cứ trong tài liệu / Chưa đủ căn cứ / Cần làm rõ thêm / Không có quyền truy cập*), khối **Nguồn tham khảo** (tên tài liệu, phiên bản, ngày áp dụng, trang, đoạn bằng chứng), nút **Mở tài liệu gốc** và **Xem cả mục trong tài liệu**.
- **Tra theo ngày cụ thể** (thanh bên): xem quy định đang có hiệu lực vào một ngày trong quá khứ. Có thể gõ thẳng trong câu hỏi, ví dụ *“Hồi tháng 4/2026 đăng nhập VPN có cần MFA không?”*.
- **Gửi yêu cầu tới bộ phận phụ trách:** khi chưa đủ căn cứ hoặc bị từ chối, bấm nút này để tạo yêu cầu vào hàng đợi hỗ trợ giả lập. Xem lại ở mục **Yêu cầu hỗ trợ**.
- **Quản trị (tài khoản admin):** tạo/khóa tài khoản, đổi vai trò, tải lên tài liệu hoặc **phiên bản mới** (PDF/DOCX/TXT), xem nhật ký truy cập (lọc các lần bị từ chối), xử lý yêu cầu hỗ trợ, xem thống kê.

## 5. Cấu trúc thư mục
```
tdtech-chatbot/
├── .env  .env.example  requirements*.txt  start.bat  start.sh
├── data/               tdtech.db (cơ sở dữ liệu), raw/ (43 PDF gốc), questions.jsonl, conversations.jsonl, splits.json
├── indexes/            (tự tạo) embeddings.npy, chunk_ids.json
├── app/
│   ├── config.py       đọc .env
│   ├── db.py           kết nối SQLite, thêm cột/bảng cần thiết
│   ├── security.py     băm mật khẩu (PBKDF2), token JWT
│   ├── permissions.py  vai trò → nhóm được đọc; nạp kho đoạn ĐÃ LỌC quyền và phiên bản
│   ├── ingest.py       đọc PDF/DOCX/TXT, cắt theo mục, ghi DB (phiên bản mới → bản cũ hết hiệu lực)
│   ├── retrieval/      tokenize.py (tiền xử lý), bm25.py, dense.py (e5 + FAISS), hybrid.py (RRF), indexer.py
│   ├── conversation.py câu nối tiếp, ghép câu làm rõ, đọc ngày trong câu hỏi
│   ├── prompts.py      prompt gửi Groq    ·   llm.py  gọi Groq, thử lại khi bị giới hạn tốc độ
│   ├── rag.py          pipeline một lượt hỏi (hàm Engine.respond)
│   ├── service.py      lưu phiên/lịch sử, cache, nhật ký, hàng đợi hỗ trợ
│   ├── cache.py  audit.py  schemas.py
│   └── main.py         các API: /auth/login, /chat, /files, /sessions, /tickets, /admin/...
├── ui/streamlit_app.py giao diện web tiếng Việt
├── scripts/            create_users, build_index, hello_groq, verify_ingest, run_eval, test_permissions
└── tests/              pytest: phân quyền, Groq (máy chủ giả lập), FAISS lọc quyền, nạp phiên bản
```

## 6. Luồng xử lý một câu hỏi
1. Giao diện gửi `{message, session_id}` kèm token đăng nhập.
2. Backend lấy **user_id từ token**, tra **vai trò trong CSDL** (không bao giờ tin vai trò gõ trong chat hoặc gửi kèm).
3. Từ ma trận quyền tính các nhóm được đọc → nạp **kho đoạn được phép, đúng phiên bản** (hiện hành, hoặc theo ngày nếu câu hỏi nêu thời điểm). Mọi bước tìm kiếm chỉ chạy trên kho này.
4. Viết lại câu nối tiếp thành câu độc lập (ghép câu làm rõ, “nhắc lại câu trước”, đại từ), dùng **lịch sử của đúng người dùng và đúng phạm vi quyền**.
5. Tra bộ nhớ đệm (khóa gồm mã băm phạm vi quyền).
6. Truy xuất BM25 (+ vector, trộn RRF nếu có) → cổng quyết định:
   - khớp tài liệu **không được xem** tốt hơn tài liệu được xem → mẫu **từ chối quyền** (chỉ gợi ý liên hệ, không nêu nội dung/tên mục/trang);
   - độ phủ từ khóa thấp → **chưa đủ căn cứ** + gợi ý liên hệ;
   - câu ngắn khớp ngang nhau nhiều mục → **hỏi lại**.
7. Sinh câu trả lời: Groq (prompt chỉ chứa đoạn được phép, yêu cầu JSON) hoặc, nếu không có Groq, trích câu bằng chứng. Backend **kiểm tra mọi trích dẫn phải nằm trong các đoạn đã đưa vào prompt** và tự dựng nguồn từ CSDL.
8. Lưu lịch sử, cache, nhật ký truy cập; trả kết quả. Mở file/trang gốc đi qua `/files/...` và **kiểm tra quyền lại**.

## 7. Đánh giá và kiểm thử
```bash
python scripts/run_eval.py --split validation --mode bm25 --no-llm     # baseline BM25 + trích xuất
python scripts/run_eval.py --split validation --mode hybrid --no-llm   # BM25 + vector (cần build_index.py)
python scripts/run_eval.py --split validation --mode hybrid --llm --judge   # đầy đủ với Groq, chấm đúng/đủ/có nguồn bằng LLM
python scripts/test_permissions.py                                      # kiểm thử phân quyền đầu-cuối (22 kiểm tra)
pytest tests -q                                                          # 12 kiểm thử tự động (chạy trên bản sao DB)
```
Chỉ số: Recall@1/3/5, MRR (cấp tài liệu và cấp trang), đúng hành vi (ANSWER/CLARIFY/NO_EVIDENCE/DENY), trích dẫn đúng, tỉ lệ rò rỉ quyền, chặn nhầm câu được phép, đúng phiên bản, mức hoàn thành hội thoại, thời gian và token. Quy tắc: chỉnh tham số trên train/validation, **chạy test một lần ở cuối**. Kết quả đã đo xem `KET_QUA_DANH_GIA.md`.

## 8. Xử lý lỗi thường gặp
| Hiện tượng | Cách xử lý |
|---|---|
| “Không kết nối được máy chủ” | Backend chưa chạy: chạy `uvicorn app.main:app --port 8000` |
| Đăng nhập báo sai mật khẩu | Chạy `python scripts/create_users.py` (lần đầu); mật khẩu mặc định `TDTech@2026` |
| Câu trả lời luôn là “trích xuất trực tiếp” | Chưa có khóa Groq, sai `GROQ_MODEL`, hoặc mất mạng: chạy `python scripts/hello_groq.py` |
| Lỗi 429 từ Groq | Vượt giới hạn gói miễn phí: hệ thống tự thử lại; khi chạy `run_eval --llm` hãy chạy từng tập một |
| Thanh quản trị “Tìm kiếm vector: tắt” | Chưa cài `requirements-dense.txt` hoặc chưa chạy `build_index.py` |
| Cần đưa dữ liệu về ban đầu | Chép lại `tdtech.db` từ bộ dữ liệu gốc rồi chạy `create_users.py` |

## 9. Bảo mật khi triển khai thật
- Khóa Groq trong `.env` đã từng được gửi qua trò chuyện: **hãy tạo khóa mới ở console.groq.com và thay vào `.env`**, thu hồi khóa cũ. Không đưa `.env` lên git (đã có trong `.gitignore`).
- Đổi `JWT_SECRET`, đặt `SHOW_DEMO_ACCOUNTS=false`, đổi mật khẩu các tài khoản thử, chạy sau HTTPS.
- Cache và lịch sử được tách theo người dùng và phạm vi quyền; khi quản trị đổi vai trò, phiên cũ ngoài phạm vi quyền mới không còn hiển thị hay được dùng.

## 10. Giới hạn
- Bộ dữ liệu nhỏ (40 tài liệu giả lập, đoạn ngắn), nên số đo cao hơn so với tài liệu thật.
- Cổng “đủ căn cứ” ở chế độ trích xuất dựa trên độ phủ từ khóa nên còn nhầm với câu hỏi diễn đạt khác tài liệu; có Groq thì ngưỡng được nới và mô hình tự xét. Ngưỡng nằm trong `.env`/`config.py`.
- Tìm kiếm vector (e5 + FAISS) và gọi Groq thật **chưa được chạy thử trong môi trường phát triển** (không có mạng tới Hugging Face và Groq); mã đã được kiểm thử bằng bộ nhúng giả và máy chủ Groq giả lập. Hãy chạy `hello_groq.py` và `build_index.py` trên máy bạn để xác nhận.
