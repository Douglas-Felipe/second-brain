import { expect, test } from "@playwright/test";

import { entry, login, save, text, unique } from "./helpers";

test("senha errada mostra o motivo", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Senha").fill("errada");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page.getByRole("alert")).toHaveText("Senha incorreta.");
});

test("guardar mostra a entrada ficando pronta sem recarregar", async ({ page }) => {
  await login(page);
  const content = unique("pgvector");
  await save(page, content);
  await expect(text(page)).toHaveValue("");
  await expect(entry(page, content)).toContainText(/pendente|processando/);
  await expect(entry(page, content)).toContainText("pronta", { timeout: 10_000 });
});

test("guardar com outra data", async ({ page }) => {
  await login(page);
  const content = unique("antiga");
  await page.getByLabel("Data da anotação").fill("2020-03-12");
  await save(page, content);
  await expect(entry(page, content)).toContainText("12/03/2020");
});

test("perguntar mostra o texto crescendo e abre a fonte", async ({ page }) => {
  await login(page);
  const word = unique("tema");
  await save(page, `${word} estudado com calma`);
  await expect(entry(page, word)).toContainText("pronta", { timeout: 10_000 });
  await text(page).fill(word);
  await page.getByRole("button", { name: "Perguntar" }).click();
  const answer = page.getByRole("region", { name: "Conversa" });
  await expect(answer).toContainText("Você anotou");
  await expect(page.getByRole("button", { name: "Parar" })).toBeVisible();
  await answer.getByRole("button", { name: /Abrir anotação de/ }).click();
  await expect(page.getByRole("dialog")).toContainText(`${word} estudado com calma`);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
});

test("resposta sem fonte é identificada", async ({ page }) => {
  await login(page);
  await text(page).fill("pergunta sem fonte");
  await page.getByRole("button", { name: "Perguntar" }).click();
  await expect(page.getByText("Esta resposta não cita nenhuma anotação.")).toBeVisible();
});

test("falha do provedor mantém a pergunta no campo", async ({ page }) => {
  await login(page);
  await text(page).fill("falha, por favor");
  await page.getByRole("button", { name: "Perguntar" }).click();
  await expect(page.getByRole("alert")).toContainText("Não consegui responder agora");
  await expect(text(page)).toHaveValue("falha, por favor");
});

test("se guardar falhar, o texto continua no campo", async ({ page }) => {
  await login(page);
  await page.route("**/api/entries", (route) =>
    route.request().method() === "POST" ? route.abort() : route.continue(),
  );
  await text(page).fill("não me perca");
  await page.getByRole("button", { name: "Guardar" }).click();
  await expect(page.getByRole("alert")).toContainText("Sem conexão");
  await expect(text(page)).toHaveValue("não me perca");
});

test("editar uma entrada", async ({ page }) => {
  await login(page);
  const before = unique("antes");
  const after = unique("depois");
  await save(page, before);
  await entry(page, before).getByRole("button", { name: "Editar" }).click();
  await page.getByLabel("Texto da anotação").fill(after);
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect(entry(page, after)).toBeVisible();
  await expect(entry(page, before)).toHaveCount(0);
});

test("excluir pede confirmação", async ({ page }) => {
  await login(page);
  const content = unique("apagar");
  await save(page, content);
  await entry(page, content).getByRole("button", { name: "Excluir" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Cancelar" }).click();
  await expect(entry(page, content)).toBeVisible();
  await entry(page, content).getByRole("button", { name: "Excluir" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Excluir anotação" }).click();
  await expect(entry(page, content)).toHaveCount(0);
});

test("filtrar por período", async ({ page }) => {
  await login(page);
  const inside = unique("dentro");
  const outside = unique("fora");
  await page.getByLabel("Data da anotação").fill("2019-05-10");
  await save(page, inside);
  await page.getByLabel("Data da anotação").fill("2019-06-10");
  await save(page, outside);
  await page.getByLabel("De", { exact: true }).fill("2019-05-01");
  await page.getByLabel("Até", { exact: true }).fill("2019-05-31");
  await expect(entry(page, inside)).toBeVisible();
  await expect(entry(page, outside)).toHaveCount(0);
});

for (const [ratio, message] of [
  [0.8, "Você já usou 80% do limite de IA deste mês."],
  [1, "O limite de IA deste mês acabou."],
] as const) {
  test(`aviso de gastos em ${ratio * 100}%`, async ({ page }) => {
    await page.route("**/api/budget", (route) =>
      route.fulfill({
        json: { spent_usd: ratio * 10, limit_usd: 10, ratio, has_unknown_costs: false },
      }),
    );
    await login(page);
    await expect(page.getByText(message)).toBeVisible();
    await expect(page.getByRole("button", { name: "Guardar" })).toBeEnabled();
  });
}

test("demonstração não tem botões de escrita", async ({ page }) => {
  await page.route("**/api/session", (route) =>
    route.fulfill({ json: { authenticated: false, demo: true } }),
  );
  await page.route("**/api/entries?*", (route) =>
    route.fulfill({
      json: {
        total: 1,
        items: [{ id: 1, text: "fictícia", entry_date: "2026-03-12", status: "pronta" }],
      },
    }),
  );
  await page.route("**/api/budget", (route) =>
    route.fulfill({
      json: { spent_usd: 1, limit_usd: 10, ratio: 0.1, has_unknown_costs: false },
    }),
  );
  await page.goto("/");
  await expect(entry(page, "fictícia")).toBeVisible();
  await expect(page.getByRole("button", { name: "Perguntar" })).toBeVisible();
  for (const name of ["Guardar", "Editar", "Excluir", "Sair"]) {
    await expect(page.getByRole("button", { name })).toHaveCount(0);
  }
});

test("sessão expirada volta para o login", async ({ page, context }) => {
  await login(page);
  await context.clearCookies();
  await text(page).fill("não me perca");
  await page.getByRole("button", { name: "Guardar" }).click();
  await expect(page.getByLabel("Senha")).toBeVisible();
  await page.getByLabel("Senha").fill("senha-de-teste-123");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(text(page)).toHaveValue("não me perca");
});
