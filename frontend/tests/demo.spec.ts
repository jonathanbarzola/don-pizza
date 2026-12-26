import { expect, test } from "@playwright/test"

test.beforeEach(async ({ page }) => {
  if (process.env.TEST_API_PORT === "8100") {
    await page.route("**/api/v1/**", async (route) => {
      const url = new URL(route.request().url())
      url.port = "8100"
      await route.fulfill({ response: await route.fetch({ url: url.href }) })
    })
  }
})

test("Carta y simulador local", async ({ page }) => {
  await page.goto("http://127.0.0.1:3000")
  await page.getByRole("button", { name: "Ver carta" }).click()
  await expect(page.getByRole("dialog")).toContainText("Hawaiana")
  await page.getByRole("button", { name: "Cerrar", exact: true }).click()
  await page.setViewportSize({ width: 375, height: 812 })
  expect(await page.evaluate(() => document.body.scrollWidth)).toBeLessThanOrEqual(375)
})

for (const delivery of [true, false]) {
  const label = delivery ? "delivery" : "recojo"
  test("Azure · " + label + " y aceptación con datos ficticios", async ({ page }) => {
    test.skip(process.env.RUN_AZURE_E2E !== "1", "Requiere un deployment y genera consumo.")
    test.setTimeout(180000)
    await page.goto("http://127.0.0.1:3000")
    const customer = delivery ? "1" : "2"
    await page.locator('[data-contact="' + customer + '"]').click()
    const input = page.getByLabel("Mensaje", { exact: true })
    const log = page.getByRole("log")
    const last = log.locator(".bubble").last()
    const send = async (text: string) => {
      await input.fill(text)
      const posted = page.waitForResponse(
        (r) => r.url().endsWith("/simulator/messages") && r.request().method() === "POST",
      )
      await page.getByRole("button", { name: "Enviar", exact: true }).click()
      const response = await posted
      expect(response.ok(), await response.text()).toBeTruthy()
      await expect(log.locator(".customer").last()).toContainText(text)
      await expect(input).toBeEnabled()
    }
    if (delivery) {
      await send("Hola, somos cuatro personas y queremos comer pizza. ¿Qué opciones me recomiendas?")
      await expect(last).toContainText("8 tajadas")
      await send("Quiero una Hawaiana y una Vienesa")
      await expect(last).toContainText("57.80")
      await send("Agrega dos panes al ajo clásicos")
      await expect(last).toContainText("77.60")
      await send("Deja solo un pan al ajo clásico")
      await expect(last).toContainText("67.70")
      await send("Delivery a Calle Demo 123, Surco. Pago en efectivo.")
      await expect(last).toContainText("72.70")
      await expect(last).toContainText("Aviación")
    } else {
      await send("Una Hawaiana para recojo en Los Quechuas, pago en efectivo")
      await expect(last).toContainText("28.90")
      await expect(last).toContainText("Los Quechuas")
      await expect(last).toContainText("Envío S/ 0.00")
    }
    await page.getByRole("button", { name: "Confirmar pedido", exact: true }).click()
    await expect(last).toContainText("Esperamos la aceptación")
    const id = (await last.innerText()).match(/#[A-F0-9]{6}/)?.[0]
    expect(id).toBeTruthy()
    const order = page.getByRole("article").filter({ hasText: id! })
    await order.getByRole("button", { name: "Aceptar pedido", exact: true }).click()
    await expect(last).toContainText("en preparación")
    await order.getByRole("button", { name: "Marcar · Listo" }).click()
    if (delivery) await order.getByRole("button", { name: "Marcar · En camino" }).click()
    await order.getByRole("button", { name: "Marcar · Entregado" }).click()
    await expect(last).toContainText("Pedido entregado")
  })
}

test("En móvil se puede buscar, cambiar de cliente y consultar su pedido", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto("http://127.0.0.1:3000")
  await page.getByRole("button", { name: "Volver a conversaciones" }).click()
  await page.getByRole("searchbox").fill("Vale")
  await expect(page.locator(".contact")).toHaveCount(1)
  await page.locator(".contact").click()
  await expect(page.locator(".chat-head")).toContainText("Valeria")
  await page.getByRole("button", { name: "Pedido", exact: true }).click()
  await expect(page.locator(".receipt")).toBeVisible()
  await page.getByRole("button", { name: "Volver", exact: true }).click()
  await expect(page.getByRole("log")).toBeVisible()
  await page.getByRole("button", { name: "Pedidos" }).click()
  await expect(page.locator(".board")).toBeVisible()
  expect(await page.evaluate(() => document.body.scrollWidth)).toBeLessThanOrEqual(375)
})

test("El canal de WhatsApp no tiene controles de envío o confirmación del simulador", async ({ page }) => {
  await page.route("**/api/v1/workspace?*", async (route) => {
    const wa = { selection: "wa", id: "wa", name: "Contacto de prueba", channel: "whatsapp", paused: 0 }
    await route.fulfill({
      json: {
        contacts: [wa],
        messages: [],
        configured: true,
        usage: { tokens: 0, usd: "0" },
        orders: [],
        paused: false,
        cart: {
          id: "wa",
          items: [{ name: "Vienesa", qty: 1, price: "28.90", line_total: "28.90" }],
          subtotal: "28.90",
          total: "28.90",
          fee: "0.00",
          status: "PENDING_CONFIRMATION",
        },
      },
    })
  })
  await page.goto("http://127.0.0.1:3000")
  await page.locator(".contact").click()
  await expect(page.locator(".compose")).toContainText("WhatsApp")
  await expect(page.getByLabel("Mensaje", { exact: true })).toHaveCount(0)
  await expect(page.getByRole("button", { name: "Confirmar pedido" })).toHaveCount(0)
})
