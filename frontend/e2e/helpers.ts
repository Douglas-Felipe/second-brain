import { expect, type Page } from "@playwright/test";

export const text = (page: Page) => page.getByLabel("O que você fez ou quer saber?");
export const entry = (page: Page, content: string) =>
  page.getByRole("listitem").filter({ hasText: content });

export async function login(page: Page) {
  await page.goto("/");
  await page.getByLabel("Senha").fill("senha-de-teste-123");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(text(page)).toBeVisible();
}

export async function save(page: Page, content: string) {
  await text(page).fill(content);
  await page.getByRole("button", { name: "Guardar" }).click();
  await expect(entry(page, content)).toBeVisible();
}

export const unique = (label: string) => `${label}${Math.random().toString(36).slice(2, 10)}`;
