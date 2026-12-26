# Decisiones · Don Pizza

## Límites del monolito
Next.js presenta el simulador y la bandeja. FastAPI recibe texto normalizado, valida la identidad de demo y delega en un único grafo LangGraph. El dominio resuelve las acciones tipadas y calcula PEN con Decimal. SQLite conserva céntimos enteros y fechas UTC. La vista usa America/Lima. Los precios salen exclusivamente del catálogo. No hay pagos, RAG ni envío al restaurante.

Cada conversación se identifica por negocio, canal y teléfono normalizado. Su UUID sirve de thread_id y de correlación en logs. Business es fijo por proceso. Los clientes, sedes y conversaciones pertenecen al negocio. Las líneas y los mensajes quedan ligados por sus padres. No exponer este entorno local como SaaS. Antes de habilitar otro negocio se requieren autorización, aislamiento efectivo en consultas y pruebas de límites.

## Persistencia y fallos
SQLAlchemy administra las conexiones SQLite. Migraciones SQL versionadas y transaccionales en el arranque. Un proceso local serializa los turnos del simulador y los cambios operativos. Otro procesa los mensajes de WhatsApp en serie con hilos de conversación separados. La consulta a Azure ocurre sin transacción de escritura de pedido. Cada operación de negocio, el historial y la deduplicación se guardan juntos. En reintentos se consulta primero el mensaje persistido. El checkpointer SQLite separado mantiene el hilo del grafo, mientras el historial y el carrito en la base comercial son autoritativos tras interrupciones. Antes de escalar a varios workers se requieren cola particionada por conversación y control de concurrencia por versión en servidor.

## Autoridad de las herramientas
Azure interpreta texto en una llamada estructurada con acciones limitadas. El servidor valida identificadores, cantidades, zonas y precondiciones, y presenta datos comerciales con plantillas breves. El modelo carece de permiso de confirmación. La confirmación exige una frase exacta y la revisión vigente del resumen. Los cambios invalidan el resumen. El carrito en edición representa DRAFT. El resumen crea una instantánea PENDING_CONFIRMATION. CONFIRMED espera al operador. Aceptar registra accepted_at y PREPARING. Los cambios después de confirmar se derivan. El rechazo registra motivo y CANCELLED. Un pedido cerrado conserva su detalle.

## Costos y privacidad
El adaptador Azure usa Responses v1, store=false, contexto acotado, sin herramientas externas ni reintentos automáticos. Solo se admiten datos ficticios. Se registra uso agregado sin prompts. El límite estimado del proceso de demo depende de tarifas de entrada y salida configuradas y del archivo local de consumo. No reemplaza controles de Azure. Nunca reutilizar la base demo en producción. El adaptador de WhatsApp usa el mismo catálogo y conserva la identidad de los participantes del canal de prueba en la base local.

## Interfaces locales

- GET /api/v1/health y GET /api/v1/catalog?branch=olimpo.
- GET /api/v1/simulator/{customer} devuelve mensajes, carrito, pedidos y consumo. Los clientes de prueba se seleccionan con 1, 2 o 3. POST /api/v1/simulator/{customer}/resume reactiva el agente.
- POST /api/v1/simulator/messages recibe phone, event_id, text y revision. El ID se conserva al reintentar. Para confirmar se debe enviar la revisión del resumen vigente.
- GET /api/v1/orders y GET /api/v1/orders/{id} muestran los pedidos registrados. PATCH /api/v1/orders/{id}/status recibe status y reason. PREPARING equivale a aceptar y CANCELLED a rechazar con motivo.
- Las cantidades son enteras. Importes de salida en PEN con dos decimales. Las herramientas internas usan céntimos. El servidor calcula también el importe por línea.
- Un estado incompatible devuelve HTTP 409. Datos inválidos devuelven 422. Configuración ausente, presupuesto agotado o error del proveedor devuelven 503. Las ambigüedades comerciales se resuelven conversando.

## Decisiones de la primera entrega

Se usan migraciones SQL numeradas con PRAGMA user_version en el único motor soportado, en lugar de incorporar Alembic por ahora. Los archivos se ejecutan una vez y en orden. El adaptador de persistencia usa conexiones SQLite administradas por SQLAlchemy. La primera versión tiene un solo turno de inferencia por mensaje libre, seguido de un nodo que despacha las herramientas locales. El grafo conserva una ventana de ocho mensajes y la refresca si cambia el historial externo. Solo la confirmación exacta y los duplicados evitan la inferencia. El adaptador de Meta reutiliza el grafo y las herramientas del simulador.

## Fase 2 · Canal de WhatsApp

La aplicación FastAPI de WhatsApp corre en el mismo paquete que el simulador, con un punto de entrada separado para publicar únicamente GET y POST /webhooks/whatsapp. WHATSAPP_MODE selecciona el agente o el eco de diagnóstico. Solo el agente abre el grafo y la base comercial. Cada notificación se valida con HMAC-SHA256 sobre el cuerpo original y se filtra por WABA y Phone Number ID. El destinatario de la respuesta es el remitente firmado por Meta. Solo se atiende texto dentro de 24 horas. El eco se limita a 2000 caracteres de entrada.

El POST responde tras confirmar la escritura local en backend/data/whatsapp-echo.db. Un worker toma mensajes de SQLite y envía al endpoint /messages. El ID de Meta es único. Se eliminan texto y remitente de la fila al terminar. Los IDs y estados caducan tras 30 días con limpieza al recibir nuevos eventos. Las consultas no imprimen payloads, números ni credenciales.

Se reintenta HTTP 429 hasta tres intentos totales. En un timeout, error 5xx o interrupción durante un envío, el estado unknown evita reenvíos ciegos. Esto prioriza evitar duplicados y exige revisión manual cuando no se sabe si Meta aceptó un envío. El control de estados de entrega se conserva aparte y permite acuses fuera de orden.

El agente crea una conversación de canal whatsapp por remitente. Los identificadores de evento del grafo son hashes de los identificadores de Meta. La respuesta se recupera por el evento exacto. Para reintentar HTTP 429 se guarda temporalmente la respuesta ya generada, sin repetir el turno. El modelo trabaja en un hilo aparte para que el webhook siga recibiendo solicitudes.

Solo se vincula una revisión de carrito tras la aceptación del envío del resumen por Graph. La siguiente entrada del mismo remitente consume esa referencia. El mensaje de confirmación debe ser explícito y tener una marca de tiempo posterior al envío. Una confirmación anticipada, de otra persona o de un resumen sustituido no registra el pedido. Como los tiempos de WhatsApp están en segundos, si ambos instantes coinciden se pide revisar el carrito de nuevo.

## Contexto comercial y consola local

La migración 002 guarda las opciones efectivamente mostradas, la última sugerencia de acompañamiento y pistas de grupo, apetito y presupuesto por conversación. Caducan tras 30 minutos de inactividad y se eliminan al cerrar la compra. La recomendación usa una estimación de dos, tres o cuatro tajadas por comensal según apetito. El catálogo manda sobre disponibilidad y precio. Un «sí» puede aceptar una propuesta concreta del carrito. Nunca basta para confirmar la compra.

La vista local consulta `GET /api/v1/workspace?selected=1` cada tres segundos. Admite 1, 2 o 3 para el simulador y el identificador de la conversación para WhatsApp. El operador puede revisar historiales, aceptar o rechazar con motivo, avanzar un pedido y reanudar una conversación pausada con `POST /api/v1/conversations/{cid}/resume`. No hay redacción de mensajes manuales a números de WhatsApp. La vista de WhatsApp no puede confirmar compras en nombre del cliente.

Al cambiar el estado, el servidor guarda el mensaje del operador y encola el aviso en la misma transacción si existe un contacto de WhatsApp firmado dentro de la ventana. El worker comprueba otra vez el canal, el número de Meta, el vencimiento y el orden de los avisos antes del envío. Marca el intento antes de usar la red. Un resultado incierto requiere revisión manual. El estado accepted refleja la respuesta de Graph. Los acuses posteriores se conservan aparte en la cola del webhook. No se reconstruyen envíos a partir de pedidos históricos. Las conversaciones de simulador carecen de destinatario externo.
