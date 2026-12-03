# Sơ đồ trình tự NLCN

## Nhập hồ sơ và đánh giá từng hồ sơ

```mermaid
sequenceDiagram
  actor Officer as Admin hoặc Officer
  participant UI as Khách hàng
  participant API as Backend
  participant DB as CSDL nghiệp vụ
  participant ML as ML Service
  Officer->>UI: Chọn XLSX hoặc CSV, xác nhận đơn vị
  UI->>API: POST /api/credit-cases/imports/preview
  API->>DB: Kiểm tra mã và dấu vân tay trùng
  API->>ML: POST /validate/batch
  API->>DB: Lưu phiên xác thực có thời hạn
  API-->>UI: Dòng hợp lệ và lỗi theo dòng/cột
  Officer->>UI: Xác nhận nhập dòng hợp lệ
  loop Mỗi lô tối đa 200 hồ sơ
    UI->>API: POST /api/credit-cases/imports/{id}/commit
    API->>DB: Khóa phiên, lưu dòng hợp lệ và cập nhật con trỏ
    API-->>UI: Kết quả và tiến độ
  end
  Officer->>UI: Mở một hồ sơ và bấm dự đoán
  UI->>API: POST /api/credit-cases/{id}/score
  API->>ML: POST /predict với sáu đặc trưng
  ML-->>API: Xác suất, lớp, ngưỡng, mã và số phiên bản
  API->>DB: Kiểm tra revision và lưu snapshot
  API-->>UI: Mã dự đoán đã lưu
```

## Huấn luyện và đổi phiên bản

```mermaid
sequenceDiagram
  actor Admin
  participant UI as Trang Mô hình
  participant API as Backend
  participant ML as ML Service
  participant Worker as Tiến trình huấn luyện
  participant State as SQLite quản lý mô hình
  Admin->>UI: Xác nhận Bắt đầu huấn luyện
  UI->>API: POST /api/models/training
  API->>ML: POST /training với token nội bộ và người yêu cầu
  ML->>State: Đăng ký một tác vụ chờ
  ML->>Worker: Khởi chạy tác vụ
  ML-->>UI: Trả 202 qua Backend
  Worker->>Worker: CV, hiệu chỉnh OOF, khóa, refit, đánh giá Test
  Worker->>State: Lưu tiến độ và kết quả
  UI->>API: GET /api/models/training
  API-->>UI: Giai đoạn và số fold thực tế
  opt Xác minh artifact thành công
    Worker->>State: Cấp số và đặt mô hình hoạt động
  end
  Admin->>UI: Xác nhận khôi phục bản đã triển khai
  UI->>API: POST /api/models/training/activate/{version}
  API->>ML: Xác minh và đặt lại phiên bản
  ML->>State: Cập nhật con trỏ, giữ số đã cấp
```

Nếu huấn luyện hoặc xác minh thất bại, con trỏ đang phục vụ tiếp tục trỏ về artifact trước đó.
