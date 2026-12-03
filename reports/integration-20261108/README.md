# Kết quả kiểm thử ngày 08/11/2026

Đã chạy Frontend tại `localhost:3000`, Backend tại `localhost:8000`, dịch vụ ML tại `localhost:8001` và truy vấn độc lập PostgreSQL 16.15. Kịch bản trình duyệt không chặn hoặc thay phản hồi API.

## Kết quả

| Nội dung | Kết quả | Tệp đối chiếu |
|---|---|---|
| Backend | 38 đạt, 0 lỗi, 0 bỏ qua; 61,76 giây | backend-pytest.log; backend-junit.xml |
| ML | 27 đạt, 0 lỗi, 0 bỏ qua; 15,75 giây; 17 OptimizeWarning | ml-pytest.log; ml-junit.xml |
| Tạo hồ sơ, dự đoán, sửa, dự đoán lại, tải lại | Hồ sơ 307512, kết quả #3 và #4, phiên bản đầu vào 1 và 2 | browser-real-stack.json |
| Kiểm tra dữ liệu lưu | ID, đầu vào và xác suất khớp API; có đủ hai sự kiện ghi nhật ký dự đoán | postgresql-verification.json |
| Kiểm tra ML trực tiếp | Cùng đầu vào cho cùng kết quả đã lưu; sai số dưới 1e-9 | live-api-evidence.json |
| Revision cũ | API trả 409 | browser-real-stack.json |
| Phân quyền | Không đăng nhập: 401; OFFICER gọi /users: 403; tạo/khóa ADMIN: 400 | live-api-evidence.json |
| Bấm dự đoán liên tiếp | Một PUT rồi một POST, trả 201 | double-click.json |
| Bố cục | Một trang chi tiết × 5 độ rộng 320–1440, không tràn ngang | browser-real-stack.json |
| Mất kết nối ML | Kết nối thật tới cổng đóng; trả 503, không có dự đoán trong SQLite thử | backend-pytest.log, test_real_ml_connection_refused_does_not_persist_prediction |
| Cập nhật đồng thời | Hai PUT cùng phiên bản trên PostgreSQL: 200/409, chỉ tăng phiên bản một lần | live-api-evidence.json |
| Sửa khi đang dự đoán | Giữ phản hồi ML thật để sửa đầu vào trước khi Backend kiểm tra lại: 409, không lưu kết quả cũ | backend-pytest.log, test_edit_during_real_ml_response_rejects_stale_prediction |
| Đo đọc hồ sơ | 40 GET, 4 luồng; p50 565,76 ms, p95 638,63 ms, 6,92 yêu cầu/giây, 0 lỗi | live-api-evidence.json |

Ca bấm liên tiếp được chạy sau khi đã đối chiếu SQL, tạo thêm dự đoán #5 ở phiên bản đầu vào 3. Vì vậy ảnh chụp lịch sử sau đó có ba dòng, còn log đối chiếu SQL ban đầu có hai dòng. Hồ sơ thử được giữ lại để kiểm tra; không sửa các hồ sơ Home Credit đã nhập. Ca cập nhật đồng thời tạo thêm một hồ sơ thử riêng, ID nằm trong live-api-evidence.json.

## Phạm vi kết luận

- Backend dùng cơ sở dữ liệu SQLite kiểm thử riêng. Các ca gắn `ML_INTEGRATION_URL` gọi ML thật; những ca khác có thể dùng phản hồi giả lập để kiểm tra từng chức năng.
- Kịch bản trình duyệt và live API dùng PostgreSQL của ứng dụng. Phiên SQL độc lập chỉ thực hiện SELECT trong giao dịch chỉ đọc.
- TC15 chưa kiểm tra hết khoảng thời gian từ lần kiểm tra phiên bản cuối đến khi ghi kết quả. Chưa có bằng chứng chống lặp ở Backend.
- TC16 là phép đo đọc một hồ sơ trên máy cục bộ, có tính cả thời gian tạo HTTP client. Chưa đo tải dự đoán ML hoặc tải kéo dài và chưa có SLA để đối chiếu.
- Không huấn luyện lại hoặc mở lại tập Test Home Credit thật. Các kiểm thử quy trình huấn luyện dùng dữ liệu thử nhỏ.
- Không có quyền đọc Docker Engine trong phiên làm việc này nên chưa ghi được image digest hoặc xác nhận commit của từng container. Commit cục bộ trong environment.json chỉ mô tả mã nguồn dùng để rà soát và chạy bộ kiểm thử.

## Cách chạy lại

Từ thư mục backend, với môi trường Python đã cài requirements:

```powershell
$env:ML_INTEGRATION_URL = 'http://localhost:8001'
python -m pytest -vv -ra -p no:cacheprovider --junitxml=../reports/integration-20261108/backend-junit.xml
```

Từ thư mục ml-service:

```powershell
python -m pytest -vv -ra -p no:cacheprovider --junitxml=../reports/integration-20261108/ml-junit.xml
```

Kịch bản `frontend/tests/real-stack.browser.js` là hàm Playwright nhận `page`; cần tạo thư mục đầu ra trước khi chạy. Kịch bản tạo hồ sơ có tên `E2E REAL <thời-gian>`. Lưu JSON trả về vào browser-real-stack.json rồi chạy `python backend/tests/run_live_evidence.py` từ gốc dự án. Kịch bản API cần httpx, python-dotenv, psycopg2; đọc cấu hình kết nối từ .env, không ghi token hoặc mật khẩu vào kết quả. Trước khi chạy lại nên dùng thư mục kết quả mới và cơ sở dữ liệu thử riêng để giữ nguyên bộ minh chứng này.

Báo cáo Word đã cập nhật các kết quả trên và sửa cách diễn đạt. Bộ render_docx.py đã được thử nhưng LibreOffice dừng với mã 3765269347 ở cả nhánh DOCX→PDF và DOCX→ODT. Do đó chưa kiểm tra lại được phân trang sau khi chèn ảnh; log tại viet_bao_cao/_work/render_evidence_attempt.log.
