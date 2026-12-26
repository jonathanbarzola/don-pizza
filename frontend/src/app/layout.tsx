import "./globals.css"
import type { ReactNode } from "react"

export const metadata = { title: "Don Pizza · Simulador de pedidos" }
export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="es-PE">
      <body>{children}</body>
    </html>
  )
}
