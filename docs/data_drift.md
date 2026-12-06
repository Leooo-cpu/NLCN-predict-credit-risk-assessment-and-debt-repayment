# Giám sát thay đổi phân phối dữ liệu

Training ghi `drift_reference.json` trước bước đánh giá Test. File chứa số đếm tổng hợp của sáu đặc trưng trên chính tập Training dùng cho artifact. `model_metadata.json` giữ checksum SHA-256. ML Service kiểm tra checksum, phiên bản và số dòng Training trước khi công bố thống kê. Artifact cũ hoặc thiếu file tham chiếu hiển thị trạng thái chưa có dữ liệu tham chiếu.

Tập giám sát gồm các hồ sơ được khai báo là thực tế phát sinh mới, lấy theo thời điểm tạo trong khoảng đã chọn. Mỗi hồ sơ dùng một bản ghi với đầu vào hiện tại. Hồ sơ từ bộ dữ liệu, hồ sơ mẫu và hồ sơ chưa xác nhận nguồn được đếm riêng. Tập này không lấy từ bảng dự đoán nên số lần chấm một hồ sơ không làm tăng cỡ mẫu. Kịch bản What-if không tạo hồ sơ. Excel/CSV chỉ vào tập giám sát khi người nhập xác nhận nguồn là hồ sơ mới thực tế. Chất lượng phân loại nguồn phụ thuộc vào khai báo của người nhập.

## Thước đo và giới hạn

- Với bốn trường số, hệ thống tạo các khoảng theo phân vị 10% của Training và bỏ ranh giới trùng. Hai nhóm riêng ghi nhận giá trị nằm ngoài phạm vi Training. Với các trường danh mục, nhóm hiếm là nhóm có ít hơn số lớn hơn trong hai giá trị 5 dòng và 1% số dòng Training. Giá trị mới chưa từng xuất hiện nằm trong một nhóm riêng.
- Đầu vào thiếu được tách thành một nhóm và được báo tỷ lệ riêng. Mã ngày công tác 365243 cùng các mã danh mục `XNA`, `XAP`, `Unknown` được xử lý như trong bước làm sạch của pipeline.
- Hệ thống tính Population Stability Index (PSI) trên tỷ lệ các nhóm. Mỗi nhóm được cộng 0,5 vào số đếm trước khi chuẩn hóa để xử lý nhóm có số đếm bằng 0. Số liệu biểu đồ và tỷ lệ thiếu dùng số đếm quan sát thực tế.
- PSI từ 0,10 đặt trạng thái cần theo dõi. PSI từ 0,25 đặt trạng thái cảnh báo. Đây là ngưỡng sàng lọc mô tả, phụ thuộc vào cỡ mẫu và cách chia nhóm. Mức tối thiểu 200 hồ sơ ở mỗi tập là điều kiện vận hành của NLCN. Với ít mẫu hơn, hệ thống hiển thị phân phối nếu có tham chiếu và để trống PSI. [Yurdakul và Naranjo, Statistical Properties of the Population Stability Index](https://www.risk.net/journal-of-risk-model-validation/7725371/statistical-properties-of-the-population-stability-index)
- Trạng thái tổng quan lấy mức nghiêm trọng nhất trong sáu đặc trưng. Khi có cảnh báo, kiểm tra nguồn, tỷ lệ thiếu, nhóm mới và đơn vị trước khi đánh giá lại bằng nhãn kết quả thanh toán. PSI riêng từng trường có thể bỏ qua thay đổi trong tương quan giữa các trường. Chỉ số này không đo độ chính xác. Lịch giám sát không kích hoạt hoặc huấn luyện mô hình.
