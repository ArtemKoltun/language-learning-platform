import { expect, test } from "@playwright/test";

test("studies the bundled lesson through the live API", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Начать занятие" }).click();
  await expect(page.getByRole("heading", { name: "сумка" })).toBeVisible();
  await expect(page.getByText("かばん", { exact: true })).toHaveCount(0);

  const answer = page.getByRole("textbox", { name: "Ответ на японском" });
  await expect(answer).toBeFocused();
  await answer.dispatchEvent("compositionstart", { data: "か" });
  await answer.fill("鞄");
  await answer.press("Enter");
  await expect(answer).toBeEditable();
  await answer.dispatchEvent("compositionend", { data: "鞄" });
  await answer.press("Enter");

  await expect(page.getByRole("heading", { name: "Верно" })).toBeFocused();
  await expect(page.getByText("かばん", { exact: true })).toBeVisible();
  await expect(page.getByText("鞄", { exact: true })).toBeVisible();
  await expect(page.getByText("Следующий повтор")).toBeVisible();
  await page.getByRole("button", { name: "Следующая карточка" }).click();
  await expect(page.getByRole("heading", { name: "книга" })).toBeVisible();
  await page.getByRole("button", { name: "Не знаю" }).click();
  await expect(
    page.getByRole("heading", { name: "Нужен повтор" }),
  ).toBeVisible();
  await expect(page.getByText("本", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Следующая карточка" }).click();
  await expect(page.getByRole("heading", { name: "зонт" })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Начать занятие" }).click();
  await expect(page.getByRole("heading", { name: "зонт" })).toBeVisible();
  await page.getByRole("textbox", { name: "Ответ на японском" }).fill("傘");
  await page.getByRole("button", { name: "Проверить" }).click();
  await page.getByRole("button", { name: "Следующая карточка" }).click();
  await expect(page.getByRole("heading", { name: "Пока всё" })).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});
