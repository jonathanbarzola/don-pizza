# WhatsApp Cloud API · Agente de pedidos

Para conversar con el agente, configura `WHATSAPP_MODE=agent` en el .env de la raíz y [Azure OpenAI](azure-setup.md). Mantén `MESSAGING_PROVIDER=simulator` para la interfaz web. Arranca el webhook desde backend y comprueba el aviso `WhatsApp worker ready: agent`. Si necesitas diagnosticar solo el transporte, cambia a `WHATSAPP_MODE=echo` y reinicia el webhook. Si no se define el modo se conserva el eco del prototipo. Un fallo de Azure no activa el eco.

Envía «Hola, somos cuatro personas y queremos comer pizza. ¿Qué opciones me recomiendas?» al número de prueba. Espera opciones de la carta con cantidades y precios referenciales. Continúa con «Quiero una Hawaiana para recojo en Aviación, pago en efectivo». Revisa el resumen y responde «Confirmo» solo cuando estés de acuerdo. El pedido de prueba se verá en la bandeja local como WhatsApp y las últimas cuatro cifras. Pregunta por el estado después de la aceptación operativa. Los cambios de estado de pedidos de WhatsApp generan avisos al remitente de prueba si el último contacto firmado ocurrió hace menos de 24 horas. No se envían avisos para los clientes del simulador. El panel muestra la aceptación de Graph, no garantiza la entrega en el dispositivo.

Usa datos ficticios en el chat. El agente conserva en SQLite el teléfono, el historial y los pedidos de prueba. Envía a Azure el texto y el contexto reciente, sin incluir el teléfono del remitente como metadato. Los mensajes procesados por el eco no se reprocesan. La interfaz del simulador conserva sus conversaciones independientes.

## Variables

Se leen desde el archivo .env en la raíz, con prioridad para las variables del proceso. Mantén el archivo fuera de Git y con permisos 600. El modo, Azure y la base de datos se configuran al iniciar. Para cambiarlos, reinicia el proceso. Las credenciales de Meta se recargan desde el archivo en cada solicitud. No actives logs de acceso, depuración HTTP ni trazas de los payloads.

| Nombre | Valor que corresponde |
| --- | --- |
| WHATSAPP_MODE | agent para pedidos o echo para devolver el texto recibido |
| WHATSAPP_ACCESS_TOKEN | Token para enviar desde el número de prueba. Renovar cuando expire |
| WHATSAPP_PHONE_NUMBER_ID | Phone Number ID de la sección de pruebas |
| WHATSAPP_BUSINESS_ACCOUNT_ID | WhatsApp Business Account ID de esa misma sección |
| WHATSAPP_API_VERSION | v25.0 |
| WHATSAPP_APP_SECRET | Clave secreta de la misma aplicación de Meta, en Configuración de la app → Básica |
| WHATSAPP_VERIFY_TOKEN | Cadena privada elegida para verificar el callback, distinta de las otras credenciales |

## Arranque local

Desde la raíz, en una terminal:

```sh
cd backend
umask 077
uv sync --frozen
uv run --frozen uvicorn app.whatsapp.webhook:app --host 127.0.0.1 --port 8001 --no-access-log --no-proxy-headers
```

Usa un solo proceso. En otra terminal, instala cloudflared si hace falta e inicia el túnel.

```sh
command -v cloudflared || brew install cloudflared
cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8001
```

Copia el dominio HTTPS generado. Solo el puerto 8001 debe quedar público. Los puertos 3000 y 8000 pertenecen al simulador. Los [túneles rápidos de Cloudflare](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) son temporales. Actualiza la URL en el [panel de Meta](https://developers.facebook.com/docs/graph-api/reference/app/subscriptions/) cada vez que cambie y detén ambos procesos con Ctrl+C al acabar la prueba. No publiques logs del túnel, ya que el GET de verificación incluye el token en la URL.

## Configurar Meta

1. Abre [Mis apps](https://developers.facebook.com/apps/) y selecciona la aplicación de la que proceden el token y la clave secreta.
2. Busca **WhatsApp → Configuración → Webhooks**. Si hay un menú por casos de uso, abre **Casos de uso → WhatsApp → Personalizar → Configuración**. En la vista Webhooks el objeto es **WhatsApp Business Account**.
3. En **Callback URL**, pega el dominio público seguido de `/webhooks/whatsapp`, sin barra final. Verifica que no haya otro servicio usando ese callback antes de cambiarlo.
4. En **Verify Token**, pega el valor exacto de WHATSAPP_VERIFY_TOKEN. En macOS puedes copiarlo sin imprimirlo ejecutando desde la raíz:

```sh
(cd backend && uv run --frozen python -c 'from app.whatsapp.cloud import Settings; print(Settings.load().verifier,end="")') | pbcopy
```

5. Pulsa **Verificar y guardar**. En los campos del webhook, activa **messages** y guarda. El botón de prueba de Meta puede enviar IDs de ejemplo que el filtro del backend descarta.
6. Desde backend, sustituye el dominio de ejemplo por el real y verifica el estado. La comprobación consulta Graph sin mostrar credenciales.

```sh
CALLBACK='https://TU-DOMINIO.trycloudflare.com/webhooks/whatsapp'
uv run --frozen python -m app.whatsapp.check "$CALLBACK"
```

7. Si solo falta el vínculo con la cuenta, el siguiente comando permite agregar la app a la WABA de prueba. Esta acción habilita eventos de la cuenta para la app. Se ejecuta solo si coinciden el callback, el campo messages y el único número de prueba. Conserva las otras suscripciones. Requiere permisos de administración de WhatsApp.

```sh
uv run --frozen python -m app.whatsapp.check "$CALLBACK" --subscribe
```

8. Con los cuatro indicadores en True, envía «Hola» desde el WhatsApp personal autorizado. Repite la comprobación sin --subscribe. En modo agent debe llegar una recomendación de pizzas. En modo echo se recibe «Eco: Hola». El estado accepted indica que Graph aceptó el envío. Busca delivered o read para verificar la entrega. Confirma el texto en el teléfono. Los acuses de estado nunca generan otra respuesta.

## Diagnóstico

- GET 403 indica un modo, desafío o token inválido. La respuesta correcta es el desafío en texto plano.
- POST 403 indica firma ausente o distinta. POST 503 indica que falta el App Secret o no se pudo persistir el evento. No desactives la validación de firma.
- Sin eventos, revisa el dominio vigente, la app, el campo messages, el número y la vinculación WABA. Comprueba que la Mac esté despierta y que ambos procesos sigan vivos.
- Si Graph informa error 190, revisa la vigencia del Access Token. Si hay failed revisa el código numérico y el destinatario de prueba. Si hay unknown, revisa la conversación antes de enviar otro mensaje para evitar duplicados.
- `uv run --frozen pytest -q tests/test_whatsapp.py` usa transporte simulado y no envía mensajes.

- Para comprobar la ruta completa sin contactar teléfonos, ejecuta `uv run --frozen pytest -q tests/test_whatsapp_agent.py`. Con `RUN_AZURE_E2E=1` también se prueba una consulta real de Azure y un pedido en una base temporal, interceptando el envío a Meta. Consume tokens.

Consulta la documentación de Meta sobre [verificación y firmas](https://developers.facebook.com/docs/graph-api/webhooks/getting-started/), [Cloud API](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview) y [suscripción a la WABA](https://www.postman.com/meta/whatsapp-business-platform/request/c1ai24q/subscribe-to-your-waba).
