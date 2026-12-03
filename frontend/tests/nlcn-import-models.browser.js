async (page) => {
  const web = "http://127.0.0.1:15173";
  const api = "http://127.0.0.1:18010";
  const out = "NLCN-predict-credit-risk-assessment-and-debt-repayment/reports/nlcn-browser";
  const checks = [];
  const check = (condition, name) => {
    if (!condition) throw Error(name);
    checks.push(name);
  };

  async function login(account) {
    await page.goto(web);
    await page.evaluate(() => localStorage.clear());
    await page.goto(web + "/login");
    await page.getByRole("button", { name: account }).click();
    await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
    await page.waitForURL(web + "/");
  }

  async function request(path, method = "GET") {
    return page.evaluate(async ({ api, path, method }) => {
      const response = await fetch(api + path, { method, headers: {
        Authorization: "Bearer " + localStorage.getItem("access_token"),
      } });
      return { status: response.status, body: await response.json() };
    }, { api, path, method });
  }

  await login(/Cán bộ tín dụng:/);
  await page.goto(web + "/customers");
  await page.setViewportSize({ width: 390, height: 850 });
  await page.getByRole("button", { name: "Nhập hồ sơ từ Excel" }).click();
  const downloaded = page.waitForEvent("download");
  await page.getByRole("button", { name: "Tải file Excel mẫu" }).click();
  check((await downloaded).suggestedFilename() === "mau-nhap-ho-so.xlsx", "Tải mẫu Excel");
  const suffix = Date.now();
  const csv = [
    "Tên khách hàng hoặc tên hồ sơ,Mã hồ sơ (nếu có),Số tiền vay,Số tiền thanh toán định kỳ,Tuổi khách hàng,Số năm làm việc,Loại hợp đồng vay,Nghề nghiệp",
    `Hồ sơ NLCN ${suffix},NLCN-${suffix},205000,10500,36,4,Vay tiền mặt,Lái xe`,
    `Thiếu tiền ${suffix},MISS-${suffix},,,35,,Vay tiền mặt,Lái xe`,
    `Trùng A,DUP-${suffix},250000,,42,6,Vay tiền mặt,Lái xe`,
    `Trùng B,dup-${suffix},250000,,42,6,Vay tiền mặt,Lái xe`,
  ].join("\r\n");
  await page.locator("#upload-credit-file").setInputFiles({
    name: "nlcn-browser.csv", mimeType: "text/csv", buffer: Buffer.from(csv, "utf8"),
  });
  await page.getByRole("checkbox", { name: /Tôi xác nhận số tiền/ }).check();
  const preview = page.waitForResponse(r => r.url().endsWith("/imports/preview"));
  await page.getByRole("button", { name: "Kiểm tra và xem trước" }).click();
  const previewResponse = await preview;
  const draft = await previewResponse.json();
  check(previewResponse.status() === 200 && draft.valid === 1 && draft.error_rows === 3, "Xem trước, dữ liệu thiếu và trùng");
  const errors = page.waitForEvent("download");
  await page.getByRole("button", { name: "Tải báo cáo lỗi CSV" }).click();
  check((await errors).suggestedFilename() === "loi-nhap-ho-so.csv", "Tải báo cáo lỗi");
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "Hộp thoại ở 390 px");
  await page.screenshot({ path: out + "/03-nhap-ho-so-mobile.png", fullPage: true });

  await page.getByRole("button", { name: "Xác nhận nhập 1 hồ sơ hợp lệ" }).click();
  await page.getByText(/Đã nhập 1 hồ sơ/).waitFor();
  await page.getByRole("link", { name: "Đánh giá hồ sơ vừa nhập" }).click();
  await page.locator("#amount-confirmation").check();
  const scored = page.waitForResponse(r => r.url().endsWith("/score") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Dự đoán và lưu kết quả", exact: true }).click();
  const scoreResponse = await scored;
  const score = await scoreResponse.json();
  check(scoreResponse.status() === 201 &&
        score.predicted_payment_difficulty === (Number(score.payment_difficulty_probability) >= Number(score.classification_threshold)),
        "Hồ sơ vừa nhập được dự đoán và lưu theo ngưỡng đang phục vụ");
  const historyUrl = `/api/credit-cases/${score.case_id}/predictions`;
  const original = await request(historyUrl);
  check(original.status === 200 && original.body[0].id === score.id, "Xem lịch sử của hồ sơ vừa nhập");
  check((await request("/api/models/training", "POST")).status === 403, "Officer bị chặn tại API huấn luyện");
  check((await request("/api/models/training/activate/home-credit-v1-20261108", "POST")).status === 403, "Officer bị chặn tại API kích hoạt");

  await login(/Quản trị viên:/);
  await page.goto(web + "/models");
  await page.getByRole("table", { name: "So sánh các ngưỡng trên cùng xác suất kiểm thử" }).waitFor();
  for (const algorithm of ["Logistic Regression", "Random Forest", "XGBoost"]) {
    check(await page.getByRole("rowheader", { name: algorithm, exact: true }).count() > 0, algorithm + " xuất hiện trong bảng CV");
  }
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "Trang Mô hình ở 390 px");
  await page.screenshot({ path: out + "/04-mo-hinh-mobile.png", fullPage: true });

  const active = (await request("/api/models/current")).body;
  const releases = (await request("/api/models/deployments")).body.deployments;
  const prior = releases.find(row => row.deployment_number === 1);
  check(Boolean(prior && active.version !== prior.version), "Có bản phát hành gốc để khôi phục");
  await page.getByRole("row").filter({ hasText: prior.version }).getByRole("button", { name: "Kích hoạt lại", exact: true }).click();
  await page.getByRole("button", { name: "Xác nhận kích hoạt", exact: true }).click();
  await page.getByText(/Mã mô hình home-credit-v1-20261108/).first().waitFor();
  await page.waitForFunction(async ({ api, version }) => {
    const r = await fetch(api + "/api/models/current", {
      headers: { Authorization: "Bearer " + localStorage.getItem("access_token") },
    });
    return (await r.json()).version === version;
  }, { api, version: prior.version });
  check((await request("/api/models/current")).body.deployment_number === 1, "Khôi phục bản cũ giữ nguyên số");
  check((await request(`/api/models/training/activate/${active.version}`, "POST")).body.deployment_number === active.deployment_number,
        "Kích hoạt lại bản mới giữ nguyên số");
  check((await request("/api/models/training/activate/khong-ton-tai", "POST")).status === 404,
        "Kích hoạt thất bại bị từ chối");
  check((await request("/api/models/current")).body.version === active.version, "Dịch vụ giữ phiên bản sau lỗi kích hoạt");
  check(JSON.stringify((await request(historyUrl)).body) === JSON.stringify(original.body),
        "Hai lần kích hoạt giữ nguyên một kết quả dự đoán đã lưu");

  await page.goto(web + "/users");
  await page.getByRole("heading", { name: "Quản lý người dùng", exact: true }).waitFor();
  return { checks, caseId: score.case_id, predictionId: score.id, active: active.version };
}
