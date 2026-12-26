# Don Pizza · Pedidos por WhatsApp

Demostración independiente de atención y venta conversacional para una pizzería en Lima. El cliente pide en español por WhatsApp o en el simulador. El agente consulta la carta, arma el carrito y pide confirmación. El local acepta o rechaza desde la misma consola y avanza el pedido hasta la entrega.

![Consola de Don Pizza con un pedido de recojo ficticio, listo para confirmar](docs/simulador.png)

**Solo para pruebas.** Los precios de Rappi son referenciales. Las zonas, tarifas y preferencias de pago son simuladas. La aplicación no cobra ni registra pedidos en sistemas del restaurante. Consulta los [datos pendientes de validación](docs/business-validation.md).

El backend usa FastAPI, LangGraph, SQLite y Azure OpenAI. La interfaz usa Next.js, TypeScript y Tailwind. El [webhook de WhatsApp](docs/whatsapp.md) es opcional y escucha en el puerto 8001. Para conversar hace falta un despliegue de Azure OpenAI. Las pruebas locales sin consumo inyectan un proveedor de prueba.

**Usa únicamente datos ficticios.** Azure recibe el texto, los últimos ocho mensajes, el carrito y el catálogo de prueba. SQLite guarda el historial, los pedidos y los checkpoints en el equipo. La API local no tiene autenticación. No expongas la API ni Next.js a internet.

## Preparación

Requiere Python 3.12, uv, Node.js 22.13+ y npm. Ejecuta desde la raíz del proyecto. El archivo .env se carga desde esa raíz.

```sh
cp -n .env.example .env
chmod 600 .env
cd backend
uv sync --frozen
cd ../frontend
npm ci
```

La primera instalación necesita conectividad a PyPI y npm. Los archivos uv.lock y package-lock.json fijan las versiones probadas.

Configura [Azure OpenAI](docs/azure-setup.md) antes de conversar. La aplicación permite consultar el catálogo sin credenciales y desactiva el envío mientras falte configuración. El estado «configurado» solo comprueba las variables locales. La primera consulta real comprueba el acceso al modelo.

## Ejecución

En una terminal desde la raíz, inicia la API con un solo proceso.

```sh
cd backend
# Opcional en una base vacía, antes de iniciar la API
uv run python -m app.seed
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

La API crea la base y carga el catálogo y tres clientes automáticamente. El comando opcional agrega dos pedidos de prueba ya entregados y se detiene sin cambiar el historial si existen mensajes.

En otra terminal desde la raíz, inicia el frontend.

```sh
cd frontend
npm run dev
```

Abre [el simulador](http://127.0.0.1:3000). Comprueba [el estado del backend](http://127.0.0.1:8000/api/v1/health). Next.js reenvía las consultas de /api/v1 a la API en 127.0.0.1. Usa el puerto 3000. La bandeja consulta cambios cada tres segundos.

Para un ensayo nuevo, detén la API y reiníciala con `DATABASE_URL=sqlite:///./data/ensayo-02.db uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log` desde backend. Conserva el archivo anterior. Cada base contabiliza su propio gasto estimado, así que revisa el total en Azure antes de repetir ensayos.

## Verificación

```sh
cd backend
uv run pytest -q
cd ../frontend
npm run typecheck
npm run build
npx playwright install chromium
# Con ambos servidores ejecutándose
npm run test:e2e
```

La suite Pytest usa un proveedor de prueba inyectado en memoria para verificar FastAPI y LangGraph sin consumir crédito. Las pruebas de navegación, carta y aislamiento de canales no requieren claves. Para los dos recorridos Playwright con IA real, usa una base de demo con Lucía y Diego libres de pedidos activos y ejecuta `RUN_AZURE_E2E=1 npm run test:e2e` en frontend. Esto genera consumo y registra un delivery y un recojo ficticios. Si compartes el despliegue, ambas aplicaciones usan la misma cuota de inferencia. No ejecutes el build al mismo tiempo que el servidor de desarrollo.

Para probar Playwright con otra base, inicia una segunda API con una DATABASE_URL distinta en 127.0.0.1 y puerto 8100. Define `TEST_API_PORT=8100` al ejecutar Playwright.

Para comprobar únicamente el dominio y SQLite con Python 3.12 y Pydantic 2 disponibles, ejecuta desde backend `python -m unittest discover -s tests -p 'test_orders.py' -v`.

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
