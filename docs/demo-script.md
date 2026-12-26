# Ensayo comercial · 5 minutos

Presenta la etiqueta de demostración. Los precios se tomaron de Rappi como referencia y las tarifas son ficticias. Selecciona a Lucía con una conversación nueva. Comprueba antes que Azure responda con otro cliente.

1. «Hola, somos cuatro personas y queremos comer pizza. ¿Qué opciones me recomiendas?» Comprueba la recomendación de familiares de 32 cm y 8 tajadas.
2. «Quiero una Hawaiana y una Vienesa». Comprueba S/ 57.80 y la sugerencia de pan al ajo.
3. «Agrega dos panes al ajo clásicos». Cambia con «Deja solo un pan al ajo clásico». El subtotal esperado es S/ 67.70.
4. «Delivery a Calle Demo 123, Surco». La sede es Aviación. «Pago en efectivo». El resumen debe incluir S/ 5.00 de envío y S/ 72.70 de total.
5. Comprueba que el pedido siga fuera de la bandeja. Pulsa **Confirmar pedido**. El cliente recibe un acuse y el local ve un pedido por aceptar.
6. Pulsa **Aceptar pedido** y comprueba la notificación. Avanza a listo, en camino y entregado. Pregunta «¿Cómo va mi pedido?».
7. Cambia a Diego. «Una Hawaiana para recojo en Los Quechuas, pago en efectivo». El total es S/ 28.90. Confirma y comprueba que después de listo se pueda marcar entregado sin reparto.

## Casos de control

- Solicita delivery en un distrito sin zona simulada. Debe ofrecer recojo.
- Modifica cantidades después de ver el resumen. Solo el resumen vigente permite confirmar.
- Pide cambiar un pedido ya aceptado. La automatización se pausa. La acción de reanudar solo reactiva el agente. La atención humana completa queda para fases posteriores.
- Reinicia el backend con el mismo archivo de datos y comprueba la continuidad.

## Conversación informal

En una conversación libre de pedidos activos, prueba «Somos cuatro y venimos con harta hambre, ¿qué nos sugieres?». Si se ofrecen dos sabores, responde «una de cada». Si el agente ofrece pan al ajo, di «agrégale». Luego pide recojo en Los Quechuas y pago en efectivo. Con dos familiares de S/ 28.90 y pan de S/ 9.90 el total es S/ 67.70. La cantidad de porciones es orientativa.

En WhatsApp, confirma desde el teléfono. En el panel busca la fila de WhatsApp y revisa el pedido. El botón de aceptación del local habilita la preparación. Los avisos por cambio de estado se envían al número de prueba dentro de la ventana de atención. Usa datos de prueba y verifica la entrega en el dispositivo.
