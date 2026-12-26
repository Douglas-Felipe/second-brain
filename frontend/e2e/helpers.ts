import { expect, type Page } from "@playwright/test";

export const text = (page: Page) => page.getByLabel("O que você fez ou quer saber?");
export const entry = (page: Page, content: string) =>
  page.getByRole("listitem").filter({ hasText: content });

export const PASSWORD = "senha-de-teste-123";

export async function login(page: Page) {
  await page.goto("/");
  await page.getByLabel("Senha").fill(PASSWORD);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(text(page)).toBeVisible();
}

export async function save(page: Page, content: string) {
  await text(page).fill(content);
  await page.getByRole("button", { name: "Guardar" }).click();
  await expect(entry(page, content)).toBeVisible();
}

export const ready = (page: Page, content: string) =>
  expect(entry(page, content)).toContainText("pronta", { timeout: 10_000 });

export async function ask(page: Page, question: string) {
  await text(page).fill(question);
  await page.getByRole("button", { name: "Perguntar" }).click();
}

export const mockBudget = (page: Page, ratio: number) =>
  page.route("**/api/budget", (route) =>
    route.fulfill({
      json: {
        spent_usd: ratio * 10,
        limit_usd: 10,
        ratio,
        exceeded: ratio >= 1,
        has_unknown_costs: false,
      },
    }),
  );

export const unique = (label: string) => `${label}${Math.random().toString(36).slice(2, 10)}`;
