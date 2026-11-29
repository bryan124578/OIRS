# Avance de finalización de OIRS

## Etapa A · Revisión y respaldos

Terminada. Se revisaron modelos, migraciones, formularios, vistas, permisos, comandos, plantillas y pruebas. La línea base pasó 67 pruebas en SQLite en memoria. PostgreSQL tenía las migraciones de gestión 0001 a 0008 aplicadas.

Los respaldos quedaron fuera del proyecto, en `%USERPROFILE%\OIRS-respaldos`. El respaldo PostgreSQL es `oirs_antes_finalizacion_20261127_220739_018939.dump`, verificado con inventario y lectura completa de `pg_restore`. El respaldo fuente es `codigo_oirs_antes_finalizacion_20261127_220739_018939.zip`, con 46 archivos y verificación ZIP satisfactoria. Se excluyeron `.env`, entorno virtual, respaldos y cachés.

| Registros | Antes de la intervención |
| --- | ---: |
| Requerimientos, historial y notificaciones de Django | 7, 4 y 3 |
| Encuestas, establecimientos y feriados de Django | 2, 4 y 0 |
| Usuarios, grupos y asignaciones | 1, 4 y 1 |
| Permisos, permisos de grupo, membresías y permisos directos | 52, 5, 0 y 0 |
| Registros Admin, tipos de contenido, migraciones y sesiones | 2, 13, 26 y 2 |
| Tablas heredadas solicitudes, usuarios, establecimientos y encuestas_satisfaccion | 4, 3, 3 y 3 |

Las tablas heredadas externas al ORM requieren una decisión de procedencia antes de integrarlas. No se importaron ni alteraron. El cambio más delicado pendiente es trasladar bandeja, plazos, informes e historial de los tres estados actuales a un flujo con aprobación, comunicación y cierre, conservando las resoluciones históricas.

## Etapas B, C, D y G · Cambios parciales

- Se aplicó la migración aditiva `0009_seguimiento_privado`. El alta devuelve folio y código aleatorio de 256 bits. La consulta exige ambos mediante POST con CSRF. La base conserva solo una huella SHA-256. La huella vacía impide consultar solicitudes anteriores por el folio solo.
- La cuenta técnica puede reemitir códigos en una terminal interactiva tras verificar la identidad por un canal autorizado. El comando registra la operación en el historial administrativo sin guardar el código. La verificación del canal es humana. No hay recuperación autoservicio.
- Se corrigieron mensajes que describían como simuladas funciones persistentes. Se conservó la advertencia académica y la indicación de usar datos ficticios.
- Se prepararon siete cuentas de demostración con contraseña inutilizable. Se agregaron seis asignaciones. La segunda ejecución conservó cuentas y contraseñas existentes. Los permisos siguen siendo los de la matriz de la fase 3.7.
- En PostgreSQL se verificaron el alta 201, la consulta válida 200 y los rechazos 403, 404 y 405. La prueba ficticia se revirtió. La comparación de diez tablas confirmó conservación de contenido, incluida la de las tablas heredadas. Las secuencias pueden avanzar pese a la reversión.

La suite posterior pasó 70 de 70 pruebas, incluida una reemisión con autenticación simulada y auditoría en SQLite. Django no detectó incidencias ni migraciones pendientes. `pip check` no encontró conflictos. `check --deploy` mantuvo cuatro advertencias de TLS en HTTP local. Se verificó la sintaxis JavaScript en Node.js.

## Continuación · Registro identificado, responsabilidad y gestiones

El alta web identificada recopila nombres, apellidos, documento, medio de respuesta y contacto condicional. Django valida y normaliza el RUT por módulo 11 y admite documento alternativo. La migración 0010 agrega la relación Solicitante y campos estructurados de tipo y categoría. Se verificó un alta ficticia 201 en PostgreSQL, se revirtió y se comparó el contenido histórico. Los clientes JSON antiguos que omiten todos los campos de identidad conservan compatibilidad. Subcategorías y adjuntos siguen pendientes.

La migración 0011 agrega el responsable y el historial de gestiones. El encargado de una sede asignada puede asumir una solicitud abierta sin responsable y registrar gestiones desde el detalle. El coordinador DSM puede hacerlo para «Otro / No corresponde». La asignación y cada gestión registran autor y fecha. Los directores conservan acceso de consulta; la aprobación aún se desarrolla. No hay rutas de edición o eliminación de gestiones. La asignación se verifica bajo bloqueo de fila.

La suite pasó 73 pruebas en SQLite. En PostgreSQL se verificaron el rechazo 404 por sede ajena, la asignación y gestión 201 y el detalle 200. Se revirtió el caso ficticio y se comprobó que los registros anteriores conservaron sus valores comparados. Django informó cero incidencias y cero migraciones pendientes. Quedaron preparadas las variables SMTP y los backends locales de consola y memoria. No se probó SMTP real ni se conectaron los envíos al expediente.

## Continuación · Ciclo de resolución

Se implementaron borradores con investigación, antecedentes, acciones, resultado, justificación cuando corresponde, texto formal y medio. El encargado responsable remite a revisión tras registrar una gestión. El director de la sede puede aprobar o devolver con observaciones. Para casos municipales se exige un coordinador DSM distinto del autor y el permiso explícito `gestion.review_respuesta_municipal`. Una devolución genera una versión nueva al corregir; la versión previa y su decisión se conservan.

El expediente registra intentos, comunicaciones fallidas y comunicaciones efectivas con evidencia. El correo envía un aviso sin texto de la respuesta ni código privado después del commit. La aceptación del backend se distingue de la entrega efectiva. Los fallos pueden reintentarse. El cierre exige una aprobación válida y comunicación efectiva con evidencia. Una reapertura exige motivo, conserva versiones y oculta la publicación previa. El cumplimiento usa la comunicación efectiva. Los resueltos de la etapa heredada se muestran aparte en indicadores y quedan indeterminados para cumplimiento.

El endpoint anterior de cambio de estado devuelve 409 a una cuenta habilitada. Django Admin deja estado, etapa y establecimiento histórico en solo lectura. El detalle, filtros, dashboard, reportes y avisos se integraron al ciclo. El flujo se comprobó en PostgreSQL con alta y gestión ficticias, rechazo de autoaprobación y acceso ajeno, devolución, nueva versión, aprobación, correo en memoria, comunicación, cierre, seguimiento y reapertura. Se verificaron los reportes y la reversión sobre 13 tablas. La migración 0012 quedó aplicada. El respaldo verificado es `%USERPROFILE%\OIRS-respaldos\oirs_antes_resolucion_20261127_232041_764006.dump`.

## Reasignación y modo kiosco

El coordinador DSM con alcance global puede reasignar una solicitud abierta a otra sede activa con justificación. Se registra el origen y destino, se retira la responsabilidad incompatible con la nueva sede y se notifica a los encargados autorizados del destino. La sede de origen pierde acceso al expediente. Una respuesta anterior queda en el historial y la nueva sede debe someter su propia versión a revisión. La migración 0013 se aplicó en PostgreSQL. La prueba de reasignación forma parte de las 76 pruebas aprobadas en SQLite.

La encuesta admite el modo kiosco desde la casilla del formulario o mediante `/?kiosco=1`. La confirmación exitosa permanece durante 20 segundos y luego se limpia el formulario sin volver a enviarlo. Al iniciar otra respuesta se cancela el temporizador. El temporizador se comprobó con Node y un navegador simulado. La comprobación visual queda pendiente.

La migración 0014 agrega calidad de atención, claridad de la información, trato recibido y sede opcional. Las dimensiones son preliminares y usan escala de 1 a 5. Las dos encuestas históricas mantuvieron sus valores y dejaron vacíos los campos nuevos. En PostgreSQL se comprobó una encuesta anónima con CSRF (HTTP 201), el incremento del indicador de la sede y la reversión del registro ficticio. En SQLite se aprobaron 77 pruebas.

## Adjuntos, registro presencial y delegación

La migración 0015 crea `AdjuntoPrivado`. El archivo se guarda dentro de la base y la descarga aplica el alcance vigente del expediente. El alta ciudadana admite un adjunto; el responsable puede adjuntar a una gestión o comunicación del expediente antes del cierre. La descarga queda fuera del seguimiento público. Se verificaron siete expedientes históricos antes y después de aplicar la migración y de revertir las pruebas ficticias. Respaldo leído con `pg_restore` en `%USERPROFILE%\OIRS-respaldos\oirs_antes_adjuntos_20261127_234828_654433.dump`.

El coordinador local puede usar **Registrar como atención presencial** en sus sedes activas. El coordinador DSM con alcance global puede usarlo en las sedes activas. El historial de creación conserva al funcionario. El director de la sede o el coordinador DSM con alcance global pueden delegar a un encargado habilitado, con motivo, antes de la revisión. Si existía un borrador, queda conservado y el nuevo responsable crea otra versión.

El dashboard y los reportes incluyen conteo y promedio de respuestas válidas por dimensión de satisfacción. Se agregaron plantillas systemd para programar la tarea en un servidor Linux y se corrigieron los textos del formulario, el canal de ingreso y la ayuda de plazos, conservando el aviso académico y de privacidad.

La sección de roles permite administrar establecimientos y feriados a cuentas con alcance global, rol de administrador y permisos Django explícitos. Las altas y cambios quedan en la bitácora administrativa. La sede de derivación municipal queda protegida en la interfaz OIRS. Se agregaron plantillas para Nginx y Gunicorn y un flujo de pruebas de GitHub Actions. Validación local: 82 pruebas en SQLite, alta y edición de un feriado con bitácora en PostgreSQL y reversión, y límite de subida HTTP 413. Las plantillas requieren validación en Linux y GitHub.

## Cierre local de administración, reportes y avisos

- El superusuario activo con alcance global crea y edita cuentas operativas, valida y restablece contraseñas, activa o desactiva, elige un rol operativo y gestiona sedes. La operación queda en la bitácora. Las cuentas técnicas y los privilegios directos se reservan al mecanismo técnico existente.
- Los catálogos administrables se utilizan en el formulario público. La relación categoría–subcategoría se valida en el servidor y las etiquetas originales se conservan. Se cargaron las ocho categorías preliminares existentes sin inventar subcategorías.
- Se incorporaron políticas versionadas de plazos, parámetros validados, cambios auditados y confirmación del posible recálculo al modificar fechas de feriados.
- La bandeja, el panel y las descargas utilizan los mismos filtros y el alcance vigente. Se agregaron distribuciones por tipo, categoría y resultado, devueltas, abiertas sin responsable y tiempo promedio con evidencia.
- La auditoría consolidada ofrece una vista global de las últimas 100 operaciones a la cuenta técnica autorizada. Los avisos internos incluyen ausencia de encargado, asignación y fallos de comunicación. La cola de correos internos se procesa solo tras configuración explícita; se verificó con correo en memoria.
- Migraciones 0016 y 0017 aplicadas. Respaldo comprobado con `pg_restore` en `%USERPROFILE%\OIRS-respaldos\oirs_antes_configuracion_20261128_003309_102807.dump`. Se compararon los valores históricos de 13 tablas y se revirtieron seis flujos ficticios en PostgreSQL. Se aprobaron 86 pruebas SQLite y se repitió en PostgreSQL la verificación del reintento de correo en memoria.

## Validación funcional en navegador

La asignación se presenta en el detalle con el nombre del responsable, los candidatos habilitados y un mensaje explícito si no hay candidatos. La cuenta candidata debe estar activa, tener el rol de coordinación de establecimiento y tener asignada la sede del caso. El director de la sede o coordinación DSM realizan la asignación. Las acciones operativas preceden al historial y el expediente indica el paso necesario según el rol y la etapa.

El cierre se ofrece al responsable después de registrar comunicación efectiva con evidencia. La reapertura se ofrece a la dirección de la sede o coordinación DSM y requiere motivo. En casos resueltos históricos, el sistema identifica la condición y conserva en el evento la fecha anterior cuando existe. Si el responsable pierde el alcance después de la aprobación o comunicación, puede sustituirse de forma auditada sin invalidar la aprobación ni la evidencia existente.

En Microsoft Edge, con una base SQLite temporal, se comprobó la creación de cuenta desde OIRS, el alta pública, la separación entre dos sedes, la asignación, la investigación, el borrador, la devolución y corrección, la aprobación, la comunicación, el cierre, la reapertura y la reasignación. En PostgreSQL se comprobaron seis flujos con reversión y comparación de huellas y recuentos de ocho tablas. Respaldo verificado en `%USERPROFILE%\OIRS-respaldos\oirs_antes_verificacion_flujo_20261128_010603_217886.dump`. No se requirieron migraciones.

## Correo ciudadano y verificación

La migración 0018 registra si se verificó la dirección asociada a cada expediente. El formulario solicita un código temporal de seis dígitos. La aplicación conserva solo su huella temporal en la caché, limita los intentos y consume el reto en una sola alta. Tras guardar en PostgreSQL, la confirmación usa el código privado generado durante la solicitud, sin persistirlo en texto plano. Una falla de correo conserva el expediente y los datos de seguimiento se muestran en pantalla.

Se habilitaron los avisos de respuesta publicada y cierre para direcciones verificadas. La cola interna admite avisos de asignación y comprueba el responsable vigente. Se verificaron confirmación, reutilización del reto rechazada, fallo de envío y comunicación y cierre con correo en memoria en PostgreSQL y datos ficticios revertidos. El respaldo verificado es `%USERPROFILE%\OIRS-respaldos\oirs_antes_correo_20261129_043016_430478.dump`.

La administración general podía ver expedientes pero las acciones de coordinación global exigían pertenecer al grupo DSM. Se corrigió la condición para el superusuario activo, sin añadirlo a un grupo. Su rol técnico por sí solo conserva las restricciones de aprobación y cierre. La cuenta existente se comprobó en PostgreSQL con una transacción de solo lectura. La asignación, la reapertura y la reasignación se probaron en Edge con sus atributos de acceso reproducidos en la base temporal de evaluación. La suite final pasó 93 pruebas.

## Pendientes

- Validar el envío integrado desde el navegador con SMTP autorizado. La recuperación automática sigue deshabilitada y se conserva la reemisión manual autorizada.
- Validar SMTP real, direccionamiento de funcionarios, HTTPS, retención de adjuntos y análisis antimalware.
- Validación visual en navegador, ejecución en GitHub y revisión de Nginx, Gunicorn y systemd en Linux. No se realizó publicación ni despliegue.
