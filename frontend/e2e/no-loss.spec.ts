import { expect, test } from "@playwright/test";

import { formatDate, today } from "../src/dates";
import { entry, login, save, text, unique } from "./helpers";

test("o que for escrito durante a resposta continua no campo", async ({ page }) => {
  await login(page);
  await text(page).fill("pergunta sem fonte");
  await page.getByRole("button", { name: "Perguntar" }).click();
  await expect(page.getByRole("button", { name: "Parar" })).toBeVisible();
  await text(page).fill("nota nova");
  await expect(page.getByText("Esta resposta não cita nenhuma anotação.")).toBeVisible();
  await expect(text(page)).toHaveValue("nota nova");
});

test("o que for escrito enquanto guarda continua no campo", async ({ page }) => {
  await login(page);
  await page.route("**/api/entries", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 800));
    await route.continue();
  });
  const content = unique("lenta");
  await text(page).fill(content);
  await text(page).press("Control+Enter");
  await text(page).fill("nota nova");
  await expect(entry(page, content)).toBeVisible();
  await expect(text(page)).toHaveValue("nota nova");
});

test("a data volta para hoje depois de guardar", async ({ page }) => {
  await login(page);
  await page.getByLabel("Data da anotação").fill("2020-03-12");
  await save(page, unique("antiga"));
  await expect(page.getByLabel("Data da anotação")).toHaveValue(today());
});

test("página aberta desde ontem guarda com a data de hoje", async ({ page }) => {
  await login(page);
  const tomorrow = new Date(Date.now() + 24 * 3600 * 1000);
  await page.clock.setFixedTime(tomorrow);
  const content = unique("virada");
  await save(page, content);
  const expected = await page.evaluate(() => new Date().toLocaleDateString("pt-BR"));
  await expect(entry(page, content)).toContainText(expected);
  expect(expected).not.toBe(formatDate(today()));
});

test("editar um texto que mudou em outro lugar não o sobrescreve", async ({ page }) => {
  await login(page);
  const content = unique("conflito");
  await save(page, content);
  await expect(entry(page, content)).toContainText("pronta", { timeout: 10_000 });
  await entry(page, content).getByRole("button", { name: "Editar" }).click();
  await page.evaluate(async (wanted) => {
    const { items } = await (await fetch("/api/entries?limit=200")).json();
    const found = items.find((item: { text: string }) => item.text === wanted);
    await fetch(`/api/entries/${found.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...found, text: `${wanted} do celular` }),
    });
  }, content);
  await page.getByLabel("Texto da anotação").fill(`${content} do computador`);
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect(page.getByRole("alert")).toContainText("mudou em outro lugar");
  await expect(page.getByLabel("Texto da anotação")).toHaveValue(`${content} do computador`);
  await page.getByRole("button", { name: "Cancelar" }).click();
  await expect(entry(page, `${content} do celular`)).toBeVisible();
});

test("sem limite de IA, a página não fica consultando o servidor", async ({ page }) => {
  await page.route("**/api/budget", (route) =>
    route.fulfill({
      json: { spent_usd: 10, limit_usd: 10, ratio: 1, has_unknown_costs: false },
    }),
  );
  let lists = 0;
  await page.route("**/api/entries?*", (route) => {
    lists += 1;
    return route.fulfill({
      json: {
        total: 1,
        items: [
          { id: 1, text: "parada", entry_date: "2026-03-12", status: "pendente", version: 1 },
        ],
      },
    });
  });
  await login(page);
  await expect(entry(page, "parada")).toBeVisible();
  const before = lists;
  await page.waitForTimeout(4000);
  expect(lists).toBe(before);
});
