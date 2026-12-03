import { expect, test } from "@playwright/test";

test("practises both constructions and explains the particle error", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (request) => requests.push(new URL(request.url()).origin));
  await page.goto("/");
  await page.getByRole("button", { name: "Грамматика" }).click();
  await page.getByRole("button", { name: "Начать практику" }).click();
  await expect(page.getByRole("heading", { name: "Это книга." })).toBeVisible();
  await expect(page.getByText("これは本です", { exact: true })).toHaveCount(0);

  await page.getByRole("textbox").fill("これわ本です");
  await page.getByRole("button", { name: "Проверить" }).click();
  await expect(
    page.getByRole("heading", { name: "Другая частица" }),
  ).toBeFocused();
  await expect(page.getByText("Здесь нужна частица は.")).toBeVisible();
  await page.getByRole("button", { name: "Следующее упражнение" }).click();
  await expect(
    page.getByRole("heading", { name: "Это сумка Танаки." }),
  ).toBeVisible();

  await page.getByRole("textbox").fill("これは田中さんの鞄です。");
  await page.getByRole("button", { name: "Проверить" }).click();
  await expect(page.getByRole("heading", { name: "Верно" })).toBeFocused();
  await expect(
    page.getByText("これは田中さんのかばんです", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Следующее упражнение" }).click();
  await expect(
    page.getByRole("heading", { name: "Упражнения пройдены" }),
  ).toBeVisible();
  expect(new Set(requests)).toEqual(new Set([new URL(page.url()).origin]));
});
