# Sơ đồ thực thể liên kết (ERD)

```mermaid
erDiagram
  users ||--o{ customers : creates
  users ||--o{ loan_applications : creates
  users ||--o{ model_predictions : runs
  users ||--o{ audit_logs : writes
  customers ||--o{ loan_applications : has
  loan_applications ||--o{ model_predictions : scored_as
  model_registry ||--o{ model_predictions : produced_by

  users {
    int id PK
    string email
    string full_name
    string hashed_password
    string role
    bool is_active
    datetime created_at
    datetime updated_at
  }
  customers {
    int id PK
    string full_name
    int age
    numeric monthly_income
    string credit_history
    int created_by FK
  }
  loan_applications {
    int id PK
    int customer_id FK
    numeric requested_amount
    numeric dti
    string status
  }
  model_predictions {
    int id PK
    int loan_application_id FK
    numeric default_probability
    numeric credit_score
    string risk_level
    json explanation_json
  }
  model_registry {
    int id PK
    string version
    string status
    json metrics_json
  }
  audit_logs {
    int id PK
    int user_id FK
    string action
    json details_json
  }
```

Index: `loan_applications(customer_id, status, created_at)`, `model_predictions(risk_level, created_at)`, `customers(created_at)`.

## Hồ sơ Home Credit và nhập Excel

```mermaid
erDiagram
  users ||--o{ credit_case_imports : prepares
  users o|--o{ credit_predictions : requests
  credit_cases ||--o{ credit_predictions : stores
  credit_cases {
    int id PK
    int source_application_id UK
    string external_code "Duy nhất không phân biệt hoa thường nếu có"
    string import_fingerprint UK
    string display_name
    json inputs_json
    int input_revision
    int reference_target "Nhãn gốc nếu có"
  }
  credit_case_imports {
    string id PK
    int created_by FK
    datetime expires_at
    json rows_json
    json errors_json
    int processed
    int imported
  }
  credit_predictions {
    int id PK
    int case_id FK
    int input_revision
    json inputs_snapshot
    string model_version
    numeric payment_difficulty_probability
    numeric classification_threshold
    bool predicted_payment_difficulty
    json response_json "Có số phiên bản triển khai khi phục vụ từ ledger"
  }
```

`schema_migrations` ghi migration `20261203_credit_case_excel_import`. Migration thêm cột nullable và hai chỉ mục duy nhất cho mã/dấu vân tay, tạo bảng phiên nhập và giữ toàn bộ ID và kết quả đã lưu.

## SQLite của ML Service

```mermaid
erDiagram
  deployments ||--o| serving : selected
  deployments {
    int number PK
    string version UK
    string algorithm
    numeric threshold
    string checksum
  }
  serving {
    int id PK
    string version FK
  }
  jobs {
    string version PK
    int requested_by "ID do Backend gửi"
    string status
    string phase
    string requester_name
    json results_json
    int deployment_number "Có giá trị khi kích hoạt thành công"
  }
```

`deployments` và `serving` cùng ở `deployment_state.sqlite3`. `jobs` ở `training_jobs.sqlite3`, liên hệ theo mã artifact ở cấp ứng dụng.

## Đánh giá hàng loạt

`credit_batches` lưu khóa yêu cầu theo người dùng, khóa mô hình/ngưỡng, lease và số đếm. `credit_batch_items` khóa theo tác vụ và hồ sơ, lưu revision, snapshot, trạng thái, lỗi và ID kết quả nếu thành công. Một lượt chạy lại liên kết tác vụ gốc. Migration `20261206_credit_batch` tạo bảng mới và bổ sung `credit_cases.import_id`, `imported_by` cho các phiên nhập sau nâng cấp.

## Giám sát dữ liệu

Migration `20261206_model_data_drift` bổ sung `data_origin` vào bảng hồ sơ và phiên nhập, cùng chỉ mục theo nguồn khai báo và thời điểm tạo hồ sơ. `data_drift_runs` lưu kết quả, cửa sổ dữ liệu, nguồn, trạng thái và phiên bản mô hình. `data_drift_schedule` lưu tần suất và mốc thực hiện tiếp theo của hệ thống.
