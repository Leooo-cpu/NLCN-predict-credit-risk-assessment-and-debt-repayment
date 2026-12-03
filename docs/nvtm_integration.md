# Tích hợp có chọn lọc NVTM vào NLCN ngày 03/12/2026

NLCN bắt đầu tại `db377b8300a7a0de3ed8e8c337e4a92acbbab8fb` trên `main`, trùng `origin/main` tại thời điểm đối chiếu. Merge base với NVTM là `6e6be99c3bb5ce346fee60c2685b4bbfd933ac6a`. NLCN có commit riêng `db377b8` bổ sung browser test thực. NVTM có 10 commit sau merge base, được đọc qua `refs/nvtm/main`.

Mốc Local `nlcn-pre-nvtm-20261203` và Git bundle trong `backups/pre-nvtm-20261203` lưu điểm trước tích hợp. Bản sao cấu hình và artifact nằm cùng thư mục. Worktree ban đầu sạch. Checkout chưa có SQLite nghiệp vụ NLCN tại thời điểm kiểm tra trước thay đổi. Cấu hình gốc trỏ PostgreSQL, máy phiên này thiếu Docker CLI. Migration được chạy trên bản sao SQLite mang cấu trúc cũ và trên SQLite Local mới tạo cho nghiệm thu.

## Đối chiếu 10 commit

| Commit | Chức năng | Tệp hoặc cụm tệp | Phụ thuộc ML | Tích hợp | Điều chỉnh | Loại khỏi NLCN |
|---|---|---|---|---|---|---|
| [`3f4dfda`](https://github.com/Kaizzer0/NVTM-predict-credit-risk-assessment-and-debt-repayment/commit/3f4dfda) | Đổi mô hình, dữ liệu phụ, API huấn luyện và giao diện | Training, scoring, deploy, API, UI, kiểm thử, tài liệu | Cao | Tham khảo token nội bộ, trạng thái tác vụ và cấu trúc đường cong | Gắn vào CV LR/RF/XGB và hợp đồng sáu trường NLCN | Đổi thuật toán, artifact, báo cáo và số liệu từ NVTM |
| [`e46df54`](https://github.com/Kaizzer0/NVTM-predict-credit-risk-assessment-and-debt-repayment/commit/e46df54) | Định tuyến Local qua IPv4 | Backend config, Axios, browser test, README | Thấp | Loopback 127.0.0.1 và CORS tương ứng | Cổng NLCN và base URL riêng | URL trỏ vào tiến trình NVTM |
| [`d41c5e2`](https://github.com/Kaizzer0/NVTM-predict-credit-risk-assessment-and-debt-repayment/commit/d41c5e2) | Điều phối Local | PowerShell start/stop, helper, README | Thấp | Tiến trình và nhật ký riêng, kiểm cổng, thư viện, SQLite, trạng thái sẵn sàng | Mặc định 15173/18010/18011, thư mục NLCN, chấp nhận SQLite mới | Đường dẫn, token và SQLite NVTM |
| [`3e9c65e`](https://github.com/Kaizzer0/NVTM-predict-credit-risk-assessment-and-debt-repayment/commit/3e9c65e) | Việt hóa và cải thiện bố cục | App, Axios, form, labels, danh sách, lịch sử, Models, browser tests | Thấp, trừ trang Mô hình | Nhãn, thông báo lỗi, trình bày hồ sơ và điều hướng kết quả lưu | Đồng bộ API và chỉ số NLCN, giữ các kiểm thử đã có | Tên thuật toán và trạng thái huấn luyện riêng của NVTM |
| [`71c70d6`](https://github.com/Kaizzer0/NVTM-predict-credit-risk-assessment-and-debt-repayment/commit/71c70d6) | Viết lại hướng dẫn README | README.md | Trung bình | Cấu trúc hướng dẫn khởi động và tái lập | Dùng cấu hình, chức năng và kết quả NLCN | Thông tin triển khai và số liệu NVTM |
| [`7406c17`](https://github.com/Kaizzer0/NVTM-predict-credit-risk-assessment-and-debt-repayment/commit/7406c17) | Chọn ngưỡng F2 trên OOF đã hiệu chỉnh | Train, scoring, activate, jobs, backend credit_cases, UI và tài liệu | Cao ở pipeline và báo cáo | Sigmoid trong fold ngoài, quét 981 ngưỡng và khóa F1/F2 | Giữ Mean AP và tie-break NLCN, tính trọng số XGBoost theo từng phần fit | Ngưỡng và số liệu NVTM |
| [`2b1ddc7`](https://github.com/Kaizzer0/NVTM-predict-credit-risk-assessment-and-debt-repayment/commit/2b1ddc7) | Làm rõ phạm vi kết quả tháng 12 | README.md, ml_retraining_report.md | Cao ở số liệu | Ghi lại Test cũ và diễn giải chi phí cảnh báo | Tính lại bảng và số liệu từ artifact NLCN | Kết quả thực nghiệm NVTM |
| [`e557f58`](https://github.com/Kaizzer0/NVTM-predict-credit-risk-assessment-and-debt-repayment/commit/e557f58) | Phiên bản, Excel và huấn luyện Admin | Import Backend/Frontend, SQLite ML, registry, migration, Compose | Phần nhập độc lập, phần huấn luyện phụ thuộc pipeline | Phiên nhập có giao dịch và phân quyền, ledger SQLite, trạng thái job và khôi phục | Bootstrap từ artifact NLCN, mẫu Excel mới, đầu vào ML NLCN, giữ API registry lịch sử | Database, lịch sử, số phiên bản cố định và dữ liệu demo NVTM |
| [`7c2a021`](https://github.com/Kaizzer0/NVTM-predict-credit-risk-assessment-and-debt-repayment/commit/7c2a021) | Tài liệu API, kiến trúc, ERD và workflow | README, API, kiến trúc, ERD, sequence, workflow | Thấp | Cách mô tả luồng và triển khai | Vẽ lại theo schema và runtime NLCN | Log, số liệu và chỉ dẫn riêng của NVTM |
| [`4e75ceb`](https://github.com/Kaizzer0/NVTM-predict-credit-risk-assessment-and-debt-repayment/commit/4e75ceb) | Sửa dòng nhận diện ở chân trang | Layout.tsx | Thấp | Rà soát tên đề tài trên bố cục | Giữ dòng nhận diện Niên luận chuyên ngành KTPM | Bỏ chân trang nhận diện đề tài |

## Nghiệm thu

| Hạng mục | Kết quả thực hiện |
|---|---|
| Baseline | 27 Pytest ML đạt. Backend 34 đạt và 2 bài live bỏ qua trước tích hợp. TypeScript và Vite build đạt. |
| Pytest ML / Backend | 32 ML và 40 Backend đạt. Backend chạy với ML Service thật tại cổng 18011. Kiểm tra rò rỉ qua fit từng fold, chỉ chấm Test một lần, biên ngưỡng, concurrency, quyền truy cập, artifact sai metadata và migration. |
| Playwright với API thật | Bộ hiện có 10 kiểm tra, bộ nhập và mô hình 18 kiểm tra. Tạo, dự đoán, xem snapshot lịch sử, lỗi revision, quyền Officer và viewport từ 320 đến 1440 px. Nhập CSV/Excel, tải mẫu và lỗi, dự đoán hồ sơ vừa nhập, khôi phục bản cũ và trở lại bản mới. |
| Kiểm tra UI với fixture | 110 kiểm tra trong bộ UI audit hiện có. Kiểm tra kích thước, trạng thái rỗng/lỗi/đang tải, người dùng, bàn phím và axe. Đây là suite dùng API giả lập. |
| Huấn luyện trên giao diện | Job `home-credit-20261203T054559598056Z` thực hiện 15 fold CV, 5 fold hiệu chỉnh ngoài, và kích hoạt phiên bản 3. Trong giai đoạn refit, bản 2 vẫn phục vụ dự đoán HTTP 200 và yêu cầu huấn luyện thứ hai trả 409. |
| Phiên bản | Bản gốc `home-credit-v1-20261108` nhận số 1. Bản huấn luyện CLI `home-credit-nlcn-f2-20261203` nhận số 2. Khi khôi phục bản 1 hoặc kích hoạt lại bản 3, số đã cấp và kết quả dự đoán lưu trước đó giữ nguyên. |
| Restart Local | `stop-local.ps1` rồi `start-local.ps1` giữ bản 3 tại ngưỡng 0,066. Snapshot trước/sau giống hệt đối với 3 hồ sơ nghiệm thu, 4 dự đoán, 2 migration, 3 bản triển khai và 1 tác vụ. SQLite integrity và foreign key đều đạt. |
| Docker/PostgreSQL | Có cập nhật Compose và kiểm tra cấu hình tĩnh. Máy hiện tại thiếu Docker CLI nên chưa chạy container hoặc migration PostgreSQL. |
| Chạy đồng thời với NVTM | NLCN bind ba cổng riêng và có DB, artifact, token và file PID riêng. NVTM đã dừng các cổng 5173/8000/8001 trong phiên này, nên chưa chạy nghiệm thu đồng thời hai stack. |

Ảnh Playwright, snapshot và bản sao SQLite nghiệm thu được lưu trong `reports/nlcn-browser`. Lần thử Excel dùng tệp giả lập với một dòng hợp lệ, một dòng thiếu và hai dòng trùng. Job, ứng viên CLI và kết quả thực nghiệm dùng duy nhất dataset Home Credit gốc. Xem [báo cáo huấn luyện](ml_retraining_report.md) và [hướng dẫn chạy](../README.md).

## Danh mục tệp Git của nguồn

Danh sách dưới đây xuất từ `git log --reverse --name-status 6e6be99..refs/nvtm/main`. Các mục là thay đổi trong từng commit nguồn.


#### `3f4dfda` · refactor(ml): replace LR RF XGB with DT SVM ANN and retrain pipeline

- `M .env.example`
- `M README.md`
- `M backend/app/config.py`
- `M backend/app/routers/models.py`
- `M backend/app/services/ml_client.py`
- `M backend/tests/test_credit_cases.py`
- `M backend/tests/test_home_credit.py`
- `M docker-compose.home-credit.yml`
- `M docker-compose.yml`
- `M docs/api.md`
- `M docs/architecture.md`
- `M docs/home_credit_customer_flow.md`
- `M docs/home_credit_preparation.md`
- `M docs/home_credit_release.md`
- `M docs/home_credit_training_cv.md`
- `A docs/ml_retraining_report.md`
- `M frontend/src/components/CasePredictionCard.tsx`
- `M frontend/src/creditTypes.ts`
- `M frontend/src/pages/HomeCreditPage.tsx`
- `M frontend/src/pages/ModelsPage.tsx`
- `M frontend/src/types.ts`
- `A frontend/tests/ml-live.browser.js`
- `M frontend/tests/ui-audit.browser.js`
- `M ml-service/app/config.py`
- `M ml-service/app/home_credit_features.py`
- `M ml-service/app/main.py`
- `M ml-service/app/scoring.py`
- `A ml-service/app/training_jobs.py`
- `M ml-service/requirements.txt`
- `A ml-service/tests/conftest.py`
- `M ml-service/tests/test_final_model.py`
- `M ml-service/tests/test_home_credit.py`
- `A ml-service/tests/test_training_api.py`
- `M ml-service/tests/test_training_cv.py`
- `M ml-service/training/activate.py`
- `M ml-service/training/train.py`

#### `e46df54` · fix: route local model requests over IPv4

- `M README.md`
- `M backend/app/config.py`
- `M frontend/src/api/client.ts`
- `M frontend/tests/ml-live.browser.js`
- `M frontend/tests/ui-audit.browser.js`

#### `d41c5e2` · feat(local): add NVTM startup and shutdown scripts

- `M README.md`
- `A scripts/local-runtime.ps1`
- `A start-local.ps1`
- `A stop-local.ps1`

#### `3e9c65e` · feat(ui): localize credit workflows and improve readability

- `M frontend/src/App.tsx`
- `M frontend/src/api/client.ts`
- `M frontend/src/components/CasePredictionCard.tsx`
- `M frontend/src/components/CreditCaseForm.tsx`
- `M frontend/src/components/Pager.tsx`
- `M frontend/src/components/SidebarContent.tsx`
- `M frontend/src/hooks/useCreditCaseForm.ts`
- `M frontend/src/index.css`
- `M frontend/src/pages/CreditCaseDetailPage.tsx`
- `M frontend/src/pages/CreditCaseHistoryPage.tsx`
- `M frontend/src/pages/CreditCaseListPage.tsx`
- `M frontend/src/pages/CreditDashboardPage.tsx`
- `M frontend/src/pages/LoginPage.tsx`
- `M frontend/src/pages/ModelsPage.tsx`
- `M frontend/src/pages/UsersPage.tsx`
- `M frontend/src/utils/creditLabels.ts`
- `M frontend/src/utils/format.ts`
- `M frontend/tests/ml-live.browser.js`
- `M frontend/tests/ui-audit.browser.js`

#### `71c70d6` · Update Readme file

- `M README.md`

#### `7406c17` · feat(ml): optimize classification threshold using F2-score

- `M README.md`
- `M backend/app/routers/credit_cases.py`
- `M backend/tests/test_credit_cases.py`
- `M docs/api.md`
- `M docs/architecture.md`
- `M docs/bao-cao-nien-luan.md`
- `M docs/home_credit_customer_flow.md`
- `M docs/ml_retraining_report.md`
- `M docs/sequence.md`
- `M frontend/src/components/CasePredictionCard.tsx`
- `M frontend/src/pages/CreditCaseDetailPage.tsx`
- `M frontend/src/pages/CreditCaseHistoryPage.tsx`
- `M frontend/src/pages/ModelsPage.tsx`
- `M frontend/src/types.ts`
- `M frontend/src/utils/creditLabels.ts`
- `M frontend/tests/ml-live.browser.js`
- `M ml-service/app/scoring.py`
- `M ml-service/app/training_jobs.py`
- `M ml-service/tests/test_final_model.py`
- `M ml-service/tests/test_training_cv.py`
- `M ml-service/training/activate.py`
- `M ml-service/training/train.py`

#### `2b1ddc7` · docs: clarify December Home Credit threshold results

- `M README.md`
- `M docs/ml_retraining_report.md`

#### `e557f58` · feat(nvtm): add model versions, Excel import and admin training

- `M .env.example`
- `M backend/app/database.py`
- `M backend/app/main.py`
- `M backend/app/migrations.py`
- `M backend/app/models/__init__.py`
- `M backend/app/models/credit_case.py`
- `A backend/app/models/credit_case_import.py`
- `M backend/app/models/model_registry.py`
- `A backend/app/routers/credit_case_imports.py`
- `M backend/app/routers/credit_cases.py`
- `M backend/app/routers/models.py`
- `M backend/app/schemas/credit_case.py`
- `M backend/app/schemas/model_registry.py`
- `A backend/app/services/credit_case_files.py`
- `A backend/app/services/credit_case_import.py`
- `M backend/app/services/ml_client.py`
- `A backend/app/services/model_registry.py`
- `A backend/app/templates/mau-nhap-ho-so.xlsx`
- `A backend/tests/test_credit_case_imports.py`
- `M backend/tests/test_credit_cases.py`
- `M backend/tests/test_home_credit.py`
- `M backend/tests/test_two_roles.py`
- `M docker-compose.home-credit.yml`
- `M docker-compose.yml`
- `M frontend/src/components/CasePredictionCard.tsx`
- `A frontend/src/components/CreditCaseImportDialog.tsx`
- `A frontend/src/components/TrainingPanel.tsx`
- `M frontend/src/creditTypes.ts`
- `M frontend/src/pages/CreditAssessmentPage.tsx`
- `M frontend/src/pages/CreditCaseDetailPage.tsx`
- `M frontend/src/pages/CreditCaseHistoryPage.tsx`
- `M frontend/src/pages/CreditCaseListPage.tsx`
- `M frontend/src/pages/CreditDashboardPage.tsx`
- `M frontend/src/pages/ModelsPage.tsx`
- `M frontend/src/types.ts`
- `M frontend/src/utils/creditLabels.ts`
- `M frontend/tests/ml-live.browser.js`
- `M frontend/tests/ui-audit.browser.js`
- `A ml-service/app/deployments.py`
- `M ml-service/app/main.py`
- `M ml-service/app/scoring.py`
- `M ml-service/app/training_jobs.py`
- `M ml-service/tests/test_final_model.py`
- `M ml-service/tests/test_training_api.py`
- `M ml-service/training/activate.py`
- `M start-local.ps1`

#### `7c2a021` · docs(nvtm): document import, deployment and local verification

- `M README.md`
- `M docs/api.md`
- `M docs/architecture.md`
- `M docs/erd.md`
- `M docs/home_credit_customer_flow.md`
- `M docs/sequence.md`

#### `4e75ceb` · fix title

- `M frontend/src/components/Layout.tsx`
