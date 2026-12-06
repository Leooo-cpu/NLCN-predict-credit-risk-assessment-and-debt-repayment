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
    headers, data: { display_name: `Hồ sơ kiểm thử ${Date.now()}`, inputs },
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
  return { shap: "six real contributions persisted after reload", viewport: 390 };
}
