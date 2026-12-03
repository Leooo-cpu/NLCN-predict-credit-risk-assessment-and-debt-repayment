# Kiến trúc hệ thống NLCN

```mermaid
flowchart LR
  UI["Frontend React/Vite"] -->|"JWT · nhập hồ sơ · dự đoán · quản trị"| API["Backend FastAPI"]
  API -->|"Hồ sơ, phiên nhập và kết quả"| DB[("SQLite Local / PostgreSQL")]
  API -->|"Validate, predict, lệnh Admin kèm token"| ML["ML Service"]
  ML -->|"Nạp phiên bản đang phục vụ"| Artifacts[("Artifact Home Credit")]
  ML --> Deploy[("deployment_state.sqlite3")]
  ML --> Jobs[("training_jobs.sqlite3")]
  ML -->|"Tác vụ Python riêng"| Worker["Huấn luyện LR, RF, XGBoost"]
  Worker -->|"Chỉ đọc CSV có nhãn"| Dataset[("Home Credit gốc")]
  Worker -->|"Pipeline, khóa và số liệu"| Artifacts
  Worker -->|"Cập nhật từng fold"| Jobs
  Worker -->|"Xác minh rồi kích hoạt"| Deploy
```

Frontend gửi tất cả yêu cầu đến Backend. Cả Admin và Officer có thể nhập hồ sơ và lưu dự đoán. Backend xác thực JWT và chỉ chuyển thao tác quản trị mô hình của Admin đến ML Service qua token liên dịch vụ. NLCN Local dùng ba cổng IPv4 riêng, một SQLite nghiệp vụ và một thư mục artifact riêng theo checkout.

`deployment_state.sqlite3` lưu con trỏ phục vụ cùng số phiên bản trong một giao dịch SQLite. `active_model.json` cung cấp bản phát hành gốc nếu ledger chưa có. Registry lịch sử trong Backend vẫn được giữ cho các endpoint cũ. Bảng và trạng thái NLCN mới nằm trong thư mục artifact, cùng với lịch sử huấn luyện SQLite, nên chúng còn sau khi khởi động lại.

Trong thời gian tiến trình riêng huấn luyện, ML Service tiếp tục chấm bằng pipeline đã nạp. Nạp artifact thành công rồi mới đổi con trỏ, sau đó worker phục vụ đọc phiên bản mới ở yêu cầu tiếp theo. Mỗi dự đoán sử dụng cùng một bộ pipeline và metadata khi tính xác suất, lớp và ngưỡng. Backend lưu mã phiên bản, số triển khai trong JSON phản hồi, mã kết quả và snapshot đầu vào. Điểm `850 - 550 * p` là điểm minh họa.

[API](api.md) · [ERD](erd.md) · [Trình tự](sequence.md) · [Thực nghiệm](ml_retraining_report.md)
