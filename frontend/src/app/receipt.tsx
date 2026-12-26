import { useState } from "react"
import { Check, CreditCard, MapPin, ReceiptText, Store, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Basket, Order, branch, closed, day, shortId, statuses, time } from "./model"

const notices: Record<string, string> = {
  pending: "Aviso en cola",
  unknown: "Envío sin verificar",
  expired: "Ventana de atención cerrada",
  failed: "No se pudo enviar el aviso",
  accepted: "Aviso aceptado por Meta",
}

function Ticket({ basket: b }: { basket: Basket }) {
  return (
    <>
      <div className="lines">
        {b.items.map((i) => (
          <div className="line" key={i.name}>
            <span className="quantity">{i.qty}×</span>
            <div>
              {i.name}
              {i.qty > 1 && <small className="block">S/ {i.price} c/u</small>}
            </div>
            <span>S/ {i.line_total}</span>
          </div>
        ))}
      </div>
      <div className="sums">
        <div className="row">
          <span>Subtotal</span>
          <span>S/ {b.subtotal}</span>
        </div>
        <div className="row">
          <span>Envío</span>
          <span>{!b.mode || (b.mode === "delivery" && !b.branch) ? "Por definir" : "S/ " + b.fee}</span>
        </div>
        <div className="row total">
          <span>Total</span>
          <span>S/ {b.total}</span>
        </div>
      </div>
      <dl className="details">
        <div>
          <dt>
            <Store />
            Sede
          </dt>
          <dd>{branch(b.branch)}</dd>
        </div>
        <div>
          <dt>
            <MapPin />
            Entrega
          </dt>
          <dd>
            {!b.mode ? "Por definir" : b.mode === "delivery" ? "Delivery" : "Recojo en tienda"}
            {b.address && <small className="block">{b.address}</small>}
          </dd>
        </div>
        <div>
          <dt>
            <CreditCard />
            Pago
          </dt>
          <dd>{b.payment ? b.payment[0].toUpperCase() + b.payment.slice(1) : "Por definir"}</dd>
        </div>
      </dl>
    </>
  )
}

type Props = {
  order?: Order
  cart: Basket
  busy: boolean
  blocked: boolean
  whatsapp: boolean
  inList: boolean
  change: (o: Order, status: string, reason?: string) => void
  confirm: () => void
  back: () => void
  openChat: () => void
}

export default function Receipt({
  order: o,
  cart,
  busy,
  blocked,
  whatsapp,
  inList,
  change,
  confirm,
  back,
  openChat,
}: Props) {
  const [reject, setReject] = useState(false)
  const [reason, setReason] = useState("")
  const b = o ?? cart
  const next =
    b.status === "CONFIRMED"
      ? "PREPARING"
      : b.status === "PREPARING"
        ? "READY"
        : b.status === "READY" && b.mode === "delivery"
          ? "OUT_FOR_DELIVERY"
          : "DELIVERED"
  return (
    <aside className="receipt" aria-label="Detalle del pedido">
      <div className="row panel-head">
        <h2>{o ? "Pedido " + shortId(o) : "Pedido actual"}</h2>
        <button className="mobile icon" aria-label="Volver" onClick={back}>
          <X />
        </button>
      </div>
      {!b.items.length ? (
        <div className="empty">
          <ReceiptText size={34} strokeWidth={1.35} />
          <strong>Carrito vacío</strong>
          <p>Los productos que elija el cliente aparecerán aquí.</p>
        </div>
      ) : (
        <article>
          <div className="stripe" aria-hidden="true" />
          <div className="row summary">
            <strong>{o ? shortId(o) : "Carrito"}</strong>
            <span className={"state " + b.status}>{statuses[b.status]}</span>
          </div>
          {o && (
            <small>
              {o.name} · {day(o.created)}, {time(o.created)}
            </small>
          )}
          <Ticket basket={b} />
          {!o &&
            b.status === "PENDING_CONFIRMATION" &&
            (whatsapp ? (
              <p>Falta la confirmación por WhatsApp.</p>
            ) : (
              <Button className="w-full" disabled={blocked} onClick={confirm}>
                Confirmar pedido
              </Button>
            ))}
          {o && !closed(o) && (
            <>
              {whatsapp && (
                <small className="block mb-3">
                  Al cambiar el estado se intentará avisar por WhatsApp dentro de las 24 h de atención.
                </small>
              )}
              {reject ? (
                <form
                  onSubmit={(e) => {
                    e.preventDefault()
                    change(o, "CANCELLED", reason)
                  }}
                >
                  <label>
                    Motivo del rechazo
                    <input
                      required
                      maxLength={150}
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                    />
                  </label>
                  <Button className="w-full" disabled={busy || !reason.trim()} variant="destructive">
                    Confirmar rechazo
                  </Button>
                  <button className="text-action" type="button" onClick={() => setReject(false)}>
                    Volver
                  </button>
                </form>
              ) : (
                <>
                  <Button className="w-full" disabled={busy} onClick={() => change(o, next)}>
                    <Check size={17} />
                    {next === "PREPARING" ? "Aceptar pedido" : "Marcar · " + statuses[next]}
                  </Button>
                  {o.status === "CONFIRMED" && (
                    <button className="text-action reject" disabled={busy} onClick={() => setReject(true)}>
                      Rechazar
                    </button>
                  )}
                </>
              )}
            </>
          )}
          {o?.notice && <small className="block mt-3">{notices[o.notice]}</small>}
          {inList && (
            <button className="text-action" onClick={openChat}>
              Ver conversación
            </button>
          )}
        </article>
      )}
      <p className="disclaimer">
        Precios referenciales de Rappi.
        <br />
        Cobertura y tarifas de envío simuladas.
      </p>
    </aside>
  )
}
