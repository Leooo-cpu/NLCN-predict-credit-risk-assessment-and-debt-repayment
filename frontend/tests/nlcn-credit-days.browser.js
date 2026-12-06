async (page) => {
  const web = "http://127.0.0.1:15183";
  const backend = "http://127.0.0.1:18030";
  await page.goto(web);
  await page.evaluate(() => localStorage.clear());
  await page.goto(web + "/login");
  await page.getByRole("button", { name: /Cán bộ tín dụng/ }).click();
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.waitForURL(web + "/");
  const headers = { Authorization: "Bearer " + await page.evaluate(() => localStorage.getItem("access_token")) };
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(web + "/customers/new");
  await page.locator("#case-name").fill("Kiểm thử số ngày " + Date.now());
  await page.locator("#AMT_CREDIT").fill("227520");
  await page.locator("#AMT_ANNUITY").fill("13189.5");
  await page.locator("#NAME_CONTRACT_TYPE").selectOption("Cash loans");
  await page.locator("#OCCUPATION_TYPE").selectOption("Laborers");
  const birth = page.locator("#DAYS_BIRTH");
  const employed = page.locator("#DAYS_EMPLOYED");
  await birth.fill("-9461");
  if (await birth.evaluate((input) => input.validity.valid)) throw Error("Negative input accepted");
  await birth.fill("0");
  if (await birth.evaluate((input) => input.validity.valid)) throw Error("Zero age accepted");
  await birth.fill("9461");
  await employed.fill("1250");
  await page.locator("#amount-confirmation").check();
  const create = page.waitForResponse((r) => r.url().endsWith("/api/credit-cases") && r.request().method() === "POST");
  const score = page.waitForResponse((r) => r.url().endsWith("/score") && r.status() === 201);
  await page.getByRole("button", { name: "Dự đoán và lưu kết quả" }).click();
  const created = await create;
  const payload = created.request().postDataJSON().inputs;
  if (payload.DAYS_BIRTH !== -9461 || payload.DAYS_EMPLOYED !== -1250) throw Error("Wrong data sent to API");
  const caseId = (await created.json()).id;
  const result = await (await score).json();
  const direct = await page.request.post(backend + "/api/home-credit/predict", { headers, data: payload });
  if (!direct.ok() || (await direct.json()).payment_difficulty_probability !== result.response_json.payment_difficulty_probability) {
    throw Error("The saved and direct predictions differ");
  }
  await page.waitForURL(web + "/loans/" + caseId);
  await page.goto(web + "/risk-assessment/" + caseId);
  if (await birth.inputValue() !== "9461" || await employed.inputValue() !== "1250") throw Error("Reload did not restore positive inputs");
  async function save(expected) {
    const pending = page.waitForResponse((r) => r.url().endsWith("/inputs") && r.request().method() === "PUT");
    await page.getByRole("button", { name: "Chỉ lưu thông tin" }).click();
    const response = await pending;
    if (!response.ok() || response.request().postDataJSON().inputs.DAYS_EMPLOYED !== expected) throw Error("Wrong employment value");
  }
  await employed.fill("0");
  await save(0);
  await employed.fill("");
  await save(null);
  const current = await (await page.request.get(backend + "/api/credit-cases/" + caseId, { headers })).json();
  const legacy = await page.request.put(backend + "/api/credit-cases/" + caseId + "/inputs", {
    headers, data: { expected_revision: current.input_revision, inputs: { ...payload, DAYS_EMPLOYED: 365243 } },
  });
  if (!legacy.ok()) throw Error("Could not store the legacy sentinel for the test");
  await page.reload();
  if (await employed.inputValue() !== "") throw Error("Sentinel displayed in input");
  return { positiveInput: true, samePrediction: true, roundTrip: true, invalidValues: true, zero: true, null: true, sentinel: true };
}
