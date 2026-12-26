import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { entry, login, save, text, unique } from "./helpers";

async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(results.violations).toEqual([]);
}

test("login, diário, resposta e janela sem violações WCAG", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByLabel("Senha")).toBeVisible();
  await expectAccessible(page);
  await login(page);
  const word = unique("acesso");
  await save(page, word);
  await expect(entry(page, word)).toContainText("pronta", { timeout: 10_000 });
  await expectAccessible(page);
  await text(page).fill(word);
  await page.getByRole("button", { name: "Perguntar" }).click();
  await page.getByRole("button", { name: /Abrir anotação de/ }).click();
  await expectAccessible(page);
});

test("guardar e perguntar só pelo teclado", async ({ page }) => {
  await login(page);
  const word = unique("teclado");
  await text(page).focus();
  await page.keyboard.type(word);
  await page.keyboard.press("Control+Enter");
  await expect(entry(page, word)).toContainText("pronta", { timeout: 10_000 });
  await text(page).focus();
  await page.keyboard.type(word);
  const ask = page.getByRole("button", { name: "Perguntar" });
  for (let step = 0; step < 8; step++) {
    if (await ask.evaluate((button) => button === document.activeElement)) break;
    await page.keyboard.press("Tab");
  }
  await expect(ask).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: /Abrir anotação de/ })).toBeVisible();
});

test("cabe em uma tela de 375 px", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await login(page);
  await save(page, `${unique("estreita")} ${"x".repeat(200)}`);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBe(0);
});
