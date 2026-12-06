# Mô tả API

## Giải thích SHAP

`POST /predict` trả thêm `explanation`: trạng thái, xác suất tham chiếu, nguồn và cỡ mẫu, cùng đóng góp có dấu cho sáu trường gốc. [SHAP Exact](https://shap.readthedocs.io/en/stable/generated/shap.ExactExplainer.html) tính trên xác suất lớp TARGET=1 của toàn bộ pipeline, bao gồm sigmoid nếu artifact có hiệu chỉnh. Việc che từng trường gốc giữ nhóm cột one-hot của trường nhất quán. Tổng đóng góp cộng xác suất tham chiếu bằng xác suất đã dự đoán trong sai số số học. Ước lượng phụ thuộc tập tham chiếu và cách che độc lập, không xác lập quan hệ nhân quả.

Backend lưu `explanation` trong `response_json` cùng snapshot đầu vào, ngưỡng và phiên bản mô hình. Kết quả cũ giữ nguyên. Trạng thái `unavailable` cho biết thiếu tham chiếu hoặc không thể tính trong lượt dự đoán. Phản hồi `shap_explanation` cũ vẫn có dạng danh sách để tương thích.

## Mô phỏng phương án vay

`POST /api/credit-cases/{case_id}/predictions/{prediction_id}/simulation` nhận `AMT_CREDIT`, `AMT_ANNUITY` (có thể null) và `NAME_CONTRACT_TYPE`. Backend xác nhận kết quả thuộc hồ sơ và lấy dữ liệu gốc từ snapshot. ML Service chấm hai đầu vào bằng cùng pipeline và ngưỡng, trả xác suất trước/sau, chênh lệch và thông tin mô hình. Nếu thiếu artifact phiên bản gốc, cả hai được chấm bằng phiên bản hiện hành và `fallback_used=true`. Hai API đều yêu cầu xác thực tương ứng. Không ghi mô phỏng vào hồ sơ hoặc lịch sử.

## Đánh giá hàng loạt

- `POST /api/credit-batches/preview` đếm hồ sơ trong một phạm vi: `{mode:"cases",case_ids:[...]}`, `{mode:"filter",q,predicted}` hoặc `{mode:"import",import_id}`.
- `POST /api/credit-batches` nhận `selection`, `expected_total` và UUID `request_key`. Gửi lại cùng nội dung và UUID trả cùng tác vụ. Backend chụp snapshot của các hồ sơ khi tạo tác vụ và khóa phiên bản, checksum, ngưỡng F2.
- `GET /api/credit-batches`, `GET /api/credit-batches/{id}` trả lịch sử hoặc chi tiết hồ sơ lỗi theo trang. Cán bộ xem tác vụ của mình, quản trị viên xem toàn bộ.
- `GET /api/credit-batches/imports` liệt kê các lần nhập có hồ sơ liên kết. `POST /api/credit-batches/{id}/retry` nhận `expected_total`, `request_key` và tạo tác vụ mới cho các hồ sơ lỗi bằng đầu vào và mô hình hiện hành.
- `POST /predict/batch` là API nội bộ có token. Worker gửi mỗi lần tối đa tám hồ sơ. ML Service từ chối dùng phiên bản hay ngưỡng khác khi artifact đã khóa không hợp lệ. Hồ sơ sửa giữa lúc xử lý được báo lỗi để chạy lại. Các hồ sơ thành công được lưu vào lịch sử dự đoán.

## Xuất báo cáo

- `GET /api/credit-reports/predictions/{prediction_id}/pdf` xuất kết quả đã lưu theo mã dự đoán. Có biểu đồ nếu lượt dự đoán lưu lời giải thích SHAP trên thang xác suất.
- `POST /api/credit-reports/excel` nhận một phạm vi gồm `{mode:"predictions",prediction_ids:[...]}`, `{mode:"filter",q}`, `{mode:"case",case_id}` hoặc `{mode:"batch",batch_id}`. Tác vụ chỉ xuất các kết quả thành công mà người dùng có quyền xem. Tệp dùng ngày giờ Việt Nam, xác suất dạng số và cột văn bản dưới dạng chuỗi Excel.
- Cả hai endpoint yêu cầu ADMIN hoặc OFFICER, ghi audit khi tạo tệp thành công và sử dụng snapshot đã lưu. PDF dùng ReportLab, Excel dùng [XlsxWriter ở chế độ bộ nhớ giới hạn](https://xlsxwriter.readthedocs.io/working_with_memory.html).

## Giám sát dữ liệu

- `GET /api/data-drift` trả phiên bản đang phục vụ, mức PSI, cỡ mẫu tối thiểu, lịch và kết quả gần nhất cho phiên bản đó.
- `POST /api/data-drift/runs` nhận `window_days` từ 1 đến 365 và lưu kết quả của một lượt kiểm tra. `GET /api/data-drift/runs?alerts_only=&page=&page_size=` tra cứu lịch sử. `GET /api/data-drift/runs/{id}` lấy kết quả đã lưu, gồm phân phối mỗi đặc trưng nếu có tham chiếu.
- `PUT /api/data-drift/schedule` nhận `window_days` và `interval_hours` từ 1 đến 720 hoặc null để tắt lịch. Các API tại `/api/data-drift` chỉ cấp cho ADMIN. ML Service trả tham chiếu phiên bản đang phục vụ tại `GET /model/drift-reference`, có xác thực bằng token nội bộ.
- `POST /api/credit-cases` và `POST /api/credit-cases/imports/preview` nhận thêm `data_origin` với các giá trị `real`, `dataset`, `sample` và `unverified` (mặc định). Nguồn được lưu theo hồ sơ và không thuộc đầu vào của mô hình.

## Luồng khách hàng hiện tại

Giao diện chính dùng `/api/credit-cases`: danh sách/chi tiết hồ sơ Home Credit, cập nhật
đầu vào theo revision, dự đoán và lưu snapshot/lịch sử theo hồ sơ. Dataset 307511 dòng
đã thay demo mô phỏng sau backup. Xem [API và cách dùng hiện tại](home_credit_customer_flow.md).
Các API customer/loan legacy bên dưới giữ để tương thích, không được giao diện chính sử dụng.

- Backend `http://127.0.0.1:18010`
- Swagger `http://127.0.0.1:18010/docs`

Tất cả API trừ `/api/auth/register`, `/api/auth/login`, `/health` yêu cầu header:

`Authorization: Bearer <token>`

## Auth

- `POST /api/auth/register` — đăng ký OFFICER
- `POST /api/auth/login` — `{email, password}` → `{access_token, user}`
- `GET /api/auth/me`

## Customers

- `POST /api/customers`
- `GET /api/customers?q=&credit_history=&page=&page_size=`
- `GET /api/customers/{customer_id}`
- `PUT /api/customers/{customer_id}`

## Loan applications

- `POST /api/loan-applications`
- `GET /api/loan-applications`
- `GET /api/loan-applications/{id}`
- `PUT /api/loan-applications/{id}`
- `POST /api/loan-applications/import` (multipart CSV)
- `POST /api/loan-applications/{id}/score` — hồ sơ schema cũ trả 422 HOME_CREDIT_INPUT_REQUIRED; không tự chế giá trị để chấm bằng Home Credit.
- `GET /api/loan-applications/{id}/predictions`
- `GET /api/loan-applications/predictions/all?q=&risk_level=&page=&page_size=` (Lấy lịch sử dự đoán toàn hệ thống)

## Dashboard & models

- `GET /api/dashboard/summary`
- `GET /api/models/current` — metadata bản đang phục vụ, số triển khai, CV và kết quả Test đối chiếu.
- `GET /api/models` — registry lịch sử trong database Backend.
- `GET /health`

## Users (ADMIN)

- `GET /api/users`
- `POST /api/users`
- `PUT /api/users/{id}`

## Mã lỗi

400 validation nghiệp vụ · 401 chưa đăng nhập · 403 sai vai trò · 404 không tìm thấy · 422 Pydantic · 500 lỗi hệ thống/ML.

## ML Service (chỉ Backend gọi)

- `POST http://127.0.0.1:18011/predict`
- `GET /health`
- `GET /model/info`
- `GET /model/input-schema` — định nghĩa kiểu/đơn vị/nullability dùng chung cho giao diện.
- `GET /model/sample` — một dòng Training chỉ có đặc trưng và xác nhận đơn vị, không có TARGET/ID.

## Home Credit (luồng mới)

- `GET /api/home-credit/input-schema`, `GET /api/home-credit/sample`: mọi vai trò đã đăng nhập.
- `POST /api/home-credit/predict`: ADMIN/OFFICER; backend chuyển nguyên hợp đồng đến ML,
  giữ lỗi 422 từng trường, không chuyển hồ sơ mô phỏng hoặc lưu vào cột kết quả lịch sử cũ.

Yêu cầu mẫu đã chạy, không chứa TARGET/SK_ID_CURR:

```json
{
  "AMT_CREDIT": 227520.0,
  "AMT_ANNUITY": 13189.5,
  "DAYS_BIRTH": -12298,
  "DAYS_EMPLOYED": -946,
  "NAME_CONTRACT_TYPE": "Cash loans",
  "OCCUPATION_TYPE": "Laborers",
  "amount_unit": "HOME_CREDIT_SOURCE"
}
```

Mọi khóa bắt buộc có mặt. AMT_ANNUITY/DAYS_EMPLOYED/OCCUPATION_TYPE có thể `null` rõ ràng;
các trường còn lại không được null. Mã 365243 được Pipeline xử lý thiếu. Tiền giữ thang
Home Credit, không mặc định VND, không suy kỳ thu nhập. Cột thừa, nhãn, ID, sai kiểu,
số tiền không dương và ngày dương không hợp lệ đều bị từ chối.

Phản hồi: `payment_difficulty_probability`, `other_outcome_probability`, lớp tại
`classification_threshold` đọc từ metadata, `data_source`, `model_version`, `deployment_number`, `imputed_features` và
điểm hồ sơ minh họa. Không gọi `1-p` là khả năng trả nợ đầy đủ. `risk_level=NOT_VALIDATED`
và `risk_bands_validated=false`; không dùng ngưỡng synthetic 0,20/0,45. SHAP chưa triển
khai cho hợp đồng mới nên trả danh sách rỗng kèm giải thích, không dùng heuristic giả.



## Phiên bản và huấn luyện

| Endpoint | Vai trò | Kết quả |
|---|---|---|
| `GET /api/models/deployments` | Admin, Officer | Lịch sử cấp số, bản đang phục vụ và trạng thái artifact. |
| `GET /api/models/curves` | Admin, Officer | Điểm PR, ROC và ngưỡng của mã artifact trả về. Bản gốc có thể thiếu dữ liệu đường cong. |
| `GET /api/models/training?page=1` | Admin | Trạng thái dataset, tác vụ gần nhất và lịch sử phân trang. |
| `POST /api/models/training` | Admin | `202` khi nhận yêu cầu, `409` khi dataset chưa sẵn sàng hoặc đang có tác vụ. Backend lấy người thực hiện từ JWT. |
| `POST /api/models/training/activate/{version}` | Admin | Xác minh và kích hoạt lại bản đã lưu. `404` nếu thiếu artifact, `422` khi xác minh thất bại, `409` khi đang huấn luyện. |

ML Service cung cấp các endpoint nội bộ tương ứng `/model/deployments`, `/model/curves`, `/training` và `/training/activate/{version}`. Các yêu cầu `/training` cần header nội bộ `X-ML-Training-Token` do Backend chuyển từ cấu hình. Frontend dùng JWT.

## Nhập hồ sơ từ Excel

Admin và Officer có quyền dùng các endpoint dưới tiền tố `/api/credit-cases/imports`.

| Endpoint | Hợp đồng |
|---|---|
| `GET /template` | Tải XLSX mẫu tiếng Việt. |
| `POST /preview` | Multipart gồm `file` và `confirm_source_unit=true`. Tối đa 5 MB, 5.000 dòng, XLSX hoặc CSV UTF-8. Trả mã phiên, số dòng hợp lệ, các dòng xem trước và lỗi. |
| `POST /{id}/commit` | Nhập tối đa 200 dòng hợp lệ chưa xử lý. Gọi tiếp cho đến khi `complete=true`. Kết quả gồm `processed`, `imported` và `first_case_id` nếu có. |
| `GET /{id}/errors` | Tải CSV UTF-8 chứa lỗi dòng/cột. |

Phiên thuộc về người tạo và hết hạn sau 24 giờ. ML Service dùng `POST /validate/batch` để áp dụng cùng schema dự đoán cho tối đa 100 dòng mỗi yêu cầu. Hồ sơ nhập chưa có nhãn, có thể được dự đoán bằng `POST /api/credit-cases/{id}/score` với `expected_revision`. Kết quả lớp 1 nếu xác suất lớn hơn hoặc bằng ngưỡng của artifact, lớp 0 trong trường hợp còn lại.
