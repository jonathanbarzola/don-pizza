# Don Pizza · De la instalación al primer pedido

Elige el recorrido según lo que quieras probar. Los comandos están pensados para macOS con Apple Silicon y zsh.

| Objetivo | Qué necesitas | Pasos |
| --- | --- | --- |
| Escribir al bot que ya tiene un compañero | Tu WhatsApp y su demo encendida | [Probar la demo compartida](#probar-la-demo-compartida) |
| Explorar la carta y ejecutar las pruebas locales | Una copia del repositorio | [1](#1-preparar-el-proyecto) y [3](#3-abrir-el-simulador) |
| Conversar en tu navegador | La copia local y acceso a Azure OpenAI | [1 a 3](#1-preparar-el-proyecto) |
| Recibir pedidos en tu propia instancia de WhatsApp | Lo anterior, una app de Meta con número de prueba y un túnel propio | [1 a 7](#1-preparar-el-proyecto) |
| Diagnosticar solo el transporte de WhatsApp | Backend, Meta y túnel. El eco funciona sin Azure | [1](#1-preparar-el-proyecto) y [4 a 6](#4-crear-tu-entorno-de-meta) |

¿Ya la instalaste? Consulta [cómo volver a iniciar la demo](#reiniciar-y-proteger-los-datos), el [diagnóstico](#diagnóstico) o las [pruebas automatizadas](#pruebas-automatizadas).

**Cada desarrollador crea su propio `.env` a partir de [`.env.example`](.env.example).** Nunca pidas ni envíes el de un compañero. Conserva también tus bases SQLite, registros y credenciales fuera de Git. Usa datos ficticios para los pedidos.

## Probar la demo compartida

1. Quien administra la demo abre **WhatsApp → API Setup** en [Meta Developers](https://developers.facebook.com/apps/). En **To / Para**, añade tu número como destinatario de prueba y completa la verificación de Meta contigo.
2. Con el webhook en modo `agent` y el túnel activos, escribe «Hola, somos cuatro. ¿Qué recomiendas?» al número de prueba que te indique.
3. Las respuestas y los pedidos aparecen en la instancia de tu compañero. Él puede consultar el historial desde su panel. El consumo de Azure corresponde a esa instancia.

Con esto basta para probar desde tu teléfono. Si quieres modificar el código y probar tus cambios, sigue el recorrido local.

## 1. Preparar el proyecto

Necesitas Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), Python 3.12, Node.js 22.13 o superior y npm. Si te faltan herramientas y utilizas [Homebrew](https://brew.sh/), instala las que necesites.

```sh
brew install git uv node
uv python install 3.12
```

Clona el repositorio una vez. Si ya lo tienes, abre una terminal en la carpeta `don-pizza` y empieza en `cp -n`.

```sh
git clone https://github.com/jonathanbarzola/don-pizza.git
cd don-pizza
cp -n .env.example .env
chmod 600 .env
git check-ignore .env
(cd backend && uv sync --frozen && uv run --frozen pytest -q)
(cd frontend && npm ci)
```

El comando `git check-ignore` debe imprimir `.env`. La copia con `-n` conserva un archivo existente. La primera instalación requiere conexión a PyPI y npm. En una copia limpia, Pytest usa respuestas simuladas y omite la prueba de Azure real. Si solo vas a probar el eco, puedes omitir la instalación del frontend.

Abre `.env` en tu editor. En macOS, `open -e .env` abre el archivo con TextEdit. Conserva las variables sin usar tal como aparecen en la plantilla.

**Los siguientes bloques se ejecutan desde la raíz de `don-pizza`.** Los paréntesis hacen que cada comando vuelva al directorio original al terminar. Mantén abiertos los procesos de servidor en terminales separadas.

## 2. Configurar Azure OpenAI

El agente usa la [Responses API de Azure OpenAI](https://learn.microsoft.com/azure/ai-foundry/openai/how-to/responses) con salida estructurada. La carta y las pruebas sin consumo se pueden usar con estas variables vacías.

### Elegir el recurso

- **Recurso del equipo.** Pide al responsable acceso de inferencia para tu identidad de Microsoft Entra en el recurso concreto, junto con la URL y el nombre del despliegue. En Azure OpenAI puede asignarse el rol [Cognitive Services OpenAI User](https://learn.microsoft.com/azure/ai-foundry/openai/how-to/role-based-access-control). Usa tu sesión de Azure CLI. Los costes y la cuota se comparten.
- **Recurso propio.** Comprueba en el [portal de Azure](https://portal.azure.com/) tu suscripción, crédito aplicable, [precios](https://azure.microsoft.com/pricing/details/cognitive-services/openai-service/) y [cuotas](https://learn.microsoft.com/azure/ai-foundry/openai/quotas-limits). Si hace falta, [crea un recurso de Azure OpenAI](https://learn.microsoft.com/azure/ai-foundry/openai/how-to/create-resource), elige grupo y región, y en [Foundry](https://ai.azure.com/) despliega un modelo compatible. En este proyecto se probó GPT-4.1 mini. Guarda el nombre que asignaste al despliegue y el endpoint del recurso.

### Configurar el acceso

Para usar tu identidad de Azure, instala la CLI si hace falta e inicia sesión con tu cuenta.

```sh
command -v az || brew install azure-cli
az login
```

Edita las líneas correspondientes en el `.env` de la raíz. Sustituye los valores de ejemplo por los de tu recurso.

```dotenv
AZURE_OPENAI_AUTH=azure_cli
AZURE_OPENAI_ENDPOINT=https://mi-recurso.openai.azure.com
AZURE_OPENAI_DEPLOYMENT=nombre-de-mi-despliegue
AZURE_OPENAI_API_KEY=
```

El endpoint debe ser la raíz HTTPS en `.openai.azure.com` o `.services.ai.azure.com`. El backend agrega `/openai/v1/`. Si tu recurso permite autenticación por clave, puedes omitir la CLI, cambiar `AZURE_OPENAI_AUTH` a `api_key` y guardar la clave de tu recurso en `AZURE_OPENAI_API_KEY`. El adaptador actual ignora `OPENAI_API_KEY`.

Ajusta `INPUT_USD_PER_MILLION` y `OUTPUT_USD_PER_MILLION` a tus tarifas. Los valores de ejemplo son ficticios. `DEMO_BUDGET_USD` limita la estimación por archivo SQLite. Una llamada fallida sin métricas reserva una estimación conservadora. Cambiar de base reinicia el contador y cada instalación lleva el suyo. Configura alertas en Azure para vigilar el gasto conjunto.

## 3. Abrir el simulador

Conserva `APP_ENV=development`, `DEMO_MODE=true`, `LLM_PROVIDER=azure_openai` y `MESSAGING_PROVIDER=simulator`, incluso si después habilitas WhatsApp. La API local crea el catálogo y tres clientes ficticios al arrancar. Para añadir dos pedidos entregados de ejemplo, ejecuta una sola vez `(cd backend && uv run --frozen python -m app.seed)` antes de iniciar los servidores y con la base vacía.

**Terminal 1 · API local**

```sh
(cd backend && uv run --frozen uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log)
```

**Terminal 2 · Consola**

```sh
(cd frontend && npm run dev)
```

Abre [el panel](http://127.0.0.1:3000) y pulsa **Ver carta**. En [el estado de la API](http://127.0.0.1:8000/api/v1/health), `azure_configured` verifica la configuración local. Para comprobar el acceso al modelo, selecciona a Lucía y envía «Somos cuatro y tenemos harta hambre, ¿qué sugieres?». Comprueba las recomendaciones, los precios y el consumo de tokens. Sin Azure, el envío permanece desactivado.

Si solo quieres el simulador, ya puedes seguir el [guion comercial](docs/demo-script.md). La API y la consola carecen de autenticación. **Mantén privados los puertos 8000 y 3000.**

## 4. Crear tu entorno de Meta

Para desarrollar en paralelo, usa tu propia app de Meta, una cuenta de WhatsApp Business (WABA) de prueba independiente, su número de prueba y tu propio callback. Cambiar el callback de la app compartida redirigiría sus eventos a tu máquina.

1. Regístrate en [Meta para desarrolladores](https://developers.facebook.com/async/registration/) y abre [Mis apps](https://developers.facebook.com/apps/). Crea una app con el caso de uso de WhatsApp y selecciona o crea el portafolio comercial de pruebas.
2. En **Casos de uso → WhatsApp → Personalizar**, abre **Inicio rápido** y luego **API Setup / Configuración de la API**. Conecta la cuenta de prueba. Comprueba qué número figura en **From / De**.
3. En **To / Para**, añade y verifica el teléfono personal que utilizarás. Genera un token temporal de acceso y envíate el mensaje de prueba desde Meta. Comprueba que llegó al teléfono. Esta prueba valida el envío desde Meta. En el paso 6 comprobarás la respuesta del backend.
4. Completa estas variables en tu `.env`. Sigue la [guía de inicio de Meta](https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started) si los menús aparecen con otros nombres.

| Variable | Valor |
| --- | --- |
| `WHATSAPP_MODE` | Empieza con `echo`. La plantilla trae `agent`, que usarás en el paso 7. |
| `WHATSAPP_ACCESS_TOKEN` | Token de acceso temporal de **API Setup**. Renueva este valor cuando caduque. |
| `WHATSAPP_PHONE_NUMBER_ID` | **Phone Number ID** del número emisor de prueba. Es un identificador distinto del número de teléfono. |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | ID de la cuenta de WhatsApp Business que contiene ese número. Es distinto del ID de la app y del portafolio. |
| `WHATSAPP_API_VERSION` | `v25.0` en la plantilla. La versión del evento que muestra el panel de webhooks se configura por separado. |
| `WHATSAPP_APP_SECRET` | **Configuración de la app → Básica → Clave secreta de la app**. El backend la usa para verificar las firmas de Meta. |
| `WHATSAPP_VERIFY_TOKEN` | Secreto aleatorio que tú eliges para verificar el callback. Usa un valor diferente del token de acceso y de la clave de la app. |

Para generar el Verify Token en macOS y copiarlo sin mostrarlo en la terminal, ejecuta el comando siguiente y pega el resultado en el valor de `WHATSAPP_VERIFY_TOKEN` de tu `.env`. Hazlo una sola vez.

```sh
openssl rand -hex 32 | tr -d '\n' | pbcopy
```

## 5. Iniciar el webhook y Cloudflare Tunnel

**Terminal 3 · Webhook de WhatsApp**

```sh
(cd backend && umask 077 && uv run --frozen uvicorn app.whatsapp.webhook:app --host 127.0.0.1 --port 8001 --no-access-log --no-proxy-headers)
```

Comprueba el aviso `WhatsApp worker ready: echo`. Usa un solo proceso para el webhook. En modo eco no necesitas las terminales 1 y 2.

**Terminal 4 · Túnel temporal**

```sh
command -v cloudflared || brew install cloudflared
cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8001
```

[Quick Tunnels de Cloudflare](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) proporciona una URL HTTPS temporal sin cuenta ni dominio propios. Copia el dominio que aparece en esta terminal y añade `/webhooks/whatsapp` sin barra final. Solo el puerto 8001 se publica. Mantén la computadora despierta y el túnel activo durante la prueba.

## 6. Verificar el callback y probar el eco

1. En tu app de Meta, abre **WhatsApp → Configuración → Webhooks**. Si se pide el objeto, selecciona **WhatsApp Business Account**.
2. En **Callback URL** coloca tu URL completa, por ejemplo `https://TU-DOMINIO.trycloudflare.com/webhooks/whatsapp`.
3. En **Verify Token** pega el mismo valor que guardaste en el paso 4. Si necesitas copiarlo otra vez, usa esta línea en una terminal libre desde la raíz.

```sh
(cd backend && uv run --frozen python -c 'from app.whatsapp.cloud import Settings; print(Settings.load().verifier, end="")') | pbcopy
```

4. Pulsa **Verificar y guardar**. Activa la suscripción al campo **messages** y guarda. El backend comprueba la [verificación GET y la firma de los POST](https://developers.facebook.com/docs/graph-api/webhooks/getting-started/). Los eventos de ejemplo con otros identificadores se descartan.
5. En una terminal libre, sustituye el dominio de ejemplo por el que obtuviste en el paso 5. La siguiente consulta únicamente lee la configuración de Graph y muestra estados agregados.

```sh
CALLBACK='https://TU-DOMINIO.trycloudflare.com/webhooks/whatsapp'
(cd backend && uv run --frozen python -m app.whatsapp.check "$CALLBACK")
```

Comprueba que el callback, el campo `messages`, el número en cuenta y la app en cuenta aparezcan en `True`. Si solo el último es `False`, comprueba que la WABA sea tu cuenta de prueba con un único número. Para [suscribir tu app a esa WABA](https://www.postman.com/meta/whatsapp-business-platform/request/c1ai24q/subscribe-to-your-waba), ejecuta lo siguiente en la misma terminal. Esta operación modifica la suscripción, requiere permisos de administración y conserva las otras apps.

```sh
(cd backend && uv run --frozen python -m app.whatsapp.check "$CALLBACK" --subscribe)
(cd backend && uv run --frozen python -m app.whatsapp.check "$CALLBACK")
```

Desde tu WhatsApp personal autorizado escribe **Hola** al número de prueba. Debes recibir **Eco: Hola**. Repite la consulta sin `--subscribe` para revisar los acuses. `accepted` indica que Graph aceptó el envío. `delivered` o `read` confirman la entrega. Verifica además el texto en tu teléfono.

## 7. Activar el agente y registrar el primer pedido

1. Completa los pasos 2 y 3 si comenzaste por el eco. Detén **solo la terminal 3** con Ctrl+C. Deja el túnel activo para conservar la URL.
2. Cambia `WHATSAPP_MODE=agent` en el `.env` y repite el comando del webhook del paso 5. Comprueba `WhatsApp worker ready: agent`. El agente procesa mensajes nuevos. Los ecos anteriores quedan fuera de su historial.
3. Envía los mensajes siguientes desde el teléfono, uno por turno. Los precios de esta demo son referencias de Rappi y las tarifas de envío son simuladas.

| Mensaje o acción | Resultado esperado |
| --- | --- |
| «Somos cuatro y tenemos harta hambre, ¿qué nos recomiendas?» | Opciones de la carta con cantidades y precios |
| «Quiero una Hawaiana y una Vienesa» | Subtotal de S/ 57.80 con la carta inicial |
| «Agrega un pan al ajo clásico. Recojo en Los Quechuas y pago en efectivo» | Resumen de S/ 67.70 sin envío |
| «Confirmo» después de revisar el resumen | Un solo pedido por aceptar en el [panel local](http://127.0.0.1:3000) |
| En el panel, **Aceptar pedido → Listo → Entregado** | Cambios de estado en la conversación. Comprueba los avisos en el teléfono. |

El panel se actualiza cada tres segundos. El cliente confirma desde WhatsApp y el operador acepta en el panel. Los avisos por cambio de estado se intentan dentro de las 24 horas posteriores al último mensaje firmado del cliente. Las conversaciones del simulador se mantienen separadas.

## Reiniciar y proteger los datos

- Para cerrar la demo, detén el túnel y luego los servidores con Ctrl+C. Al volver a iniciar, arranca [la API y la consola](#3-abrir-el-simulador). Si usas WhatsApp, conserva `WHATSAPP_MODE=agent`, arranca [el webhook y el túnel](#5-iniciar-el-webhook-y-cloudflare-tunnel) y [actualiza el callback en Meta](#6-verificar-el-callback-y-probar-el-eco) si cambió el dominio. En modo agente espera una recomendación al saludar.
- Las variables del proceso tienen prioridad sobre `.env`. Si cambias la cuenta de Azure, el despliegue o la base, reinicia los dos procesos de FastAPI. Si cambias el modo o el número emisor, reinicia el webhook. El webhook vuelve a leer el token de acceso de Meta del archivo en cada solicitud.
- SQLite guarda conversaciones, teléfonos de WhatsApp, pedidos y estado del agente en `backend/data/`. Azure recibe el mensaje, contexto reciente, catálogo y carrito. Evita datos bancarios, direcciones reales y cualquier dato personal innecesario. Mantén desactivados los logs de acceso, ya que la verificación GET incluye el token en la URL.
- Para un ensayo nuevo, detén ambos procesos de FastAPI y cambia `DATABASE_URL` en `.env` a `sqlite:///./data/ensayo-02.db`. Reinicia ambos con el mismo archivo. La base anterior se conserva y la cola de recepción de WhatsApp sigue siendo independiente.

## Diagnóstico

| Síntoma | Qué revisar |
| --- | --- |
| El panel abre pero no permite enviar | Comprueba el puerto 8000, el endpoint y el nombre del despliegue. Si usas CLI, revisa tu sesión con `az login` y reinicia la API. |
| El agente devuelve 503 | Revisa permisos, disponibilidad del modelo, compatibilidad con Responses y JSON Schema, cuota y presupuesto local. Se conserva el carrito. |
| Meta rechaza la verificación GET | Revisa dominio, ruta exacta, Verify Token y terminales 3 y 4. El token debe coincidir con el de tu `.env`. |
| POST 403 o 503 en el webhook | Un 403 indica una firma ausente o inválida. Revisa el App Secret de la misma app. Un 503 puede indicar que falta esa clave o que SQLite no pudo persistir el evento. Mantén activa la validación de firmas. |
| El mensaje no llega o falta respuesta | Verifica los cuatro indicadores del paso 6, la lista de destinatarios de prueba y el túnel. El error 190 de Graph indica que debes revisar la vigencia del token. Ante `unknown`, comprueba el teléfono antes de repetir el envío. |
| Sigue contestando el eco | Comprueba el modo que anuncia el proceso de la terminal 3 al iniciar. Reinícialo con `WHATSAPP_MODE=agent` y envía un mensaje nuevo. |

## Pruebas automatizadas

Desde la raíz, con las dependencias ya instaladas, ejecuta las comprobaciones locales. Detén el servidor de desarrollo de Next.js antes de compilar.

```sh
(cd backend && uv run --frozen pytest -q)
(cd frontend && npm run typecheck && npm run build)
(cd frontend && npx playwright install chromium)
```

Con las terminales 1 y 2 activas, ejecuta `(cd frontend && npm run test:e2e)` para probar la interfaz. Las pruebas siguientes son **opcionales y consumen tokens de Azure**.

```sh
(cd backend && RUN_AZURE_E2E=1 uv run --frozen pytest -q tests/test_whatsapp_agent.py)
(cd frontend && RUN_AZURE_E2E=1 npm run test:e2e)
```

La primera prueba usa una base temporal y simula Graph. La segunda registra un delivery y un recojo ficticios en el simulador. Usa una base de ensayo con Lucía y Diego sin pedidos activos. Para aislar los pedidos de Playwright, deja la consola abierta en el puerto 3000 y ejecuta estos comandos en dos terminales en lugar de la segunda prueba anterior.

```sh
# Terminal de la API de ensayo
(cd backend && DATABASE_URL=sqlite:///./data/playwright.db uv run --frozen uvicorn app.main:app --host 127.0.0.1 --port 8100 --no-access-log)
```

```sh
# Terminal de las pruebas con Azure
(cd frontend && TEST_API_PORT=8100 RUN_AZURE_E2E=1 npm run test:e2e)
```

Consulta el [guion de demo](docs/demo-script.md), los [datos comerciales por validar](docs/business-validation.md) y las [decisiones de arquitectura](ARCHITECTURE.md).
