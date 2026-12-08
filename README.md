# Hệ thống hỗ trợ đánh giá rủi ro tín dụng và dự đoán khả năng trả nợ bằng máy học

**Đề tài Niên luận Kỹ thuật phần mềm**  
Hệ thống **hỗ trợ** cán bộ tín dụng ước lượng rủi ro gặp khó khăn thanh toán theo Home Credit bằng Machine Learning, **không** thay thế quyết định cấp tín dụng thực tế và **không** kết nối ngân hàng thật. Hồ sơ và giải thích SHAP mô phỏng cũ được giữ để xem lịch sử.

> **Cảnh báo bắt buộc:** Kết quả chỉ mang tính hỗ trợ đánh giá rủi ro, không thay thế quyết định cấp tín dụng thực tế.  
> **Nguồn dữ liệu.** Các mô hình được huấn luyện trên Home Credit Default Risk. Báo cáo [thực nghiệm NLCN](docs/ml_retraining_report.md) ghi rõ tập Test đã tái sử dụng.

## Kiến trúc và chức năng

Frontend React/Vite gọi Backend FastAPI qua JWT. Backend phân quyền, quản lý hồ sơ và lưu lịch sử trên SQLite hoặc PostgreSQL. ML Service phục vụ pipeline Joblib, quản lý phiên bản và lịch sử huấn luyện. Xem [kiến trúc](docs/architecture.md), [ERD](docs/erd.md), [trình tự](docs/sequence.md) và [API](docs/api.md).

| Trang | Chức năng |
|---|---|
| Đăng nhập và Tổng quan | Xác thực và theo dõi số hồ sơ, hồ sơ đã đánh giá và lượt dự đoán. |
| Khách hàng | Tìm hồ sơ theo tên hoặc mã, thêm hồ sơ và nhập Excel/CSV. |
| Hồ sơ và dự đoán | Xem hồ sơ, sửa đầu vào theo phiên bản và xem lại kết quả đã lưu. |
| Đánh giá rủi ro | Kiểm tra sáu trường Home Credit, dự đoán và lưu kết quả gắn với hồ sơ. |
| Lịch sử dự đoán | Tra cứu kết quả cũ, ngưỡng, phiên bản mô hình và mã từng kết quả. |
| Mô hình | Xem so sánh Logistic Regression, Random Forest, XGBoost, biểu đồ và ngưỡng. Admin có thể huấn luyện và khôi phục. |
| Người dùng | Admin quản lý tài khoản cán bộ tín dụng. |

## Tài khoản demo

Hệ thống chỉ có hai vai trò hoạt động: `ADMIN` và `OFFICER`. Khách hàng là hồ sơ nghiệp vụ, không cần tài khoản đăng nhập. Tài khoản Viewer cũ đã ngừng sử dụng; chi tiết migration và kiểm tra tại [docs/two_roles.md](docs/two_roles.md).

Trang đăng nhập có nút điền nhanh cho hai tài khoản Admin và Officer `.com` dưới đây. Nút chỉ điền thông tin; bấm **Đăng nhập** để xác thực. Nếu mật khẩu đã được đổi, nhập mật khẩu hiện tại.

Backend tạo tài khoản khi chưa có. Với tài khoản demo cũ dùng đuôi `.local`, bước seed chỉ đổi email sang `.com`, giữ ID, vai trò và mật khẩu đã băm. Nếu cả hai địa chỉ cùng tồn tại, dùng `.com` và giữ nguyên cả hai; nếu tài khoản được chọn sai vai trò, seed báo xung đột để kiểm tra. Không cần xóa database hay Docker volume. `ADMIN_EMAIL` vẫn hỗ trợ địa chỉ quản trị tùy chỉnh; cấu hình mặc định dùng `admin@credit-risk.com`.

| Vai trò | Email | Mật khẩu | Quyền hạn |
|---|---|---|---|
| **ADMIN** | `admin@credit-risk.com` | `Admin@123456` | Quản trị người dùng, mô hình, toàn bộ dữ liệu |
| **OFFICER** | `officer@credit-risk.com` | `Officer@123456` | Quản lý khách hàng, tạo hồ sơ vay, chạy đánh giá ML |


## Chạy Local trên Windows

### Cài đặt và cập nhật bằng một lệnh

Clone repository một lần. Tại thư mục gốc, chạy `./update-project.ps1` (trên Windows cũng có thể dùng `.\update-project.ps1`). Script kiểm tra Git, thư viện, dataset, mô hình, database và trạng thái dịch vụ. Khi ở `main` sạch và có bản mới ở `origin/main`, cập nhật theo fast-forward. Với nhánh tính năng hoặc thay đổi chưa commit, dùng mã nguồn đang có trong checkout.

```powershell
.\update-project.ps1
.\update-project.ps1 -Mode Local -NoBrowser
.\update-project.ps1 -Mode Docker
.\update-project.ps1 -TrainModel
.\update-project.ps1 -SkipUpdate -CheckOnly
```

Local cần Python 3.11+, Node.js 20+, npm và Git. Script dùng lại `.venv` hoặc `ml-service/.venv`; nếu chưa có sẽ tạo `.venv`. Có thể chỉ định môi trường sẵn có bằng `-Python`. Chế độ tự động ưu tiên Local đang chạy và nhận ra stack Docker đang chạy trong cùng dự án Compose. Docker cần Docker Desktop và Compose v2.

Nếu môi trường ảo nằm trong thư mục ML Service, chạy từ thư mục gốc với `.\start-local.ps1 -Python ".\ml-service\.venv\Scripts\python.exe"`. Cả hai script hiểu đường dẫn tương đối theo vị trí PowerShell khi gọi lệnh, hoặc nhận đường dẫn tuyệt đối. Khi startup lỗi, xem tệp `*.err.log` của dịch vụ tương ứng trong `reports/nlcn-local-runtime`.

Mỗi thành viên tự tải `application_train.csv` và `HomeCredit_columns_description.csv` từ [Kaggle Home Credit Default Risk](https://www.kaggle.com/competitions/home-credit-default-risk/data), đặt trong thư mục `home-credit-default-risk` ngang cấp repo hoặc đặt `HOME_CREDIT_DATA_DIR` đến thư mục riêng. Nếu đã có artifact hợp lệ, script vẫn khởi chạy dự đoán khi thiếu dataset. Lần đầu, dùng `-TrainModel` với dataset hợp lệ hoặc CLI bên dưới để huấn luyện và xác minh một phiên bản mới.

Local dùng database đã cấu hình tại `DATABASE_URL` của tiến trình hoặc `backend/.env`. Artifact Local ở `ml-service/artifacts` hoặc `ARTIFACT_DIR`. Docker dùng volume hiện có của cùng dự án Compose. Bản sao trước migration phân quyền nằm trong `reports/nlcn-updater/backups`. Khi PostgreSQL cần sao lưu, `pg_dump` phải có sẵn và tài khoản kết nối phải có quyền đọc dữ liệu.

Nếu script báo cổng bận, kiểm tra tiến trình đang dùng cổng. Dùng `.\stop-local.ps1` để dừng các tiến trình do NLCN quản lý. Nếu kết nối database lỗi, kiểm tra thông tin kết nối và trạng thái server. Nếu thiếu mô hình, xem phần CLI huấn luyện. Xem log Local trong `reports/nlcn-local-runtime` hoặc `docker compose logs` khi chạy Docker.

### Chạy từng bước

Từ thư mục gốc repository, chuẩn bị Python 3.11 trở lên và Node.js 20 trở lên. Tạo môi trường dùng chung nếu máy chưa có các thư viện. Script ưu tiên `.venv` ở gốc, sau đó tìm `ml-service/.venv`. Có thể chỉ định `-Python` để dùng môi trường đã chuẩn bị.

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r ml-service/requirements.txt
npm.cmd --prefix frontend ci
.\start-local.ps1 -NoBrowser
```

| Dịch vụ | URL Local mặc định |
|---|---|
| Frontend | http://127.0.0.1:15173 |
| Backend và Swagger | http://127.0.0.1:18010/docs |
| ML Service và Swagger | http://127.0.0.1:18011/docs |

Khởi động lại bằng `.\stop-local.ps1` rồi `.\start-local.ps1 -NoBrowser`. Có thể đổi cổng bằng `-FrontendPort`, `-BackendPort`, `-MLPort`. Thư mục `reports/nlcn-local-runtime` chứa nhật ký và trạng thái tiến trình. Script tạo token Local riêng và truyền cùng giá trị cho Backend và ML Service. Các cổng phải trống hoặc thuộc tiến trình NLCN do script quản lý.

**Dùng dữ liệu NLCN đã lưu trong PostgreSQL.** Đặt `NLCN_POSTGRES_PORT` trong `.env` ở thư mục gốc theo cổng đã công bố của container PostgreSQL hiện có. Đặt cùng cổng trong `DATABASE_URL` ở `backend/.env`. Ví dụ bên dưới dùng cổng 5432. Nếu container công bố cổng 15432 hoặc cổng tùy chỉnh, dùng cổng đó trong cả hai tệp.

```dotenv
DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@127.0.0.1:5432/credit_risk
SEED_ON_STARTUP=false
```

Sau khi đã chuẩn bị cấu hình và thư viện, chạy `.\start-local.ps1` để mở NLCN. Với PostgreSQL Docker, script khởi động Docker Desktop khi cần, dùng lại container của dự án Compose và kiểm tra kết nối bằng cấu hình Backend trước khi mở ba dịch vụ. Lệnh `.\stop-local.ps1` chỉ dừng các tiến trình ứng dụng Local.

`DATABASE_URL` của tiến trình được ưu tiên hơn tệp `backend/.env`. Để dùng SQLite cho kiểm thử riêng, cấu hình rõ `DATABASE_URL=sqlite:///./credit_risk_demo.db`. Script báo lỗi nếu thiếu cấu hình database hoặc đích kết nối không sẵn sàng.

ML Service cần artifact NLCN đã được xác minh. Bản sao chỉ có mã nguồn cần tạo artifact bằng CLI bên dưới trước lần khởi động đầu tiên. Muốn mở phần huấn luyện trên giao diện, đặt `home-credit-default-risk` cạnh repository hoặc trỏ `HOME_CREDIT_DATA_DIR` đến thư mục chứa hai CSV gốc.

## Docker Compose

Cấu hình máy chủ mặc định dùng cổng 13000 cho Frontend, 18020 cho Backend, 18021 cho ML Service và 15432 cho PostgreSQL. Compose quản lý container và volume theo tên dự án. Dùng cùng tên dự án Compose đang quản lý volume NLCN để tái sử dụng dữ liệu. Kiểm tra container cũ trước khi tạo lại và giữ các volume đã có.

```powershell
docker compose config --quiet
docker compose up --build
# Thêm bind mount Home Credit chỉ đọc cho huấn luyện qua giao diện
docker compose -f docker-compose.yml -f docker-compose.home-credit.yml up --build
```

Cấu hình cùng `ML_TRAINING_TOKEN` qua biến môi trường hoặc `.env` Local và chuẩn bị artifact NLCN trong volume `ml_artifacts` trước khi chạy. Từ máy chưa có artifact, có thể huấn luyện bằng lệnh CLI bên dưới hoặc chạy lệnh tương đương trong container có volume và dữ liệu gắn vào. ML Service nạp `deployment_state.sqlite3` nếu đã có. Khi tạo volume mới từ artifact đang dùng, sao lưu và chuyển cả thư mục artifact cùng SQLite triển khai.

## Huấn luyện bằng CLI

Từ gốc repo, dùng một mã artifact mới. Thay đường dẫn Python nếu dùng `.venv` ở gốc.

```powershell
$env:HOME_CREDIT_DATA_DIR = (Resolve-Path ../home-credit-default-risk).Path
& ./ml-service/.venv/Scripts/python.exe ml-service/training/train.py --mode train --version home-credit-nlcn-f2-demo --report reports/nlcn-f2-demo.json
Push-Location ml-service
& ./.venv/Scripts/python.exe -m training.activate --version home-credit-nlcn-f2-demo
Pop-Location
```

Training dùng phân tầng 80/20 với seed 42. Ba mô hình được so bằng Mean AP qua 5 fold Training. Xác suất hiệu chỉnh của mô hình thắng được tạo ngoài fold trên Training để chọn ngưỡng F1 và F2 từ 981 giá trị. Pipeline khóa mô hình và hai ngưỡng trước khi chấm Test. Hệ thống áp dụng ngưỡng F2 của metadata đang phục vụ. Xem [phương pháp và số liệu](docs/ml_retraining_report.md).

## Demo

1. Đăng nhập bằng tài khoản cán bộ tín dụng. Vào **Khách hàng**, mở **Nhập hồ sơ từ Excel**, tải mẫu, xác nhận thang đo Home Credit và kiểm tra tệp. Nhập các dòng hợp lệ hoặc tải báo cáo lỗi. [Quy trình nhập và đánh giá](docs/home_credit_customer_flow.md).
2. Mở **Đánh giá hồ sơ vừa nhập**, kiểm tra sáu trường, rồi bấm **Dự đoán và lưu kết quả**. Mở **Lịch sử dự đoán** để xem xác suất, ngưỡng và phiên bản đã ghi ở lần đó.
3. Đăng nhập bằng Admin để xem **Mô hình**. Kiểm tra trạng thái dataset, bấm **Bắt đầu huấn luyện** và xác nhận. Bảng hiển thị tiến độ, kết quả từng fold và hai ngưỡng. Artifact chỉ được cấp số sau khi xác minh thành công. Admin có thể dùng **Kích hoạt lại** để khôi phục phiên bản trước.
4. Dừng và khởi động lại để xem mô hình phục vụ, lịch sử tác vụ và dự đoán vẫn còn.

### Giải thích AI (SHAP)

Sau khi dự đoán, mở **Giải thích AI (SHAP)** trong kết quả đánh giá hoặc lịch sử. Biểu đồ phân tích xác suất gặp khó khăn thanh toán của pipeline đang phục vụ, bao gồm hiệu chỉnh nếu áp dụng. Các đóng góp tính bằng điểm phần trăm so với xác suất tham chiếu. Phiên bản mới dùng tối đa 32 dòng Training và phiên bản trước dùng dòng Training mẫu nếu artifact còn lưu. Giải thích gắn với snapshot của từng kết quả đã lưu. Xem [hợp đồng giải thích](docs/api.md#giải-thích-shap).

### Mô phỏng phương án vay

Tại **Đánh giá rủi ro**, chọn kết quả đã lưu và mở **Mô phỏng phương án vay**. Điều chỉnh số tiền vay, số tiền trả theo kỳ và loại hợp đồng. Có thể thêm, so sánh, xóa nhiều phương án trong lượt xem. Dùng **Khôi phục thông tin ban đầu** để nạp lại mẫu từ kết quả đã lưu. Hệ thống chấm cả hai phương án bằng cùng một artifact NLCN và báo khi phải dùng phiên bản đang phục vụ thay cho phiên bản cũ.

### Đánh giá hàng loạt

Trong **Khách hàng**, đánh dấu nhiều hồ sơ hoặc chọn tất cả hồ sơ khớp bộ lọc hay một lần nhập Excel/CSV. Bấm **Đánh giá hàng loạt**, kiểm tra số hồ sơ rồi xác nhận. **Lịch sử dự đoán → Tác vụ đánh giá hàng loạt** hiển thị tiến độ, kết quả và lỗi từng hồ sơ sau khi tải lại. Có thể tạo tác vụ mới từ các hồ sơ lỗi. Các đợt nhập được chọn theo phiên nhập từ sau khi nâng cấp. Hồ sơ nhập trước đó vẫn có thể chọn theo danh sách hoặc bộ lọc.

Backend chạy worker đánh giá tự động. Nếu triển khai nhiều tiến trình, chúng chia sẻ SQLite hoặc PostgreSQL và dùng lease trong database để tiếp quản tác vụ dở dang. Cần cấu hình cùng `ML_TRAINING_TOKEN` cho Backend và ML Service, như khi chạy đào tạo. Có thể đặt `BATCH_WORKER_ENABLED=false` trên tiến trình chỉ phục vụ API nếu một tiến trình Backend khác vẫn chạy worker.

### Xuất báo cáo

Mở **Kết quả dự đoán** để tải PDF của lượt đang xem hoặc Excel của hồ sơ. Trong **Lịch sử dự đoán**, chọn các lượt cần xuất hoặc tải Excel theo bộ lọc đã áp dụng. Mở chi tiết tác vụ để tải Excel chứa các dự đoán thành công của tác vụ đó. Báo cáo lấy kết quả và dữ liệu đầu vào đã lưu.

PDF nhúng phông Unicode. Docker cài DejaVu Sans. Chạy local trên Windows dùng Arial hệ thống; máy Linux chạy local cần gói `fonts-dejavu-core` hoặc phông DejaVu Sans ở đường dẫn chuẩn của bản phân phối.

### Giám sát dữ liệu

ADMIN mở **Mô hình → Giám sát dữ liệu** để chọn khoảng thời gian, **Kiểm tra ngay** hoặc lưu lịch kiểm tra tính bằng giờ. Để trống tần suất khi muốn tắt lịch. Kết quả hiển thị PSI, tỷ lệ thiếu, phân phối và lịch sử cảnh báo theo phiên bản mô hình. Khi tạo hay nhập hồ sơ, chọn nguồn dữ liệu phù hợp. Chỉ hồ sơ được xác nhận là thực tế phát sinh mới nằm trong tập giám sát.

Artifact mới lưu thống kê từ đúng tập Training và một checksum. Artifact cũ thiếu thống kê vẫn phục vụ dự đoán và hiển thị trạng thái chưa có dữ liệu tham chiếu. Lịch kiểm tra chạy trong Backend. Có thể đặt `DRIFT_WORKER_ENABLED=false` trên tiến trình chỉ phục vụ API khi một tiến trình Backend khác chạy lịch. Xem [phương pháp, ngưỡng và giới hạn](docs/data_drift.md).

## Nâng cấp nhánh phát triển

Trên Windows, cập nhật thư viện trong môi trường Python đã dùng để chạy dự án, rồi dừng và khởi động lại NLCN. Giữ nguyên `DATABASE_URL`, thư mục artifact và cấu hình token dùng chung của hai dịch vụ.

```powershell
.\stop-local.ps1
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r ml-service/requirements.txt
npm.cmd --prefix frontend ci
.\start-local.ps1 -NoBrowser
```

Đổi đường dẫn Python nếu môi trường của dự án nằm trong `ml-service/.venv`. Khi dùng Docker, chạy `docker compose up --build` với cùng tên dự án và volume hiện có. Backend áp dụng migration bổ sung bảng/cột lúc khởi động. Có thể đánh giá và xuất báo cáo bằng artifact hiện có. Chức năng giám sát cần một phiên bản được huấn luyện bằng mã mới để có thống kê Training hợp lệ.

## Kiểm thử

```powershell
$env:ML_INTEGRATION_URL = 'http://127.0.0.1:18011'
Push-Location backend
& ../ml-service/.venv/Scripts/python.exe -m pytest --basetemp ../reports/pytest-backend
Pop-Location
Push-Location ml-service
& ./.venv/Scripts/python.exe -m pytest --basetemp ../reports/pytest-ml
Pop-Location
Push-Location frontend
& ./node_modules/.bin/tsc.cmd --noEmit
npm.cmd run build
Pop-Location
```

Chạy `frontend/tests/real-stack.browser.js` và `frontend/tests/nlcn-import-models.browser.js` bằng Playwright với stack Local thật. Hai kịch bản ghi hồ sơ thử vào SQLite Local và lưu ảnh trong `reports/nlcn-browser`. Xem [đối chiếu commit và nghiệm thu](docs/nvtm_integration.md).

`frontend/tests/nlcn-enhancements.browser.js` kiểm tra cả năm chức năng qua stack thật, dùng Frontend cổng 15183 và Backend cổng 18030. Cấu hình một SQLite riêng cho Backend kiểm thử trước khi chạy vì kịch bản tạo hồ sơ, dự đoán, tác vụ và lịch kiểm tra.
