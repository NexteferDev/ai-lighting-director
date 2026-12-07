# Changelog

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
