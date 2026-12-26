# Don Pizza · Pedidos por WhatsApp

Demostración independiente de atención y venta conversacional para una pizzería en Lima. El cliente pide en español por WhatsApp o en el simulador. El agente consulta la carta, arma el carrito y pide confirmación. El local acepta o rechaza desde la misma consola y avanza el pedido hasta la entrega.

**[Empezar con Don Pizza](GETTING_STARTED.md)** · Guía para probar la demo compartida o instalar tu propia instancia desde cero.

![Consola de Don Pizza con un pedido de recojo ficticio, listo para confirmar](docs/simulador.png)

**Solo para pruebas.** Los precios de Rappi son referenciales. Las zonas, tarifas y preferencias de pago son simuladas. La aplicación no cobra ni registra pedidos en sistemas del restaurante. Consulta los [datos pendientes de validación](docs/business-validation.md).

El backend usa FastAPI, LangGraph, SQLite y Azure OpenAI. La interfaz usa Next.js, TypeScript y Tailwind. Puedes explorar la carta y ejecutar las pruebas locales sin credenciales.

## Preparación

La [guía de instalación](GETTING_STARTED.md) reúne los comandos y la configuración de todos los servicios. Cada desarrollador crea su propio `.env` con [la plantilla](.env.example).

| Quiero… | Ir a la guía |
| --- | --- |
| Probar el bot de un compañero desde mi teléfono | [Demo compartida](GETTING_STARTED.md#probar-la-demo-compartida) |
| Instalar el proyecto y probarlo en mi Mac | [Clonación y dependencias](GETTING_STARTED.md#1-preparar-el-proyecto) |
| Conversar con el agente local | [Azure OpenAI](GETTING_STARTED.md#2-configurar-azure-openai) |
| Conectar mi propio número de prueba | [Meta](GETTING_STARTED.md#4-crear-tu-entorno-de-meta) y [Cloudflare Tunnel](GETTING_STARTED.md#5-iniciar-el-webhook-y-cloudflare-tunnel) |

## Ejecución

[Arranca el simulador](GETTING_STARTED.md#3-abrir-el-simulador) y, si usas WhatsApp, [verifica el eco](GETTING_STARTED.md#6-verificar-el-callback-y-probar-el-eco) antes de [registrar tu primer pedido](GETTING_STARTED.md#7-activar-el-agente-y-registrar-el-primer-pedido). Usa datos ficticios y expón únicamente el puerto 8001 del webhook.

## Verificación

Consulta las [pruebas automatizadas](GETTING_STARTED.md#pruebas-automatizadas) y el [diagnóstico](GETTING_STARTED.md#diagnóstico).

## Referencias del proyecto

- [Guion comercial](docs/demo-script.md)
- [Datos por validar](docs/business-validation.md)
- [Decisiones y límites](ARCHITECTURE.md)
- [Backlog y estado de verificación](TASKS.md)

## Diseño local

La skill [Impeccable](https://github.com/pbakaus/impeccable/tree/baf94cc174f06237455ae511b7c0fff5ee38390f) está incluida en `.agents/skills/impeccable` con su licencia y avisos. El lanzador de macOS y Linux se adaptó para descargar el motor verificado y guardar sus ajustes en `.cache/` dentro del proyecto. No instala hooks ni modifica la configuración global. Es opcional para ejecutar la aplicación.

```sh
.agents/skills/impeccable/scripts/impeccable detect frontend/src
```
