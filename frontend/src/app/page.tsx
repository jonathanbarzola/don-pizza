"use client"

import { Fragment, useCallback, useEffect, useRef, useState } from "react"
import {
  ArrowLeft,
  ArrowUp,
  BookOpen,
  ChevronRight,
  CircleAlert,
  MessageCircle,
  MessagesSquare,
  Pizza,
  ReceiptText,
  Search,
  X,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  api,
  branch,
  closed,
  Contact,
  day,
  Order,
  Product,
  shortId,
  statuses,
  time,
  Workspace,
} from "./model"
import Receipt from "./receipt"

const examples = [
  ["Recomendar para cuatro", "Hola, somos cuatro y tenemos harta hambre. ¿Qué nos recomiendas?"],
  ["Pedir dos pizzas", "Quiero una Hawaiana y una Vienesa"],
  ["Consultar cobertura", "¿A qué distritos hacen delivery?"],
]

function Menu({ products, close }: { products: Product[]; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const [category, set] = useState("Todo")
  useEffect(() => {
    ref.current?.showModal()
  }, [])
  return (
    <dialog
      aria-label="Carta"
      ref={ref}
      onClose={close}
      onClick={(e) => {
        if (e.target === ref.current) ref.current?.close()
      }}
    >
      <div className="menu">
        <div className="row">
          <h2>Carta de Don Pizza</h2>
          <button aria-label="Cerrar" className="icon" onClick={() => ref.current?.close()}>
            <X />
          </button>
        </div>
        <p>Precios de referencia de Rappi Olimpo · Ingredientes por validar</p>
        <div className="filters">
          {["Todo", ...new Set(products.map((p) => p.category))].map((c) => (
            <button key={c} aria-pressed={category === c} onClick={() => set(c)}>
              {c}
            </button>
          ))}
        </div>
        <div className="products">
          {products
            .filter((p) => category === "Todo" || category === p.category)
            .map((p) => (
              <div className="product" key={p.id}>
                <div className="row">
                  <strong>{p.name}</strong>
                  <strong>S/ {p.price}</strong>
                </div>
                <p>{p.detail}</p>
              </div>
            ))}
        </div>
      </div>
    </dialog>
  )
}

function Avatar({ contact: c }: { contact: Contact }) {
  return (
    <span className={"avatar color" + (c.channel === "whatsapp" ? "WA" : c.selection)} aria-hidden="true">
      {c.channel === "whatsapp" ? <MessageCircle size={20} /> : c.name[0]}
    </span>
  )
}

function OrderList({
  orders,
  select,
  current,
}: {
  orders: Order[]
  select: (o: Order) => void
  current?: string
}) {
  const [filter, set] = useState("Todos")
  const list = [...orders.filter((o) => !closed(o)), ...orders.filter(closed)].filter(
    (o) => filter === "Todos" || (filter === "Finalizados" ? closed(o) : !closed(o)),
  )
  return (
    <section className="board">
      <h1>Pedidos</h1>
      <div className="filters">
        {["Todos", "Activos", "Finalizados"].map((f) => (
          <button key={f} aria-pressed={filter === f} onClick={() => set(f)}>
            {f}
          </button>
        ))}
      </div>
      {!list.length && <p className="empty">No hay pedidos en esta vista.</p>}
      {list.map((o) => (
        <button key={o.id} className="order-row" aria-pressed={current === o.id} onClick={() => select(o)}>
          <div>
            <strong>
              {shortId(o)} · {o.name}
            </strong>
            <small>
              {day(o.created)}, {time(o.created)} · {o.channel === "whatsapp" ? "WhatsApp" : "Simulador"}
            </small>
          </div>
          <div>
            {branch(o.branch)}
            <small>{o.mode === "delivery" ? "Delivery" : "Recojo"}</small>
          </div>
          <span className={"state " + o.status}>{statuses[o.status]}</span>
          <strong>S/ {o.total}</strong>
        </button>
      ))}
    </section>
  )
}

export default function Page() {
  const [selection, setSelection] = useState("1")
  const [data, setData] = useState<Workspace>()
  const [menu, setMenu] = useState<Product[]>()
  const [text, setText] = useState("")
  const [pending, setPending] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [offline, setOffline] = useState(false)
  const [query, setQuery] = useState("")
  const [screen, setScreen] = useState<"inbox" | "chat" | "board" | "ticket">("chat")
  const [orderId, setOrderId] = useState<string>()
  const [inList, setList] = useState(false)
  const log = useRef<HTMLDivElement>(null)
  const request = useRef(0)
  const retry = useRef({ text: "", id: "" })
  const refresh = useCallback(async () => {
    const n = ++request.current
    try {
      const state = await api<Workspace>("workspace?selected=" + encodeURIComponent(selection))
      if (n === request.current) {
        setData(state)
        setOffline(false)
      }
    } catch {
      if (n === request.current) setOffline(true)
    }
  }, [selection])
  useEffect(() => {
    void refresh()
    const interval = setInterval(refresh, 3000)
    return () => {
      request.current++
      clearInterval(interval)
    }
  }, [refresh])
  const contacts = data?.contacts ?? []
  const contact = contacts.find((c) => c.selection === selection)
  const whatsapp = contact?.channel === "whatsapp"
  const ready = data && data.cart.id === contact?.id
  const messages = ready ? data.messages : []
  const last = messages.at(-1)
  const orders = data?.orders ?? []
  const active = orders.filter((o) => !closed(o))
  const selectedOrder = inList
    ? (orders.find((o) => o.id === orderId) ?? active[0] ?? orders[0])
    : data?.cart.items.length
      ? undefined
      : orders.find((o) => o.conversation_id === contact?.id)
  const blocked = busy || !data?.configured || !ready || offline || data.paused
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight
  }, [last?.seq, pending, selection, inList, screen])
  function choose(id: string, oid?: string) {
    if (busy) return
    if (id !== selection) {
      request.current++
      setSelection(id)
      setText("")
      setError("")
      retry.current = { text: "", id: "" }
    }
    setList(!!oid)
    setScreen(oid ? "ticket" : "chat")
    setOrderId(oid)
  }
  function openOrders() {
    setOrderId(undefined)
    setScreen("board")
    setList(true)
  }
  function openChat() {
    if (inList && selectedOrder) {
      const c = contacts.find((c) => c.id === selectedOrder.conversation_id)
      if (c) choose(c.selection)
    } else {
      setList(false)
      setScreen("inbox")
    }
  }
  async function run(task: () => Promise<unknown>) {
    setBusy(true)
    setError("")
    try {
      await task()
      await refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : "Vuelve a intentarlo.")
    } finally {
      setBusy(false)
      setPending("")
    }
  }
  function send(value: string) {
    const msg = value.trim()
    if (!msg || blocked || whatsapp) return
    if (retry.current.text !== msg) retry.current = { text: msg, id: crypto.randomUUID() }
    setPending(msg)
    setText(msg)
    void run(async () => {
      await api("simulator/messages", {
        event_id: retry.current.id,
        phone: "+5100000000" + selection,
        text: msg,
        revision: data.cart.revision,
      })
      retry.current = { text: "", id: "" }
      setText("")
    })
  }
  function change(o: Order, status: string, reason = "") {
    void run(() => api("orders/" + o.id + "/status", { status, reason }, "PATCH"))
  }
  const visibleContacts = contacts.filter((c) =>
    (c.name + " " + (c.channel || "simulator"))
      .toLocaleLowerCase()
      .includes(query.trim().toLocaleLowerCase()),
  )
  return (
    <>
      <header>
        <div className="brand">
          <Pizza strokeWidth={2.3} />
          Don Pizza
        </div>
        <nav>
          <button
            aria-pressed={!inList}
            disabled={busy}
            onClick={() => {
              setList(false)
              setScreen("inbox")
            }}
          >
            <MessagesSquare />
            Conversaciones
          </button>
          <button aria-pressed={inList} disabled={busy} onClick={openOrders}>
            <ReceiptText />
            Pedidos{active.length > 0 && <b>{active.length}</b>}
          </button>
        </nav>
        <div className="tools">
          <span className="demo">Modo demo</span>
          <button
            className="book"
            disabled={busy || !data}
            onClick={() =>
              run(async () => {
                setMenu(
                  await api<Product[]>(
                    "catalog?branch=" + (selectedOrder?.branch || data?.cart.branch || "olimpo"),
                  ),
                )
              })
            }
          >
            <BookOpen />
            Ver carta
          </button>
        </div>
      </header>
      {(error || offline || data?.configured === false) && (
        <div className="warning" role="alert">
          <CircleAlert size={18} />
          {error ||
            (offline
              ? "No hay conexión con la API local. Reintentando…"
              : "Falta configurar Azure OpenAI. Puedes explorar la carta y los pedidos.")}
          {error && (
            <button aria-label="Cerrar aviso" onClick={() => setError("")}>
              <X size={18} />
            </button>
          )}
        </div>
      )}
      <main className={"workspace show-" + screen + (inList ? " listing" : "")}>
        {inList ? (
          <OrderList
            orders={orders}
            current={selectedOrder?.id}
            select={(o) => {
              const c = contacts.find((c) => c.id === o.conversation_id)
              if (c) choose(c.selection, o.id)
            }}
          />
        ) : (
          <>
            <section className="inbox">
              <div className="panel-head">
                <h1>Conversaciones</h1>
              </div>
              <label className="search">
                <Search size={17} />
                <input
                  type="search"
                  aria-label="Buscar conversación"
                  placeholder="Buscar conversación"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </label>
              <div className="contacts">
                {visibleContacts.map((c) => (
                  <button
                    key={c.selection}
                    data-contact={c.selection}
                    className="contact"
                    aria-pressed={selection === c.selection}
                    disabled={busy}
                    onClick={() => choose(c.selection)}
                  >
                    <Avatar contact={c} />
                    <div className="min-w-0">
                      <div className="row">
                        <strong>{c.name}</strong>
                        {c.created && (
                          <time>{day(c.created) === "Hoy" ? time(c.created) : day(c.created)}</time>
                        )}
                      </div>
                      <div className="truncate">{c.preview || "Iniciar conversación"}</div>
                      <small className={c.paused ? "paused" : c.channel === "whatsapp" ? "live" : ""}>
                        {c.paused ? "Atención humana" : c.channel === "whatsapp" ? "WhatsApp" : "Simulador"}
                      </small>
                    </div>
                  </button>
                ))}
                {data && !visibleContacts.length && <p className="empty">Sin coincidencias</p>}
              </div>
              {data && (
                <footer>
                  <span>Consumo estimado</span>
                  <strong>USD {data.usage.usd}</strong>
                  <small>{data.usage.tokens.toLocaleString("es-PE")} tokens · Azure OpenAI</small>
                </footer>
              )}
            </section>
            <section className="chat">
              <div className="chat-head">
                <button
                  className="mobile icon"
                  aria-label="Volver a conversaciones"
                  onClick={() => setScreen("inbox")}
                >
                  <ArrowLeft />
                </button>
                {contact && (
                  <>
                    <Avatar contact={contact} />
                    <div>
                      <h2>{contact.name}</h2>
                      <small>
                        {whatsapp ? "WhatsApp" : "Simulador"} ·{" "}
                        {data?.paused
                          ? "Agente en pausa"
                          : data?.configured && !offline
                            ? "Agente activo"
                            : "Sin conexión"}
                      </small>
                    </div>
                  </>
                )}
                <button className="mobile book ml-auto" disabled={!ready} onClick={() => setScreen("ticket")}>
                  <ReceiptText />
                  Pedido
                </button>
              </div>
              <div className="messages" role="log" ref={log}>
                {!messages.length && ready && !pending && (
                  <div className="welcome">
                    <Pizza size={52} strokeWidth={1.5} />
                    <h2>¿Qué se te antoja?</h2>
                    <p>Escribe como {contact.name} o prueba una de estas opciones.</p>
                    {!whatsapp &&
                      examples.map(([title, msg]) => (
                        <button disabled={blocked} key={title} onClick={() => send(msg)}>
                          {title}
                          <ChevronRight size={17} />
                        </button>
                      ))}
                  </div>
                )}
                {messages.map((m, i) => (
                  <Fragment key={m.seq}>
                    {(i === 0 || day(m.created) !== day(messages[i - 1].created)) && (
                      <div className="day">{day(m.created)}</div>
                    )}
                    <div className={"bubble " + m.role}>
                      {m.role === "assistant" && <strong>Don Pizza</strong>}
                      {m.body.replaceAll("S/ ", "S/\u00a0")}
                      <time>{time(m.created)}</time>
                    </div>
                  </Fragment>
                ))}
                {pending && <div role="status">Don Pizza está escribiendo…</div>}
              </div>
              {ready && (
                <div className="compose">
                  {data.paused ? (
                    <Button
                      disabled={busy}
                      onClick={() => run(() => api("conversations/" + data.cart.id + "/resume", {}))}
                    >
                      Reanudar agente
                    </Button>
                  ) : whatsapp ? (
                    <p>Vista de WhatsApp · Escribe desde tu teléfono para continuar.</p>
                  ) : (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault()
                        send(text)
                      }}
                    >
                      <input
                        aria-label="Mensaje"
                        maxLength={800}
                        disabled={blocked}
                        placeholder={"Escribe como " + contact.name + "…"}
                        value={text}
                        onChange={(e) => setText(e.target.value)}
                      />
                      <Button className="send" disabled={blocked || !text.trim()} aria-label="Enviar">
                        <ArrowUp size={20} />
                      </Button>
                    </form>
                  )}
                </div>
              )}
            </section>
          </>
        )}
        {data && (inList ? selectedOrder : ready) ? (
          <Receipt
            key={selectedOrder?.id ?? selection}
            order={selectedOrder}
            cart={data.cart}
            busy={busy || offline}
            blocked={!!blocked}
            whatsapp={selectedOrder ? selectedOrder.channel === "whatsapp" : whatsapp}
            inList={inList}
            confirm={() => send("Confirmo")}
            change={change}
            openChat={openChat}
            back={() => setScreen(inList ? "board" : "chat")}
          />
        ) : (
          <aside className="receipt">
            <div className="empty">
              {inList ? "Selecciona un pedido" : offline ? "Sin conexión" : "Cargando…"}
            </div>
          </aside>
        )}
      </main>
      {menu && <Menu products={menu} close={() => setMenu(undefined)} />}
    </>
  )
}
