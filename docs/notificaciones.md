# Notificaciones y conservación de instancias

## Actualizaciones voluntarias

El workflow no ejecuta automáticamente `deliver_owner_refresh`. No se envía un archivo `.xdc` por actualizar el servidor, salvo una solicitud explícita del dueño fijada a un commit exacto mediante `OWNER_REQUESTED_APP_REVISION`. Esa entrega sucede dentro de la única instancia del bot y solo a una vinculación autorizada existente. Antes del envío se guarda una reserva durable y, si el respaldo es obligatorio, se verifica una copia cifrada sin rotar las anteriores. Un fallo de la reserva impide enviar; una reserva existente o un resultado incierto impide reintentar a ciegas. Restaurar una copia anterior podría perder la reserva: verifica la entrega y desarma la variable antes de cualquier recuperación.

Con `MINIAPP_CURRENT_ONLY=1`, una app anterior no puede operar el backend, aunque antes figurara como compatible. Solo si esa instancia autorizada envía un evento nuevo puede recibir un aviso orientativo; el barrido de arranque no genera un envío masivo. La reserva del aviso se guarda antes del envío, por lo que una caída posterior o la saturación pueden impedirlo. No se garantiza la entrega, y restaurar un respaldo anterior a la reserva puede permitir que se repita.

Una app actual puede ofrecer **Ajustes → Sincronización → Pedir app nueva**. Para una app retirada, solicita `/app` en el chat privado cifrado y autorizado. El bot no reemplaza automáticamente una instancia anterior conocida, ni por abrirla ni por repetir la unión. Los mensajes anteriores y sus datos locales no se borran; cada instancia tiene almacenamiento independiente y no se trasladan los proyectos automáticamente.

## Aviso previo a una actualización que inhabilita copias anteriores

Antes de inhabilitar las copias anteriores se puede armar una ventana de aviso con dos variables de repositorio: `MINIAPP_UPDATE_TARGET_RELEASE` (etiqueta de la release objetivo, normalmente la misma que `MINIAPP_RELEASE` ya desplegada) y `MINIAPP_UPDATE_CUTOFF` (segundos Unix del corte). Sin ambas, el mecanismo está apagado. Secuencia:

1. Despliega la release nueva con `MINIAPP_CURRENT_ONLY=0` (variable de repositorio) y las dos variables de aviso puestas. Las copias anteriores admitidas siguen conectando hasta el corte.
2. Al arrancar, el bot avisa una vez por release y usuario: quien ya tiene la copia nueva recibe el aviso estructurado que su miniapp muestra como banner descartable en Inicio (explica que las anteriores dejan de conectar en la fecha); quien solo tiene copias anteriores recibe un intento de aviso dentro de su app más **un** mensaje del bot en el chat privado con la fecha y la acción `/app`. Si una copia anterior abre y dice `hello` durante la ventana, recibe el mismo aviso sin duplicar el mensaje de chat. El descarte del banner dura hasta el corte; pasada la fecha, una copia antigua aún abierta lo vuelve a ver sin botón de descarte.
3. En la fecha de corte, vuelve `MINIAPP_CURRENT_ONLY=1` y limpia las variables de aviso. Desde ahí rigen el aviso de instancia retirada y el broadcast de actualización ya existentes.

Límites honestos: las miniapp anteriores a este mecanismo no saben pintar el banner — solo entienden el aviso genérico, y si su build ya no está admitido (`MINIAPP_CURRENT_ONLY=1` o build no registrado como compatible) ni siquiera ese aviso puede entrar en la instancia; para ellas la vía fiable es el mensaje en el chat, que no depende de que la copia vieja conecte. Por eso el aviso «antes» exige armar la ventana antes del corte: si el despliegue inhabilita las copias anteriores en el mismo paso, ya no hay aviso previo dentro de la app, solo el mensaje de chat posterior. La reserva anti-spam se guarda antes de enviar, así que una caída tras reservar puede perder un aviso en vez de repetirlo, y restaurar un respaldo anterior a la reserva puede repetirlo una vez.

## Respaldo principal

Esta versión no ofrece copias automáticas en Google Drive. El respaldo principal continúa cifrado en el repositorio privado configurado. La retirada de esta opción no borra ni modifica archivos o copias históricas que ya se encuentren en Drive. Conserva sus claves y herramientas de recuperación por separado.

En la nueva sesión `STATE_BACKUP_RETAIN_ALL=1` impide la rotación automática de instantáneas. Una sesión anterior ya iniciada conserva su propia configuración hasta terminar; no se puede cambiar en caliente. Las copias acumuladas requieren espacio y GitHub limita los archivos de cada publicación: vigila su capacidad. Si no se puede guardar una copia nueva, el relevo automático debe detenerse; no resuelvas el problema borrando copias sin una decisión expresa.

La configuración ligera existente excluye del respaldo archivos de audio y vídeo dentro de los adjuntos y puede descartar copias locales de descargas completadas; las carpetas de la cola y los espacios temporales tampoco se incluyen. Una instantánea del estado **no es una copia completa de todos los archivos**. Conserva y verifica por separado los originales y adjuntos importantes, así como los datos locales de cada miniapp.

## YouTube: alcance real del diagnóstico

El propietario confirmó que su nueva prueba descargó vídeos y ya no mostró el aviso de verificación. Eso confirma su caso observado, no garantiza todos los enlaces, clientes o sesiones futuras.

Se corrigió un defecto comprobable: `proxy_unavailable` / `isolation_unavailable` podían confundirse con contenido no disponible por la búsqueda genérica de la palabra `unavailable`. Ahora se distinguen proxy, DNS/conexión/TLS, HTTP 403, HTTP 429, formato, FFmpeg, intérprete JavaScript y verificación humana, tanto en el proceso normal como en el aislado. Se declaran Deno y Node como intérpretes compatibles, igual que en el worker aislado. Los mensajes no publican URLs firmadas, cookies o texto bruto del proveedor.

Una verificación humana explícita detiene los cambios de ruta/cliente; un límite 429 también detiene los cambios de ruta. No se resuelven CAPTCHA, se transfieren identidades ni se prometen accesos al servidor por verificar desde otro dispositivo. Si reaparece el fallo, el diagnóstico requiere el enlace concreto y el mensaje/código devuelto en esa solicitud. Las pruebas con errores sintéticos no equivalen a una descarga real desde el runner.
