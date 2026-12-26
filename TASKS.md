# Don Pizza · Backlog

## P0 · Fase 1 · Pedido completo en simulador
- [x] DP-001 Inicializar Git, configurar y documentar el proyecto
- [x] DP-002 FastAPI, uv y configuración segura
- [x] DP-003 SQLAlchemy, migraciones y persistencia
- [x] DP-004 Catálogo por sede y datos de demostración
- [x] DP-005 Carrito y totales exactos
- [x] DP-006 Cobertura ficticia y recojo
- [x] DP-007 Confirmación explícita, idempotencia y estados
- [x] DP-008 Azure OpenAI obligatorio y control de gasto
- [x] DP-009 LangGraph y herramientas tipadas
- [x] DP-010 Contexto persistente por teléfono
- [x] DP-011 Simulador responsive
- [x] DP-012 Bandeja operativa y notificaciones
- [x] DP-013 Trazas de latencia y tokens
- [x] DP-014 Pruebas de integración, build y ensayo real

**Fase 1 verificada en el simulador local.** Los pedidos y las notificaciones son ficticios. La inferencia se ejecutó en Azure OpenAI.

### Verificación del 25 de diciembre de 2026

| Verificación | Resultado |
| --- | --- |
| Git, uv y npm | Repositorio inicializado. Dependencias instaladas con archivos de bloqueo |
| Pytest | 27 correctas. Incluye SQLite, FastAPI, LangGraph con proveedor inyectado, reinicio, pedidos, SDK de OpenAI con transporte simulado y control de gasto |
| TypeScript y Next.js | npm run typecheck y npm run build aprobados |
| Playwright | 3/3 correctas en Chromium. Carta y ancho móvil de 375 px, delivery con cambio de cantidad y recojo hasta DELIVERED |
| Azure | GPT-4.1 mini con Azure CLI. Seis llamadas reales, 10 133 tokens de entrada y 296 de salida. Latencia media del adaptador de 1,97 s |

El delivery de Aviación a Surco sumó S/ 72.70 con envío ficticio de S/ 5.00. El recojo en Los Quechuas sumó S/ 28.90. Tras reiniciar FastAPI se reenviaron los dos eventos de confirmación con sus IDs originales y se verificó la igualdad de mensajes, pedidos y consumo.

Costo estimado conjunto de USD 0.0045268 con tarifas de referencia de USD 0.40 y 1.60 por millón de tokens de entrada y salida, sin descuentos por caché. No se verificó el cargo en la factura ni el crédito restante. La muestra no mide desempeño bajo carga.

## P0 · Fase 2 · WhatsApp (depende de F1)
- [x] DP-201 Configurar versión de Graph API, número de prueba, túnel HTTPS solo para webhook y secretos.
- [x] DP-202 Verificar GET y firma de POST sobre bytes originales. Persistir eventos deduplicados antes de responder y procesar en worker.
- [x] DP-202a Implementar eco de texto, estados de entrega y verificación de la suscripción con Graph. [Guía local](GETTING_STARTED.md#6-verificar-el-callback-y-probar-el-eco).
- [x] DP-202b Validar entrega real de «Hola» desde el teléfono autorizado antes de conectar LangGraph. Meta notificó entrega y el destinatario confirmó la recepción.
- [x] DP-202c Conectar el canal de texto al grafo y a la bandeja. Pasaron 42 pruebas sin conexión externa y la prueba de recomendación y recojo con Azure real, webhook firmado y transporte de salida simulado.
- [x] DP-202d Confirmar el acuse de entrega de una recomendación generada por Azure en el chat real.
- [x] DP-203a Encolar avisos del operador dentro de la ventana de 24 horas, con reintentos limitados y aislamiento por canal. Probado con transporte simulado.
- [ ] DP-203b Verificar entrega de los avisos de estado en el teléfono, mostrar acuses, incorporar listas y botones. Proveer escalamiento directo.
- [ ] DP-204 Ensayar con número autorizado. Validar rechazo de firmas inválidas, recepción rápida, duplicados inocuos y solo plantillas aprobadas fuera de las 24 h.

## P1 · Fase 3 · Administración (depende de F1)
- [x] DP-300 Consola adaptable, búsqueda, bandeja de activos y finalizados, detalle por cliente y reanudación del agente.
- [ ] DP-301 Autenticar operadores, separar datos reales y demo, agregar filtros e indicadores.
- [ ] DP-302 Kanban, detalle y seguimiento con refresco menor a cinco segundos.
- [ ] DP-303 Administrar productos, promociones, fotos autorizadas, conversaciones y pausa por cliente.
- [ ] DP-304 Contrastar ventas de entregados con BD, comprobar precios históricos y silencio del agente pausado.

## P1 · Fase 4 · Experiencia comercial (depende de F2 y F3)
- [ ] DP-401 Audio, ubicación, cobertura geográfica y transferencia bidireccional.
- [x] DP-402a Recomendación por grupo y apetito, referencias a sabores, pan al ajo y pulido de la consola.
- [ ] DP-402b Ampliar sugerencias a bebidas y validar porciones con el negocio.
- [ ] DP-403 Evaluar pedidos exactos, importes, éxito, p95 y derivaciones por motivo. Metas de 100 % en importes y cero confirmaciones indebidas.
- [ ] DP-404 Repetir la demo con voz y ubicación sin alterar datos reales, documentar evidencias.

## Verificación de la consola y del agente

- 49 pruebas del backend con `RUN_AZURE_E2E=1`, incluida la integración con Azure real y Graph simulado. Sin esa variable, 48 pasan y una se omite.
- Compilación de Next.js y validación TypeScript correctas. Cinco pruebas Playwright aprobadas, incluyendo navegación móvil, separación de WhatsApp y dos pedidos con Azure real sobre una base aislada.
- Las consultas informales se ensayaron con datos ficticios. Una consulta devolvió 503 durante el ensayo inicial. El recorrido repetido terminó en un único pedido de S/ 67.70. Falta medir la frecuencia de errores con una muestra más amplia.
