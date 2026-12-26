export type Basket = {
  id: string
  items: { name: string; qty: number; price: string; line_total: string }[]
  subtotal: string
  fee: string
  total: string
  mode: string | null
  address: string | null
  branch: string | null
  payment: string | null
  status: string
  revision: number
}
export type Order = Basket & {
  name: string
  created: string
  channel: string
  conversation_id: string
  notice: string | null
}
export type Contact = {
  selection: string
  id: string | null
  name: string
  channel: string | null
  paused: number
  preview: string | null
  created: string | null
}
export type Workspace = {
  contacts: Contact[]
  messages: { seq: number; role: string; body: string; created: string }[]
  cart: Basket
  orders: Order[]
  configured: boolean
  paused: boolean
  usage: { tokens: number; usd: string }
}
export type Product = { id: string; category: string; name: string; price: string; detail: string }
export const statuses: Record<string, string> = {
  DRAFT: "En carrito",
  PENDING_CONFIRMATION: "Por confirmar",
  CONFIRMED: "Por aceptar",
  PREPARING: "En preparación",
  READY: "Listo",
  OUT_FOR_DELIVERY: "En camino",
  DELIVERED: "Entregado",
  CANCELLED: "Rechazado",
}
export const closed = (o: Order) => ["CANCELLED", "DELIVERED"].includes(o.status)
export const branch = (id: string | null) =>
  id === "olimpo" ? "Los Quechuas" : id === "aviacion" ? "Aviación" : "Por definir"
export const shortId = (o: Order) => "#" + o.id.slice(0, 6).toUpperCase()
const clock = new Intl.DateTimeFormat("es-PE", {
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
  timeZone: "America/Lima",
})
const date = new Intl.DateTimeFormat("es-PE", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "America/Lima",
})
export const time = (value: string) => clock.format(new Date(value))
export const day = (value: string) =>
  date.format(new Date(value)) === date.format(new Date()) ? "Hoy" : date.format(new Date(value))

export async function api<T>(path: string, body?: object, method = "POST"): Promise<T> {
  const response = await fetch(
    "/api/v1/" + path,
    body
      ? { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
      : { cache: "no-store" },
  )
  const data = await response.json().catch(() => null)
  if (!response.ok || !data)
    throw Error(typeof data?.detail === "string" ? data.detail : "No se pudo conectar con la API local.")
  return data
}
