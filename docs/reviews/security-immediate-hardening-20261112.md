# Protecciones inmediatas antes de la prueba manual

Fecha: 12 de noviembre de 2026. Cambios locales preparados para las pruebas del 13 de noviembre; no certifican la seguridad completa del futuro EXE.

## Cambios aplicados

### S-01 — Acceso desde páginas ajenas y hosts inesperados

Se retiró el CORS con cualquier origen y expresiones regulares universales. `src/api/request_security.py` valida Host y Origin antes de ejecutar rutas. Rechaza orígenes ajenos, `Origin: null`, cabeceras de seguridad duplicadas y peticiones de navegador entre sitios sin un origen aceptado. Permite la navegación GET de Google únicamente hacia las dos rutas de callback; estas exigen un estado válido antes del canje.

La misma página de la app continúa accediendo a sus endpoints. Las herramientas locales sin cabeceras de navegador siguen admitidas con un Host permitido. Esto **no autentica procesos locales ni usuarios de una red**. No sustituye autenticación/autorización para alojar un servicio público.

El arranque habitual `main.py` escucha en `127.0.0.1` por defecto, como el arranque de escritorio. Un despliegue de red/túnel requiere decisión explícita: `WHISPER_HOST`, `WHISPER_TRUSTED_HOSTS` (nombres sin puerto) y, si existe otro frontend, `WHISPER_ALLOWED_ORIGINS` (orígenes completos sin comodines). El dominio de `RENDER_EXTERNAL_URL` se considera configuración confiable del operador. No se modificó `.env` ni se desplegó nada en Render. El contenedor conserva su entrada independiente y necesita configurar sus hosts antes de una exposición pública.

Se añadieron `no-store` a respuestas API y cabeceras `nosniff`/`no-referrer`. CORS por sí solo no se presenta como un control de identidad.

### S-02 — Autorizaciones de Drive expuestas al navegador

El estado de Drive devuelve conexión y datos de cuenta, sin el token. El callback devuelve una redirección 303 y no incrusta autorizaciones en HTML. Los endpoints de exportación/importación de sesiones responden 410 sin abrir archivos de autorización. La interfaz no consulta esos endpoints, no copia autorizaciones al portapapeles ni las envía para restaurar sesiones.

Al comprobar Drive con la interfaz actualizada se elimina `gdrive_auth_token` de ese origen del navegador. No se borran ni renuevan los tokens JSON existentes del backend: conservan la conexión que ya esté allí guardada. Si solo había una copia en el navegador y falta la autorización del servidor, habrá que conectar de nuevo con Google. Otros orígenes o perfiles de navegador no visitados no se limpian automáticamente.

Las claves Groq/Gemini siguen utilizando el mecanismo anterior del navegador. No se migraron hoy a almacenamiento protegido de Windows, ni se cifraron los archivos de autorización.

### S-03 — Validación del retorno de Google

Cada estado OAuth se registra al iniciar la autorización. El canje exige que exista, tenga como máximo diez minutos y no se haya utilizado. Se consume bajo bloqueo antes de comunicarse con Google. Se retiró el fallback al último flujo o a uno creado sin correspondencia. El mismo objeto de flujo conserva los datos de PKCE de la librería.

Las redirecciones provienen de la URL normalizada de la app o de la configuración del operador; no se toman directamente de `X-Forwarded-Host/Proto`. Una redirección recibida como parámetro HTTP solo puede volver al mismo origen y a una de las rutas de callback. Las autorizaciones iniciadas antes de reiniciar el proceso deberán iniciarse de nuevo.

### S-04 — Detalles de errores imprevistos

El manejador global ya no devuelve trazas ni texto libre de una excepción inesperada al navegador. Mantiene una respuesta estructurada genérica. No se afirma que todos los errores construidos por rutas/proveedores o todos los logs estén ya revisados; esa revisión continúa pendiente.

## Qué hacer para la prueba manual

1. Cuando no haya grabaciones, procesamiento o transferencias activos, cerrar y volver a abrir la app habitual.
2. Recargar la interfaz para cargar `drive.js` actualizado. Verificar Groq/Gemini y el estado de Drive de forma independiente.
3. Comprobar que una conexión Drive ya guardada en el backend sigue disponible; si no lo está, reconectar mediante Google. No copiar tokens entre equipos.
4. Probar captura, guardado, DM/personajes, recuperación, Wiki y exportaciones con respaldo, según la guía manual.
5. Si se necesita acceso desde otro equipo o un túnel, configurarlo expresamente antes de la prueba. El acceso local es el valor predeterminado.

No se reinició la app del usuario, autorizó cuentas, revocó claves ni alteró campañas para comprobar estos cambios. Las pruebas utilizan archivos y cuentas sintéticos. La clave que pudo quedar en el historial antiguo sigue requiriendo revocación manual si era real; tampoco se reescribió el historial público.

## Verificación

Las nuevas regresiones de navegador, OAuth y exposición de tokens se ejecutaron en fallo antes de implementar las correcciones y después aprobaron. Los tests de exportación/importación existentes se actualizaron para exigir 410; no se eliminó la cobertura del contrato.

La comprobación de arranque real usa otro directorio y un perfil temporal: verifica HTML, reporte de soporte, lista vacía de campañas, rechazo de Host/Origin ajenos, aceptación del mismo origen y reutilización de instancia. No realiza solicitudes a proveedores externos ni abre el navegador.

Resultado final: **708 pruebas backend aprobadas, 2 omitidas y 46 subpruebas aprobadas**, con cinco avisos de dependencias, en 36,00 s. Frontend: **119 aprobadas y 2 omitidas**, sin fallos. El arranque real con perfil temporal pasó y se cerró únicamente su propio proceso al terminar.

Los 18 archivos privados y archivos directamente en la carpeta de campañas registrados al inicio conservaron sus hashes. La referencia incluye `.env`, credenciales, tokens, JSON y respaldos existentes; no se presenta como un inventario recursivo de todos los datos. El punto de partida incluía el traslado de Ayuda al final de Ajustes: se comprobó que permanece idéntico y el único ajuste adicional de HTML es la versión del script Drive. No se hizo commit, push, cambio de rama ni despliegue en este bloque.

`git diff --check` pasó para el conjunto de cambios, con avisos de conversión de finales de línea. Dos tests antiguos de la suite completa esperaban los contratos retirados (canje sin estado y exportación de token); se adaptaron al flujo con estado y al endpoint de estado sin tokens, manteniendo la cobertura de que una renovación lenta no bloquea la comprobación de Groq/Gemini.

## Pendientes antes de distribuir

- Almacenamiento protegido de Windows para claves y autorizaciones, con migración y recuperación probadas.
- Revisión completa de importaciones, tamaño de archivos/ZIP, contenido renderizado y mensajes de proveedores/logs.
- Revisión de vulnerabilidades de dependencias y del conjunto exacto de binarios de la build.
- OAuth real con el cliente de distribución y las cuentas de prueba, y captura con dispositivos reales.
- Si se ofrece una web de procesamiento: autenticación, autorización por usuario, aislamiento y protección del despliegue. Los controles locales de hoy no habilitan ese uso.

Referencias: [CORS en FastAPI](https://fastapi.tiangolo.com/tutorial/cors/), [almacenamiento en navegador según OWASP](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html#local-storage), [OAuth de escritorio de Google](https://developers.google.com/identity/protocols/oauth2/native-app).
