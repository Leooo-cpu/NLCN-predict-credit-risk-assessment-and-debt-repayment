async (page) => {
  const frontend = "http://127.0.0.1:15183";
  const backend = "http://127.0.0.1:18030";

  async function json(response, status = 200) {
    if (response.status() !== status) throw new Error(`${response.status()} ${await response.text()}`);
    return response.json();
  }

  await page.goto(frontend);
  await page.evaluate(() => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("current_user");
  });
  await page.goto(`${frontend}/login`);
  await page.getByRole("button", { name: /Cán bộ tín dụng/ }).click();
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.waitForURL(`${frontend}/`);
  const token = await page.evaluate(() => localStorage.getItem("access_token"));
  const headers = { Authorization: `Bearer ${token}` };
  const inputs = await json(await page.request.get(`${backend}/api/home-credit/sample`, { headers }));
  const record = await json(await page.request.post(`${backend}/api/credit-cases`, {
    headers, data: { display_name: `Hồ sơ kiểm thử ${Date.now()}`, inputs, data_origin: "sample" },
  }), 201);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${frontend}/risk-assessment/${record.id}`);
  await page.getByRole("button", { name: "Dự đoán và lưu kết quả" }).click();
  await page.getByRole("tab", { name: "Giải thích AI (SHAP)" }).click();
  const explanation = page.getByRole("region", { name: "Giải thích AI" });
  await explanation.getByRole("heading", { name: /Đóng góp SHAP/ }).waitFor();
  if (await explanation.getByRole("listitem").count() !== 6) throw new Error("Expected six SHAP bars");
  if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw new Error("Mobile overflow");
  await page.reload();
  await page.getByRole("tab", { name: "Giải thích AI (SHAP)" }).click();
  await explanation.getByText(/Xác suất tham chiếu/).waitFor();
  await page.getByRole("tab", { name: "Mô phỏng phương án vay" }).click();
  const simulation = page.getByRole("region", { name: "Mô phỏng phương án vay", exact: true });
  const amount = simulation.getByLabel("Số tiền vay", { exact: true });
  await amount.fill(String(inputs.AMT_CREDIT * 1.2));
  await simulation.getByRole("button", { name: "Thêm kịch bản mô phỏng" }).click();
  await simulation.getByRole("button", { name: "Xóa kịch bản" }).waitFor();
  await simulation.getByRole("button", { name: "Khôi phục thông tin ban đầu" }).click();
  if (await amount.inputValue() !== String(inputs.AMT_CREDIT)) throw new Error("Original loan amount was not restored");
  await simulation.getByRole("button", { name: "Thêm kịch bản mô phỏng" }).click();
  await simulation.getByRole("button", { name: "Xóa kịch bản" }).nth(1).waitFor();
  await simulation.getByRole("button", { name: "Xóa kịch bản" }).first().click();
  if (await simulation.getByRole("button", { name: "Xóa kịch bản" }).count() !== 1) throw new Error("Scenario not deleted");
  const history = await json(await page.request.get(`${backend}/api/credit-cases/${record.id}/predictions`, { headers }));
  if (history.length !== 1 || history[0].inputs_snapshot.AMT_CREDIT !== inputs.AMT_CREDIT) {
    throw new Error("Official history changed during simulation");
  }
  await page.goto(`${frontend}/customers`);
  const search = page.getByRole("searchbox", { name: "Tên hoặc mã hồ sơ nguồn" });
  await search.fill(record.display_name);
  await page.getByRole("button", { name: "Tìm kiếm" }).click();
  await page.getByRole("checkbox", { name: `Chọn hồ sơ ${record.display_name}` }).check();
  await page.getByRole("button", { name: "Đánh giá hàng loạt", exact: true }).click();
  await page.getByRole("group", { name: "Xác nhận đánh giá hàng loạt" }).getByText("1 hồ sơ", { exact: true }).waitFor();
  await page.getByRole("button", { name: "Xác nhận đánh giá", exact: true }).click();
  await page.waitForURL(/\/predictions\?batch=\d+/);
  const batch = page.getByRole("region", { name: /Chi tiết tác vụ/ });
  await batch.getByText("Đã hoàn tất · 100,00%", { exact: true }).waitFor();
  await page.reload();
  await batch.getByText("Đã hoàn tất · 100,00%", { exact: true }).waitFor();
  const assessed = await json(await page.request.get(`${backend}/api/credit-cases/${record.id}/predictions`, { headers }));
  if (assessed.length !== 2) throw new Error("Batch did not retain both official predictions");
  async function download(button, expectedName) {
    const [file] = await Promise.all([page.waitForEvent("download"), button.click()]);
    if (file.suggestedFilename() !== expectedName || await file.failure()) throw new Error("Report download failed");
  }
  await download(page.getByRole("button", { name: "Xuất Excel của tác vụ" }), "bao-cao-rui-ro-tin-dung.xlsx");
  await page.goto(`${frontend}/risk-assessment/${record.id}`);
  await download(page.getByRole("button", { name: "Xuất báo cáo PDF" }), `bao-cao-du-doan-${assessed[0].id}.pdf`);
  const unauthorized = await page.request.get(`${backend}/api/data-drift`, { headers });
  if (unauthorized.status() !== 403) throw new Error("Officer can access data drift monitoring");
  await page.evaluate(() => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("current_user");
  });
  await page.goto(`${frontend}/login`);
  await page.getByRole("button", { name: /Quản trị viên/ }).click();
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.waitForURL(`${frontend}/`);
  await page.goto(`${frontend}/models`);
  await page.getByRole("link", { name: "Giám sát dữ liệu", exact: true }).click();
  await page.getByRole("button", { name: "Kiểm tra ngay" }).click();
  const drift = page.getByRole("region", { name: "Kết quả giám sát dữ liệu" });
  await drift.getByRole("heading", { name: /Kết quả giám sát #/ }).waitFor();
  const status = await drift.getByRole("status").textContent();
  if (!status?.includes("Chưa có dữ liệu tham chiếu") && !status?.includes("Chưa đủ mẫu")) {
    throw new Error(`Unexpected drift status on test records: ${status}`);
  }
  await page.getByLabel("Tần suất kiểm tra (giờ)").fill("24");
  await page.getByRole("button", { name: "Lưu lịch kiểm tra" }).click();
  await page.getByText("Đã lưu lịch kiểm tra định kỳ.", { exact: true }).waitFor();
  await page.reload();
  await page.waitForFunction(() => document.querySelector("#drift-interval")?.value === "24");
  await page.getByLabel("Tần suất kiểm tra (giờ)").fill("");
  await page.getByRole("button", { name: "Lưu lịch kiểm tra" }).click();
  await page.getByText("Đã tắt kiểm tra định kỳ.", { exact: true }).waitFor();
  return { shap: true, simulation: true, batch: true, pdf: true, excel: true, drift: status, viewport: 390 };
}
