# Changelog

## [0.4.0-dev] - en desarrollo

- Efectos automáticos de posición Pan/Tilt: círculo, elipse, figura de ocho y barrido.
- Parámetros de radio Pan/Tilt (0–8192 DMX de 16 bits) y duración de ciclo (2–30 segundos).
- Panel de inicio y parada de efectos; una sola trayectoria automática por fixture verificado.
- El joystick manual interrumpe el efecto; Blackout y Disable Output cancelan la automatización.
- Shutter, dimmer, canales ópticos, reset y lámpara permanecen fuera del motor de efectos.
- Pruebas simuladas y compilación del frontend en GitHub Actions.
- Pendiente: validación física del recorrido con área despejada antes de publicar v0.4.0.

## [0.3.0] - 2026-12-07

- Motion Engine PRO: interpolación de Pan/Tilt de 16 bits a 40 Hz.
- Modos DIRECT, SMOOTH y CINEMATIC y control de velocidad/aceleración/suavidad.
- Joystick optimizado para evitar esperas de debounce de 80 ms.
- Mejor fluidez física confirmada por el usuario.

## [0.2.0] - 2026-12-06

Primera versión estable de AI Lighting Director.

### Añadido

- Panel manual responsivo en Next.js para fixture, movimiento Pan/Tilt, dimmer, shutter, atributos DMX crudos y monitor de 512 canales.
- API FastAPI para gestionar la salida sACN, controlar el Hunter 300, consultar buffers y aplicar blackout.
- Transmisor persistente configurable por entorno, con buffers por universo, multicast y FPS configurables.
- Mapa Hunter 300 de 16 canales y control Pan/Tilt de 16 bits.
- Preview de escenas que no transmite DMX.
- Pruebas automatizadas con transmisor simulado.

### Verificado físicamente por el usuario

- Control de Pan del Hunter 300 por Ethernet y sACN E1.31 multicast a 40 FPS.
- Interfaz SS-1024 PRO XPERT con hardware Chromateq CLUB-E 1024 en modo Node sACN.
- Universo 1, salida DMX OUT A, fixture en dirección inicial 130 y modo de 16 canales.
- Respuesta de movimiento mejorada al utilizar 40 FPS.

### Seguridad

- Salida física deshabilitada al iniciar; requiere habilitación explícita.
- Blackout cierra shutter y lleva dimmer a cero; disable publica un estado seguro antes de desactivar.
- Reset y control de lámpara no están expuestos en el panel.
- Los perfiles y patches no verificados no se habilitan para control físico.
- La recepción física no se infiere del estado del socket UDP; la pérdida abrupta de comunicación puede conservar el último estado de la luminaria.
