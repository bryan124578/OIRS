# Evidencia ES3 · Fase 3.7

## Verificación posterior de finalización

| Caso | Entorno | Resultado |
| --- | --- | --- |
| RES-01 · Ciclo de resolución | PostgreSQL real con sesiones y CSRF; datos ficticios y reversibles | Alta, asignación, gestión, autoaprobación 403, otra sede 404, devolución, corrección, aprobación, requisito de evidencia, cierre, publicación y reapertura verificados. |
| RES-02 · Correo y salida | PostgreSQL real y backend Django en memoria | Aviso registrado como aceptado sin certificar entrega, cierre impedido hasta registrar evidencia efectiva. Se verificaron indicadores, XLSX y PDF y la reversión sobre 13 tablas. SMTP real pendiente. |
| RES-03 · Fallos de correo | SQLite y envío simulado con error; luego backend en memoria | Falla registrada sin detalle sensible, reintento aceptado y segundo envío bloqueado. Una aceptación no habilitó el cierre. |

| Caso | Entorno | Resultado |
| --- | --- | --- |
| CONT-01 · Alta identificada | SQLite en memoria y PostgreSQL real | Validaciones de RUT, documento alternativo y contacto condicional aprobadas. Alta ficticia 201 en PostgreSQL, relación consultada y transacción revertida. |
| CONT-02 · Alcance y gestiones | SQLite en memoria y PostgreSQL real con sesión de prueba y CSRF | Sede ajena 404; asignación y gestión 201; dos eventos consultables en detalle 200; reversión de filas ficticias verificada. |
| CONT-03 · Regresión | SQLite en memoria | 73 de 73 aprobadas. Flujo de respuesta, aprobación, comunicación y cierre formal pendiente. |

| Caso | Entorno | Resultado |
| --- | --- | --- |
| FINAL-01 · Línea base | SQLite en memoria | 67 pruebas aprobadas antes de los cambios. |
| FINAL-02 · Consulta privada y migración | PostgreSQL real, alta ficticia en transacción reversible | Migración 0009 aplicada. Alta 201 y huella verificada; seguimiento válido 200, sin CSRF 403, sin código 404 y GET 405. Se cotejó el contenido de diez tablas antes y después. |
| FINAL-03 · Preparación de cuentas | PostgreSQL real | Siete cuentas creadas sin contraseña utilizable, seis asignaciones, segunda ejecución sin cambios; administrador previo conservado. |
| FINAL-05 · Regresión y reemisión | SQLite en memoria y terminal y autenticación simuladas para el comando | 70 de 70 aprobadas. La reemisión invalida el código anterior y el registro de auditoría omite el secreto. |
| FINAL-04 · Ciclo completo, SMTP y navegador | PostgreSQL, SMTP y navegador real | Pendiente. El avance parcial no incluye el nuevo flujo de gestión y aprobación. |

Los resultados de la fase 3.7 que siguen describen la interfaz anterior, cuando el seguimiento aún consultaba solo por folio.

Verificación del 27 de noviembre de 2026, hora de Santiago. Las cuentas, solicitudes y respuestas nuevas usadas en la integración fueron ficticias. Los valores de credenciales y los datos de registros existentes se omitieron de la evidencia.

## Casos de prueba

| ID | Funcionalidad | Precondiciones y entrada | Esperado | Obtenido | Estado | Entorno y evidencia |
| --- | --- | --- | --- | --- | --- | --- |
| ES3-A01 | Regresión funcional | Configuración de pruebas y suite de Django | Pasan las 63 pruebas previas | Pasaron dentro de la ejecución de 67 pruebas | Aprobado | SQLite en memoria. Salida de `manage.py test gestion --settings=config.settings_test`. Casos previos con ORM real de SQLite y dependencias simuladas según la prueba. |
| ES3-A02 | Límites de alta y encuesta | CSRF válido, cuota de dos en prueba y tercer POST que cambia `X-Forwarded-For` | Cuotas separadas, tercer POST 429 y `Retry-After` | HTTP 429 y `Retry-After: 60` para cada formulario. El encabezado no cambió la identidad | Aprobado | SQLite, cliente de Django, caché local. [test_seguridad.py](gestion/test_seguridad.py) |
| ES3-A03 | Acceso OIRS y Admin | Envíos inválidos con CSRF por ambas rutas de acceso | Comparten la cuota | Dos intentos procesados y tercero 429 | Aprobado | SQLite y caché local. [test_seguridad.py](gestion/test_seguridad.py) |
| ES3-A04 | Tamaño, Unicode y CSRF | JSON mayor a 16 KiB, texto Unicode inválido y POST sin token | HTTP 413, 400 y 403; sin alta | Códigos esperados. El rechazo CSRF precedió a la cuota y el servicio de alta simulado no fue llamado | Aprobado | SQLite, middleware real y servicio simulado. [test_seguridad.py](gestion/test_seguridad.py) |
| ES3-PG01 | Alta pública y sesiones | Dos cuentas y dos solicitudes ficticias en establecimientos distintos, credenciales de prueba y CSRF | Altas 201, filas consultables e inicio con sesión persistida en base | Se leyeron las filas nuevas y las dos sesiones de Django se autenticaron | Aprobado | PostgreSQL real, cliente de Django, transacción revertida. Salida ES3-PG01. |
| ES3-PG02 | Seguimiento, bandeja y aislamiento | Folios ficticios propio y ajeno; consulta anónima, cuenta local y combinación de filtros | Seguimiento mínimo; acceso interno anónimo 401, escritura local 403, detalle ajeno 404 y lista ajena vacía | Códigos esperados; la lista filtrada mostró solo el folio propio. El cambio sin CSRF recibió 403 | Aprobado | PostgreSQL real, cliente de Django. Salida ES3-PG02. |
| ES3-PG03 | Estado, historial, plazos y notificaciones | Folio ficticio abierto; comando limitado a su ID con cortes simulados en el límite y el día siguiente; cambio posterior a Resuelto | Fecha verificable; dos tipos de alerta sin duplicar, lectura individual e historial coherente | Límite 18-12-2026; tres avisos, dos sin leer tras marcar uno; cambio 200, dos movimientos y estado público Resuelto | Aprobado | PostgreSQL real para persistencia y endpoints. Solo las fechas de corte de las alertas fueron simuladas. Salida ES3-PG03. |
| ES3-PG04 | Encuesta, dashboard, reportes y cierre | Puntaje ficticio 4; comparación antes/después, descarga con rol local y POST de cierre | Encuesta 201, totales actualizados, cuatro archivos válidos de alcance local y 401 tras salir | Encuesta sin vínculo, 2 requerimientos y 1 encuesta adicionales dentro de la transacción; XLSX y PDF reabiertos; folio ajeno y marcador privado ausentes; cierre 302 y posterior 401 | Aprobado | PostgreSQL real y cliente de Django. Lectura con openpyxl y pypdf. Salida ES3-PG04. |
| ES3-PG05 | Respaldo, reversión y conservación | Respaldo verificado antes de la prueba; transacción de integración | Volver al contenido previo | Conteos y huellas de 13 tablas coincidieron. No quedó evidencia ficticia persistida como filas | Aprobado | PostgreSQL real. `pg_dump`, `pg_restore` y consultas de solo lectura. Salida ES3-PG05. |
| ES3-C01 | Reglas de archivos sensibles | Copia de `.gitignore` en repositorio temporal | Ocho rutas sensibles excluidas y ejemplo disponible | Coincidieron las ocho reglas probadas y `.env.example` queda disponible | Aprobado | Git temporal. El proyecto abierto carece de metadatos Git, por lo que no se pudo inspeccionar su historial o índice. |
| ES3-C02 | Escape del frontend | Literal inocuo con signos de marcado y comillas | Se codifica como texto | Sintaxis válida y escape correcto en Node.js | Aprobado | JavaScript con ejecución aislada. Sin navegador real. |
| ES3-C03 | Inspección Django y dependencias | Configuración local, configuración HTTPS simulada y entorno virtual | `check` sin incidencias y dependencias consistentes | `check` sin incidencias; `pip check` sin conflictos; `check --deploy` dio cuatro advertencias en HTTP y dos con HTTPS/HSTS simulado | Aprobado | CLI local. Las advertencias se detallan abajo. Esto no certifica un despliegue. |
| ES3-P01 | Navegador real | Servidor de desarrollo HTTP y cuentas ficticias de prueba | Completar flujos visuales y validar descargas con sesión | No ejecutado en esta fase | Pendiente | Recorrido manual descrito más abajo. |
| ES3-P02 | TLS real, proxy y auditoría de dependencias | Entorno de despliegue y escáner disponible | HTTPS funcional y revisión de avisos de seguridad | TLS solo simulado; sin auditor de vulnerabilidades en el entorno consultado | Pendiente | Preproducción. `pip check` comprueba compatibilidad, no avisos de vulnerabilidades. |

El respaldo fue `%USERPROFILE%\OIRS-respaldos\dsm_padre_las_casas_antes_fase_3_7_20261127_002102_291982.dump`, de 69 387 bytes. Se verificó el inventario y la lectura completa con `pg_restore`. Al retomar la fase se consultó el marcador de prueba `ES3-` en usuarios, requerimientos y encuestas. Se encontraron cero coincidencias. La nueva ejecución revirtió sus filas y sesiones. PostgreSQL puede avanzar secuencias aun cuando se revierte una transacción.

## Revisión de seguridad

| Superficie | Control revisado | Hallazgo y tratamiento |
| --- | --- | --- |
| Portada, acceso y salida OIRS; Django Admin | Django Auth, sesiones de base, CSRF, redirecciones internas y POST para cerrar sesión | El acceso carecía de cuota específica. Se añadió una cuota compartida entre el acceso OIRS y Admin por IP. La administración técnica debe quedar restringida a cuentas expresamente autorizadas. |
| Alta pública y encuestas | CSRF, validación de contenido y respuestas mínimas | Las escrituras públicas carecían de cuota específica, admitían cuerpos JSON mucho mayores que los formularios y el alta podía enviar Unicode inválido al almacenamiento. Se añadieron cuotas independientes de 10 POST/minuto por IP, rechazo de JSON con longitud declarada superior a 16 KiB y validación Unicode del texto. |
| Seguimiento | Folio canónico, datos mínimos y cuota por IP | Los folios consecutivos permiten inferir que existe un requerimiento y ver su estado y fecha. Se conservó la cuota de 15/minuto y se unificó su implementación. Cambiar el mecanismo de acceso al seguimiento requiere autorización funcional. |
| Bandeja, detalle, estado e historial | Sesión, permisos y alcance del servidor, CSRF en escrituras | Se comprobó rechazo por URL directa y filtros ajenos. Las consultas usan Django ORM y validación de parámetros. El historial y los responsables quedan en vistas internas. |
| Notificaciones | Destinatario, alcance vigente y POST con CSRF | Se comprobó el aislamiento después de cambiar asignaciones en la suite automatizada. El ensayo real verificó lectura y deduplicación. |
| Dashboard y descargas | Agregados por alcance, validación de filtros y `no-store` | Las exportaciones excluyen datos individuales. Las hojas fuerzan texto y el PDF escapa el contenido. Los reportes se generan en memoria. |
| HTML y JavaScript | Autoescape de Django y codificación de texto dinámico antes de interpolar HTML | La revisión de código y la prueba aislada cubrieron los mecanismos existentes. La prueba completa en navegador queda pendiente. |
| Secretos y HTTPS | `SECRET_KEY` externa, `DEBUG=False` por defecto, `ALLOWED_HOSTS`, CSRF, cookies y middleware de seguridad | Se amplió `.gitignore` para respaldos y claves y se añadió un perfil HTTPS optativo. El modo local conserva HTTP. |

### Límites y decisiones pendientes

- El contador de solicitudes usa memoria por proceso y la IP de conexión. Un proxy o una red compartida pueden agrupar personas en una IP, y un cliente distribuido puede superar el límite agregado. En producción se requiere control de tasa compartido y límite de cuerpo en el proxy. La aplicación ignora encabezados de origen remitidos por el cliente.
- Sigue pendiente una decisión institucional sobre seguimiento con folios consecutivos. Antes de una exposición pública, se debe validar si se requiere un comprobante de acceso adicional o un identificador impredecible. El texto libre también puede contener datos personales si alguien desatiende la indicación del formulario.
- Un eventual despliegue necesita una clave propia de producción, `DEBUG=False`, hosts explícitos, una cuenta PostgreSQL con privilegios acotados y una estrategia de respaldo/restauración. Los indicadores de plazos y cumplimiento siguen siendo preliminares.
- La auditoría de dependencias y la validación en navegador y HTTPS reales quedan pendientes. La fase deja el sistema listo para preparar preproducción. Todavía faltan controles operativos para abrirlo al público.

## Configuración y comprobación manual

En desarrollo deja `OIRS_HTTPS=False`. Ejecuta `python manage.py runserver`, registra un caso ficticio y comprueba su folio sin sesión. Entra con una cuenta autorizada, filtra la bandeja, cambia el estado y revisa historial, plazo, alertas, encuesta, indicadores y descargas. En otro navegador usa una cuenta local sin acceso al otro establecimiento y verifica los rechazos en vistas internas. Cierra sesión y comprueba HTTP 401 en la API.

En preproducción configura TLS primero. Activa `OIRS_HTTPS=True` cuando Django pueda identificar correctamente las peticiones HTTPS. Si TLS termina en el proxy, valida que este elimine encabezados reenviados del cliente y defina él mismo el esquema antes de configurar la confianza en Django. Configura `OIRS_HSTS_SECONDS` de forma gradual y recopila los estáticos con `collectstatic`. Limita tamaños y ráfagas en el proxy y repite `manage.py check --deploy` con los valores efectivos.

En HTTP local, `check --deploy` reportó W004, W008, W012 y W016 (HSTS, redirección HTTPS y cookies seguras). Con `OIRS_HTTPS=True`, `OIRS_HSTS_SECONDS=300` y `DEBUG=False` solo reportó W005 y W021 (subdominios y precarga HSTS). Extender HSTS a subdominios y solicitar precarga exige validar el dominio completo y requiere una decisión de infraestructura.
## Evidencias de finalización

| Caso | Precondiciones y entrada | Resultado esperado y obtenido | Estado y entorno | Evidencia |
|---|---|---|---|---|
| FIN-01 | Encargado y director distinto en la misma sede, director externo y expediente ficticio | Autoaprobación 403 y acceso externo 404. Devolución y nueva versión aprobada. El cierre exigió comunicación efectiva. La reapertura retiró la respuesta de seguimiento. | Aprobado en PostgreSQL y SQLite | Prueba reversible real y `gestion/test_resolucion.py`. Se compararon 13 tablas. |
| FIN-02 | Caso aprobado, correo del ciudadano ficticio y backend de desarrollo | El fallo se puede reintentar. La aceptación del backend quedó registrada sin acreditar entrega ni habilitar cierre. | Aprobado en SQLite y PostgreSQL con correo en memoria | `gestion/test_resolucion.py` y verificación reversible. SMTP real pendiente. |
| FIN-03 | Coordinador DSM, expediente abierto y segunda sede activa | Reasignación motivada, pérdida de acceso en origen y nueva revisión obligatoria. | Aprobado en SQLite | `gestion/test_resolucion.py`. Migración 0013 aplicada en PostgreSQL. |
| FIN-04 | Encuesta ficticia con tres dimensiones opcionales y sede activa | Alta anónima 201 con CSRF; el agregado de sede aumentó en una unidad. La reversión conservó las dos encuestas anteriores. | Aprobado en PostgreSQL y SQLite | Consulta directa y comparación de filas; pruebas de tipo inválido y sede inactiva en `gestion/tests.py`. |
| FIN-05 | Modo kiosco activo y respuesta guardada | Confirmación visible y limpieza al disparar el temporizador de 20 s. Un único envío. El error no inicia el temporizador. | Aprobado en Node con DOM y temporizador simulados | Comprobación de JavaScript; validación visual manual pendiente. |

| Caso adicional | Entrada | Resultado obtenido | Entorno |
|---|---|---|---|
| FIN-06 | Alta multipart con documento ficticio, firma incorrecta y solicitud sin CSRF | HTTP 201 con archivo válido, 400 con firma incorrecta y 403 sin CSRF. Reversión completa. | PostgreSQL |
| FIN-07 | Archivo privado, director de la sede, director ajeno y asignación revocada | Descarga autorizada y denegaciones 404. El seguimiento omitió el adjunto. | PostgreSQL y SQLite |
| FIN-08 | Ingreso presencial y delegación con cuentas de dos sedes | El historial guardó al funcionario; se rechazaron la sede ajena y el destino no habilitado. | PostgreSQL y SQLite |
| FIN-09 | Comunicación efectiva y acta ficticia | El acta quedó asociada a la comunicación. Cierre y reapertura siguieron operativos. | PostgreSQL y SQLite |
| FIN-10 | Encuesta ficticia con puntuaciones por dimensión | El agregado por sede reflejó la puntuación y Excel/PDF devolvieron HTTP 200 con firmas válidas. Se revirtieron los datos ficticios. | PostgreSQL |
| FIN-11 | Alta y edición de feriado mediante administrador ficticio; acceso anónimo y POST sin CSRF | Ambas operaciones autorizadas quedaron en la bitácora. La sesión anónima y el POST sin CSRF se rechazaron. Prueba PostgreSQL revertida. | PostgreSQL y SQLite |
| FIN-12 | Solicitud multipart superior a 3 MiB | HTTP 413 antes de interpretar el formulario. | Cliente de Django en configuración PostgreSQL |

## Evidencia del cierre local

| Caso | Precondiciones y entrada | Resultado obtenido | Estado y entorno |
|---|---|---|---|
| FIN-13 | Cuenta técnica, cuenta local y formulario de alta ficticia | CSRF y acceso directo rechazados, cuenta creada con hash, grupo discrepante rechazado, atributos técnicos ignorados, desactivación y auditoría guardadas. | Aprobado en SQLite y PostgreSQL reversible |
| FIN-14 | Categoría y subcategoría ficticia vinculada | Se aceptó la relación correcta y se rechazaron la relación inválida y la categoría inactiva. La etiqueta original se conservó al renombrar. | Aprobado en SQLite y PostgreSQL reversible |
| FIN-15 | Casos en dos sedes, distintos instantes y política nueva | Umbral inválido rechazado, política efectiva según instante, filtro ajeno vacío, fecha inválida 400, reporte Excel con el total filtrado. | Aprobado en SQLite y PostgreSQL reversible |
| FIN-16 | Aviso interno duplicado, correo de memoria y revocación de sede | Encolado único, reintento tras fallo simulado, procesamiento aceptado y cancelación cuando se revoca acceso. | Aprobado en SQLite y PostgreSQL reversible, sin SMTP real |
| FIN-17 | Ciclo de resolución, evidencia y adjunto privado | Continuaron operativos devolución, aprobación, comunicación, cierre, reapertura y revocación de descarga. | Aprobado en SQLite y PostgreSQL reversible |
| FIN-18 | Respaldo, migraciones 0016 y 0017 y comparación | Respaldo leído con `pg_restore`. Los valores anteriores de 13 tablas resultaron iguales tras migrar y revertir las pruebas. | Aprobado en PostgreSQL local |
| FIN-19 | Navegador real, SMTP, TLS, Linux y GitHub Actions | Sin ejecución en esos entornos en esta intervención. | Pendiente |

## Validación del expediente desde la interfaz

| Caso | Entrada y precondición | Resultado obtenido | Estado y entorno |
|---|---|---|---|
| UI-01 | Cuenta técnica, director de la sede y alta ficticia | El encargado creado en OIRS apareció en el selector del director y quedó asignado al guardar. El director ajeno no vio el caso. | Aprobado en Edge y SQLite temporal |
| UI-02 | Encargado asignado y director de la misma sede | Se registró una gestión y se guardó un borrador. El director devolvió la respuesta, se corrigió en una versión nueva y el director aprobó. | Aprobado en Edge y SQLite temporal |
| UI-03 | Respuesta aprobada y evidencia ficticia de comunicación | El botón de cierre no apareció antes de la comunicación efectiva. Tras registrarla, el encargado cerró. La reapertura quedó disponible para el director y exigió motivo. | Aprobado en Edge y SQLite temporal |
| UI-04 | Expediente reabierto, coordinador DSM y director de destino | La reasignación cambió la sede visible. La sede de origen perdió acceso al expediente en su bandeja. | Aprobado en Edge y SQLite temporal |
| UI-05 | Resuelto histórico y pérdida de alcance del responsable de un caso respondido | La reapertura conservó la fecha anterior en el evento. El reemplazo autorizado preservó la evidencia y permitió cerrar. | Aprobado en PostgreSQL reversible y SQLite automatizado |

Se usó Microsoft Edge sin ventana y se interactuó con los formularios y botones de OIRS vía Chrome DevTools Protocol. PostgreSQL se verificó separadamente con el cliente de Django y transacciones revertidas. Las primeras pasadas de navegador detectaron que una gestión guardada recargaba el detalle sin confirmación y que el servidor de pruebas conservaba la plantilla anterior hasta reiniciarse. La pasada completa posterior terminó con código de salida cero.

## Confirmación y avisos por correo

| Caso | Verificación | Resultado y entorno |
|---|---|---|
| MAIL-01 | CSRF, código de seis dígitos, coincidencia de destinatario y reto de un solo uso | Aprobado con correo en memoria. Se rechazó enviar el código privado al destinatario equivocado y duplicar el alta con el mismo reto. |
| MAIL-02 | Alta y confirmación tras commit, con huella en base | Aprobado en SQLite y en PostgreSQL con transacción reversible y correo en memoria. |
| MAIL-03 | Fallo de envío posterior al alta | Aprobado en SQLite y PostgreSQL. Se conservó la solicitud. Se simuló el fallo con una excepción. |
| MAIL-04 | Respuesta publicada y cierre con dirección verificada | Aprobado en SQLite y PostgreSQL con correo en memoria. Los avisos no incluyeron el texto de la respuesta ni el código privado. |
| MAIL-05 | Entrega Gmail desde el navegador integrado | Pendiente de demostración con una dirección controlada por la persona que valida. La recepción de una prueba directa de `send_mail` fue informada por el usuario. |
| ADM-01 | Superusuario activo sin grupos y funcionarios de dos sedes | Se verificaron en Edge la creación de una cuenta operativa, asignación, reapertura y reasignación, con copia de los atributos de acceso en SQLite temporal. Se verificaron la bandeja global y accesos administrativos de la cuenta existente en PostgreSQL en modo de solo lectura. |

