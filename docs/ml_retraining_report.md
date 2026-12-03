# Báo cáo huấn luyện và tối ưu ngưỡng NLCN

Ngày 03/12/2026. Bản CLI `home-credit-nlcn-f2-20261203` đạt Mean AP **0,143035** với XGBoost. Ngưỡng phục vụ được chọn trên Training theo F2 là **0,066**. Ngưỡng đối chiếu theo F1 là **0,115**.

## Dữ liệu và chọn mô hình

`application_train.csv` của Home Credit Default Risk có 307.511 hồ sơ. `TARGET=1` đánh dấu khó khăn thanh toán theo định nghĩa gốc của cuộc thi. Số ngày trễ và số kỳ đầu trong định nghĩa gốc chưa được công bố. Dùng đúng sáu trường `AMT_CREDIT`, `AMT_ANNUITY`, `DAYS_BIRTH`, `DAYS_EMPLOYED`, `NAME_CONTRACT_TYPE`, `OCCUPATION_TYPE`. `TARGET` là nhãn và `SK_ID_CURR` dùng để chia và kiểm tra phân vùng. [1]

Chia 80/20 phân tầng theo TARGET, seed 42, thu được 246.008 hồ sơ Training và 61.503 hồ sơ Test. Preprocessing học trong từng phần fit, gồm xử lý các mã thiếu, điền median, chuẩn hóa và one-hot. Logistic Regression giữ `max_iter=400`, `class_weight=balanced` và `lbfgs`. Random Forest giữ 120 cây, `max_depth=10`, `min_samples_leaf=4` và cân bằng lớp. XGBoost giữ 160 cây, độ sâu 5, learning rate 0,08, subsample và colsample 0,9, với trọng số lớp dương tính riêng cho từng phần fit. Cả ba dùng cùng 5 fold phân tầng Training, shuffle và seed 42.

Chọn theo Mean Average Precision. Nếu bằng điểm, xét Mean ROC-AUC rồi thứ tự LR, RF, XGB. AP tổng hợp precision tại các mức recall và là tiêu chí xếp hạng phù hợp trong bối cảnh lớp 1 hiếm. [2] [3]

| Thuật toán | AP fold 1 | Fold 2 | Fold 3 | Fold 4 | Fold 5 | Mean AP | SD AP | Mean ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Logistic Regression | 0,128831 | 0,122227 | 0,128021 | 0,124541 | 0,123063 | 0,125337 | 0,002642 | 0,630012 |
| Random Forest | 0,135269 | 0,131805 | 0,134918 | 0,135522 | 0,130956 | 0,133694 | 0,001918 | 0,640619 |
| XGBoost | 0,145024 | 0,143358 | 0,142588 | 0,144628 | 0,139575 | 0,143035 | 0,001938 | 0,652889 |

## Hiệu chỉnh và khóa ngưỡng

Sau khi chọn XGBoost, chia Training thành 5 fold ngoài (seed 43). Trong mỗi lượt, chỉ bốn phần fit đi vào `CalibratedClassifierCV` với sigmoid, `ensemble=False` và 3 fold phân tầng trong (seed 42). Điểm ngoài fold trong dùng để fit sigmoid, sau đó estimator cơ sở fit trên phần fit ngoài. Fold validation ngoài chỉ đi qua predict. Mỗi hồ sơ Training nhận một xác suất ngoài fold. Mã băm phân vùng được ghi trong khóa lựa chọn.

Quét 981 ngưỡng từ 0,010 đến 0,990 với bước 0,001. Xếp lớp 1 khi xác suất đạt hoặc vượt ngưỡng. Ưu tiên F-score cao nhất, rồi Precision và ngưỡng lớn hơn khi hòa. Khóa XGBoost, cấu hình hiệu chỉnh và cả hai ngưỡng tại `selection_lock.json`. Refit–hiệu chỉnh trên toàn bộ Training rồi tạo xác suất Test một lần để áp dụng cả ba ngưỡng. F2 đặt trọng số cao hơn lên Recall. [4] [5]

## Đối chiếu trên tập Test cũ

Tái sử dụng phân vùng Test nội bộ của thực nghiệm NLCN tháng 11 theo seed 42. CSV `application_test.csv` của Kaggle thiếu nhãn. Kết quả dưới đây dùng chung xác suất đã hiệu chỉnh trên 61.503 hồ sơ Test cũ. AP = **0,143861**, ROC-AUC = **0,652258**.

| Chỉ số | Ngưỡng 0,5 | Tối ưu F1 | Tối ưu F2 |
|---|---:|---:|---:|
| Ngưỡng | 0,500 | 0,115 | 0,066 |
| Accuracy | 0,919272 | 0,779929 | 0,486806 |
| Precision | 0,000000 | 0,151286 | 0,106678 |
| Recall | 0,000000 | 0,374421 | 0,726485 |
| F1-score | 0,000000 | 0,215499 | 0,186038 |
| F2-score | 0,000000 | 0,289132 | 0,336023 |
| Specificity | 1,000000 | 0,815540 | 0,465758 |
| TP | 0 | 1.859 | 3.607 |
| TN | 56.538 | 46.109 | 26.333 |
| FP | 0 | 10.429 | 30.205 |
| FN | 4.965 | 3.106 | 1.358 |
| Tỷ lệ hồ sơ bị cảnh báo | 0,00% | 19,98% | 54,98% |

Tại 0,5, mọi hồ sơ được gán lớp 0 và bỏ sót 4.965 hồ sơ lớp 1. Ngưỡng F2 phát hiện 3.607 hồ sơ lớp 1, nhiều hơn ngưỡng F1 1.748 hồ sơ, với thêm 19.776 cảnh báo nhầm. Khoảng 54,98% hồ sơ bị cảnh báo tại ngưỡng F2. Precision 10,67% đồng nghĩa khoảng 89,33% hồ sơ bị cảnh báo thuộc lớp 0 trên tập này. Ngưỡng phù hợp phụ thuộc chi phí bỏ sót, chi phí thẩm định và năng lực xử lý cảnh báo. Sigmoid chưa được đánh giá độ hiệu chỉnh trên một tập xác nhận mới hoặc theo phân nhóm.

## Bằng chứng và tái lập

- `reports/nlcn-f2-20261203.json` lưu số liệu lần CLI. `reports/nlcn-training.log` ghi 15 fold, 5 lượt hiệu chỉnh ngoài, khóa ngưỡng và lần đánh giá Test.
- `ml-service/artifacts/versions/home-credit-nlcn-f2-20261203/` lưu Joblib, metadata, khóa lựa chọn, đồ thị ngưỡng/PR/ROC và kiểm tra kích hoạt. SHA-256 Joblib `19c190a2c4f15136eac2a8243957e3c32ad99af1d58eefced746266001f61dd5`.
- Dấu vết phân vùng Test `0e0502f5d3982be4ab0750386b7610fab55f5cb001115e3823f42455ed5f271a`. CSV gốc SHA-256 `52e96b895b1112e1c853f670e58372719c8441c5ed1c57ac2f7fad559d784f5f`.
- Môi trường chạy Python 3.13.14, scikit-learn 1.6.0, XGBoost 2.1.4, pandas 2.2.3, NumPy 2.2.1. SciPy báo `Unknown solver options: iprint` khi gọi LR, tương tự baseline. Các fold LR vẫn hoàn tất.
- Lượt Admin trên giao diện `home-credit-20261203T054559598056Z` hoàn thành 15 fold, 5 lượt hiệu chỉnh ngoài và tự kích hoạt sau xác minh. Xem [nghiệm thu và cách chạy](nvtm_integration.md).

## Tài liệu tham khảo

1. [Kaggle — Home Credit Default Risk, dữ liệu cuộc thi](https://www.kaggle.com/competitions/home-credit-default-risk/data).
2. [Saito và Rehmsmeier (2015), PLOS ONE](https://doi.org/10.1371/journal.pone.0118432).
3. [scikit-learn 1.6 — Average Precision](https://scikit-learn.org/1.6/modules/generated/sklearn.metrics.average_precision_score.html).
4. [scikit-learn 1.6 — F-beta score](https://scikit-learn.org/1.6/modules/generated/sklearn.metrics.fbeta_score.html).
5. [scikit-learn — Tuning the decision threshold](https://scikit-learn.org/stable/modules/classification_threshold.html).
