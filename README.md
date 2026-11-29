# Sistema de Gestión de Satisfacción y Requerimientos (DSM Padre Las Casas)

## Revisión de finalización en curso

Consulta [avance_finalizacion.md](avance_finalizacion.md) y [reglas_negocio.md](reglas_negocio.md) para conocer el estado de implementación. El seguimiento usa **folio y código privado**, entregados al finalizar el alta. Los registros anteriores requieren una reemisión controlada con `python manage.py reemitir_seguimiento PLC-0001`, desde una terminal privada y tras verificar por separado la identidad del solicitante. Se exige la cuenta técnica y la contraseña se solicita sin eco. El código anterior se invalida.

`python manage.py preparar_usuarios_demo` prepara las cuentas nuevas con contraseña inutilizable, sus grupos y sus asignaciones. En un entorno de evaluación, configura una clave individual con `python manage.py changepassword oirs_pulmahue` y repite para las cuentas autorizadas. El comando de preparación preserva las cuentas existentes. La matriz de la fase 3.7 sigue vigente mientras se desarrolla el flujo operativo.

El alta web requiere datos de identificación y un medio de respuesta. Usa datos ficticios en esta instalación. El encargado de un establecimiento asignado puede abrir una solicitud pendiente, seleccionar **Asumir responsabilidad** y registrar gestiones desde el detalle. En solicitudes «Otro / No corresponde» la operación corresponde al coordinador DSM. El detalle permite tramitar, revisar, comunicar y cerrar una respuesta institucional con evidencia. Los estados de los expedientes históricos conservan su significado.

El correo se configura con `OIRS_EMAIL_BACKEND` y las variables `OIRS_SMTP_*` de `.env.example`. En desarrollo, el backend predeterminado es consola. Las pruebas usan memoria. La conexión SMTP real requiere un remitente autorizado y las credenciales del servidor. Los avisos internos tienen una cola opcional y el aviso manual de respuesta conserva su propio registro de envío.

## Requisitos

- Python 3.13+
- PostgreSQL con una base y una cuenta habilitadas para el proyecto
- Dependencias de `requirements.txt` en el entorno virtual

## Puesta en marcha local

1. Si aún no tienes un entorno local, créalo con `python -m venv .venv`, actívalo con `.\.venv\Scripts\Activate.ps1` e instala las dependencias con `python -m pip install -r requirements.txt`.
2. Copia la plantilla con `Copy-Item .env.example .env` y completa las variables en el archivo local. Las variables ya definidas en el entorno del proceso tienen precedencia.
3. Ejecuta `python manage.py check` para revisar la configuración y `python manage.py runserver` para abrir el prototipo en `http://127.0.0.1:8000/`.

| Variable | Configuración |
| --- | --- |
| `SECRET_KEY` | Obligatoria. Usa un valor aleatorio propio para cada entorno. Puedes generarlo localmente con `python -c "import secrets; print(secrets.token_urlsafe(64))"`. Guárdalo en `.env` o en el entorno del proceso. |
| `DEBUG` | Usa `True` para desarrollo local y `False` fuera de desarrollo. Su valor predeterminado es `False`. |
| `ALLOWED_HOSTS` | Lista de hosts separados por comas y sin esquema ni puerto. Por defecto usa `localhost,127.0.0.1`. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Obligatorias. Usa la base y la cuenta asignadas a OIRS. Mantén `.env` fuera del repositorio. |
| `DB_HOST`, `DB_PORT` | Valores predeterminados `localhost` y `5432`. |

La portada se puede abrir sin tablas de OIRS. Para usar Django Admin y las operaciones persistentes se necesita una base con el esquema y las tablas de autenticación y sesiones ya preparados. En una instalación nueva, coordina la aplicación de las migraciones con quien administra la base antes de habilitar esos flujos.

## Acceso y roles de OIRS

Desde la portada, pulsa **Iniciar sesión** o abre `/acceso/`. Usa una cuenta activa de Django. La cabecera muestra el nombre de usuario y sus roles. **Cerrar sesión** envía un POST con CSRF a `/salir/`. El acceso usa el sistema de contraseñas y sesiones de Django. `/admin/` sigue disponible para la administración técnica a cuentas habilitadas para ese sitio.

### Matriz preliminar aplicada

| Perfil | Registro y seguimiento públicos | Listado y detalle internos | Cambio de estado |
| --- | --- | --- | --- |
| Ciudadano sin autenticación | Sí | No | No |
| Administrador del sistema | Sí | Sí, con `gestion.view_requerimiento` | Sí, con `gestion.change_requerimiento` |
| Coordinador OIRS DSM | Sí | Sí, con `gestion.view_requerimiento` | Pendiente de validación |
| Coordinador OIRS de establecimiento | Sí | Solo establecimientos activos asignados, con `gestion.view_requerimiento` | Deshabilitado |
| Director de establecimiento | Sí | Solo establecimientos activos asignados, con `gestion.view_requerimiento` | Deshabilitado |

Esta política técnica es preliminar y requiere validación de la contraparte. La cuenta de superusuario existente conserva su acceso global. Las cuentas sin rol OIRS mantienen acceso a las funciones públicas. Si una cuenta pertenece a un grupo de establecimiento y a uno global, prevalece el alcance local y el cambio de estado sigue deshabilitado. Lo mismo ocurre si tiene permisos directos adicionales. La bandeja, el detalle, los filtros, el panel y Django Admin aplican el alcance en el servidor.

`python manage.py preparar_roles_oirs` crea los cuatro grupos preliminares y configura solo los permisos de los grupos nuevos. Puedes ejecutarlo de nuevo y conservará los grupos existentes. Usa Django Admin para asignar grupos únicamente a cuentas autorizadas. Los roles de OIRS pueden operar sin `is_staff`. Reserva `is_staff` para cuentas que necesiten acceder al sitio de administración técnica.

### Administración de asignaciones

`AsignacionEstablecimiento` vincula una cuenta con un establecimiento. La combinación es única y se admite más de una asignación por cuenta. Para administrarlas, entra en Django Admin con la cuenta de superusuario global y abre **Asignaciones de establecimientos**. En el entorno de pruebas, coloca al usuario ficticio en el grupo local correspondiente, agrega una asignación a un establecimiento activo y prueba la bandeja y el panel desde OIRS. La asignación por sí sola no concede acceso. Se requieren una cuenta activa, el grupo y el permiso de lectura. Usa `is_staff` únicamente si la cuenta está autorizada a entrar a Django Admin.

Una cuenta sin asignaciones activas recibe HTTP 403. Los filtros ajenos devuelven una lista vacía y la URL de detalle fuera del alcance responde HTTP 404. Con acceso local, el panel cuenta únicamente las encuestas vinculadas a requerimientos de los establecimientos asignados. Las encuestas anónimas sin vínculo se incluyen en el panel global. El seguimiento público conserva su respuesta mínima por folio. La contraparte aún debe validar el uso de múltiples asignaciones, qué hacer con «Otro / No corresponde» y quién puede cambiar estados en el futuro.

## Registro público de requerimientos

Abre la portada y selecciona **Registrar una solicitud**. Completa los campos con datos ficticios y envía el formulario. La confirmación muestra el folio generado después de guardar en PostgreSQL. Si Django rechaza los datos, el formulario conserva lo escrito y muestra los errores. Mientras se espera la respuesta, el formulario bloquea otro envío. Si se pierde la respuesta, verifica el registro en Django Admin antes de volver a enviarlo.

El formulario usa `POST /api/requerimientos/` con JSON y el encabezado `X-CSRFToken`. Django valida las opciones del prototipo, los campos obligatorios, las longitudes y el correo opcional. La respuesta pública contiene únicamente el ID, folio, estado y fecha de alta. El nombre y el RUT quedan vacíos porque el formulario público no los solicita. El esquema actual guarda el tipo en el asunto y el tipo, la categoría y el canal en la descripción.

El nuevo folio se puede consultar desde **Seguimiento**. La bandeja interna muestra los requerimientos de PostgreSQL a cuentas autorizadas. El panel presenta indicadores agregados de PostgreSQL.

## Seguimiento público por folio

En la portada, abre **Seguimiento**, ingresa el folio y su código privado y pulsa **Consultar estado**. El formulario envía un POST con CSRF a `/api/requerimientos/seguimiento/`. La respuesta contiene el folio, el estado y la fecha de registro en Santiago y usa `Cache-Control: no-store`. Un folio con formato incorrecto recibe 400. Un folio inexistente o un código faltante o incorrecto recibe 404 con el mismo mensaje.

El endpoint permite hasta 15 intentos por dirección IP en una ventana de 60 segundos y luego responde HTTP 429 con `Retry-After: 60`. Usa la dirección que Django recibe en `REMOTE_ADDR` y la caché local en memoria del proceso. Varias personas detrás de la misma IP o del mismo proxy pueden compartir el límite. Cada proceso tiene su propio contador, la caché se puede reiniciar o desalojar entradas y quienes consulten desde varias IP pueden eludir un límite individual. El folio consecutivo debe ir acompa?ado del código privado. El límite compartido queda pendiente para despliegues con varios procesos. Para una publicación institucional habría que acordar un control de acceso al seguimiento y una limitación compartida en la infraestructura de despliegue.

## Bandeja interna de requerimientos

1. Ejecuta `python manage.py runserver` e inicia sesión en `http://127.0.0.1:8000/acceso/` con una cuenta activa y un rol habilitado para lectura.
2. Regresa a `http://127.0.0.1:8000/` en el mismo navegador y abre **Bandeja de solicitudes**. Puedes usarla con cualquier perfil visual seleccionado porque el acceso lo decide Django.
3. Busca `PLC-0001` o `PLC-0002`, combina el folio con **Pendiente** y un establecimiento de la lista, y abre **Detalle**. **Restablecer** limpia los filtros.

El listado usa `GET /api/requerimientos/` con los filtros opcionales `folio`, `estado` y `establecimiento`. El filtro y el detalle usan el nombre del catálogo relacionado. Las cuentas globales pueden consultar establecimientos inactivos con registros históricos. El detalle usa `GET /api/requerimientos/<folio>/detalle/` y agrega la descripción al resumen. Ambas rutas devuelven HTTP 401 sin sesión, HTTP 403 para una cuenta sin acceso y `Cache-Control: no-store`. El listado recupera todos los resultados dentro del alcance que coinciden con los filtros y aún carece de paginación.

## Cambio de estado

Para probar este flujo, crea un requerimiento ficticio nuevo desde la portada y guarda su folio. Inicia sesión desde **Iniciar sesión** con una cuenta de administrador de OIRS que tenga `gestion.view_requerimiento` y `gestion.change_requerimiento`. Vuelve al prototipo, busca ese folio en la bandeja y abre **Detalle**. Selecciona **Pendiente**, **En proceso** o **Resuelto**, pulsa **Guardar cambio** y confirma. El modal muestra el resultado y la bandeja actualiza sus filas conservando los filtros. Si el estado nuevo queda fuera del filtro activo, la fila deja de aparecer. Consulta luego el mismo folio desde **Seguimiento**.

La escritura usa `POST /api/requerimientos/<id>/estado/` con CSRF y un objeto JSON con `status`. Los valores admitidos son `PENDIENTE`, `EN_PROCESO` y `RESUELTO`. Los valores inválidos reciben HTTP 400 y un requerimiento inexistente recibe HTTP 404. PostgreSQL bloquea la fila durante el cambio. Si dos personas guardan estados distintos para la misma solicitud, el historial registra los cambios efectivos en el orden de guardado y el último queda como estado vigente.

## Historial de requerimientos y resolución

`HistorialRequerimiento` registra el requerimiento, la acción, la cuenta responsable cuando corresponde, la fecha y hora, el estado anterior y el nuevo. Se registra una **Creación** al dar de alta desde el formulario público o Django Admin y un **Cambio de estado** para cada cambio efectivo. El alta pública queda sin cuenta responsable. El alta administrativa y los cambios identifican la cuenta operadora. El estado y su movimiento se escriben en una sola transacción. Repetir el mismo estado conserva la fecha vigente, sin generar otro movimiento.

La fecha `Requerimiento.resuelto_en` se establece al entrar a **Resuelto**. Como regla preliminar, una reapertura limpia la fecha vigente, conserva la resolución anterior en el historial y permite registrar una fecha nueva cuando se vuelve a resolver. La migración dejó vacía la fecha de los requerimientos anteriores y no creó movimientos retroactivos. Las acciones previas a esta fase y otras ediciones, como cambios de descripción, no forman parte del historial. Las escrituras directas por SQL o por operaciones masivas del ORM quedan fuera de los flujos auditados.

El detalle interno muestra los movimientos en orden cronológico usando el alcance vigente del requerimiento. **Historial de requerimientos** en Django Admin permite consultarlos dentro del mismo alcance y bloquea altas, ediciones y eliminaciones directas. La relación protege contra el borrado de un requerimiento con historial. El seguimiento público conserva solo el folio, el estado y la fecha de registro.

Para validar en navegador, crea un requerimiento ficticio nuevo, abre su **Detalle** con una cuenta autorizada y revisa el movimiento **Creación**. Cambia el estado a **Resuelto** y verifica el responsable, la fecha y la hora. Si pruebas una reapertura, el movimiento anterior debe seguir visible. Consulta el mismo folio sin sesión para comprobar el estado público.

## Encuesta de satisfacción

Abre **Satisfacción** desde la portada. Selecciona un puntaje de 1 a 5 y, si deseas, agrega un comentario de hasta 500 caracteres sin datos identificatorios. Puedes responder sin iniciar sesión. Un envío exitoso muestra la confirmación y limpia el formulario. Mientras se está guardando, el formulario bloquea envíos simultáneos. Ante un error conserva la selección y el comentario.

El formulario envía JSON a `POST /api/encuestas/` con `X-CSRFToken`. Acepta un puntaje entero y un comentario opcional. La confirmación pública omite el identificador y el contenido de la respuesta. La ruta admite solo altas y carece de un listado o detalle público. Django guarda la encuesta sin vincularla a una cuenta ni a un requerimiento. El texto libre puede identificar a alguien si se introducen datos personales, por lo que el formulario pide omitirlos.

El modelo actual admite un puntaje general y un comentario. Las preguntas y el selector de establecimiento de la demostración se retiraron del formulario persistente. Cualquier evaluación por dimensión o establecimiento requiere validación previa. El panel usa únicamente los puntajes agregados.

**Modo kiosco pendiente de validación.** La propuesta es iniciar un plazo de 20 segundos únicamente después de confirmar el guardado, para retirar la confirmación y preparar la pantalla para la siguiente persona. Si alguien comienza a responder antes, se cancelaría el temporizador. El formulario se limpia inmediatamente después del guardado. El plazo y el retorno automático de la interfaz requieren aprobación.

## Panel de gestión e indicadores

Inicia sesión en OIRS con una cuenta autorizada con `gestion.view_requerimiento` y abre **Panel de gestión**. Cada entrada solicita los valores actuales a `GET /api/indicadores/`. La ruta devuelve HTTP 401 sin sesión y HTTP 403 para cuentas sin permiso o sin asignación local válida. El endpoint devuelve agregados del alcance de la cuenta y usa `Cache-Control: no-store`. Si falla la conexión a la base, responde HTTP 503 con un mensaje genérico.

| Indicador | Cálculo |
| --- | --- |
| Total de requerimientos | Conteo de todos los requerimientos guardados, incluidas las pruebas anteriores. |
| Pendientes, en proceso y resueltos | Conteos independientes de `PENDIENTE`, `EN_PROCESO` y `RESUELTO`. |
| Porcentaje de resolución | Resueltos ÷ total × 100, con hasta dos decimales. Si el total es cero, la API devuelve 0 y el panel muestra un guion. |
| Distribución por establecimiento | Conteo agrupado por la relación con el catálogo. Las barras muestran la proporción del total. |
| Encuestas respondidas | Conteo global o de las encuestas vinculadas a requerimientos dentro del alcance local. |
| Satisfacción promedio | Media aritmética de los puntajes de 1 a 5, con hasta dos decimales. Sin puntajes válidos, la API devuelve `null` y el panel muestra un guion. |
| Distribución de puntuaciones | Conteo por puntaje de 1 a 5, incluidos los niveles con cero respuestas. Las barras usan como denominador el total de puntajes válidos. |

Los datos son acumulados. La fórmula de resolución, la interpretación del promedio, las comparaciones por establecimiento y el cálculo de plazos son preliminares y requieren validación institucional. El panel agrupa por el establecimiento relacionado. Las cuentas globales incluyen establecimientos inactivos con registros históricos. Se retiraron del panel las acciones de exportación e impresión de la demostración.

## Plazos y vencimientos preliminares

La bandeja y el detalle muestran la fecha límite y la situación del plazo. El filtro **Situación del plazo** se puede combinar con folio, estado y establecimiento. Los datos y los indicadores del panel respetan el alcance de la cuenta. El seguimiento público conserva sus tres campos y no expone el cálculo interno.

- `OIRS_PLAZO_DIAS_HABILES` tiene valor predeterminado **15**. `OIRS_UMBRAL_VENCIMIENTO_DIAS_HABILES` tiene valor predeterminado **3**. Para cambiarlos, define enteros en `.env` o en el entorno del proceso y reinicia Django. El plazo debe ser positivo y el umbral debe estar entre cero y el plazo.
- Las fechas de registro, resolución y consulta se convierten a la zona horaria `America/Santiago`. El día de registro queda fuera del cómputo, incluso si la solicitud se registró en un fin de semana. El primer día hábil posterior cuenta como día 1. Se excluyen sábados, domingos y las fechas cargadas en **Feriados** de Django Admin. Cada fecha de feriado es única. El calendario se instala vacío y solo debe completarse con fechas autorizadas.
- Un requerimiento abierto está **Dentro del plazo** si le quedan más días hábiles que el umbral. Queda **Próximo a vencer** si le quedan entre cero y el umbral, contando desde el día siguiente a la consulta hasta la fecha límite inclusive. La fecha límite completa es válida hasta la medianoche local. Desde el día calendario siguiente queda **Vencido**, incluso si ese día es inhábil.
- Una resolución con fecha verificable queda **Resuelta dentro del plazo** si ocurrió a más tardar en la fecha límite local y **Resuelta fuera del plazo** si ocurrió después. Los registros resueltos sin fecha o con fechas inconsistentes quedan con **Cumplimiento indeterminado**. No se completaron fechas históricas.
- Una reapertura conserva la fecha de registro y el mismo criterio de cómputo. La fecha de resolución vigente se limpia y el historial conserva las resoluciones anteriores. El requerimiento se clasifica nuevamente como abierto usando su plazo original.

El panel muestra próximos a vencer, vencidos, el desglose de las seis situaciones y el porcentaje **preliminar** de cumplimiento. El porcentaje divide las resoluciones dentro del plazo por las resoluciones evaluables y muestra un guion si ese denominador es cero. Las indeterminadas quedan fuera del porcentaje. El calendario y la configuración vigentes se aplican en cada consulta, por lo que cambiar los feriados o el plazo puede recalcular clasificaciones anteriores. El sistema todavía carece de calendarios versionados y de reglas diferenciadas por tipo de solicitud. Los indicadores no constituyen evidencia de cumplimiento legal.

Para validar desde el navegador, abre **Bandeja de solicitudes**, filtra por **Cumplimiento indeterminado** y revisa un resuelto histórico. Compara un detalle con el panel. Prueba altas o cambios de feriados en un entorno de prueba, usando una cuenta global autorizada en Django Admin.

## Catálogo preliminar de establecimientos

`Establecimiento` tiene un ID, un nombre único de hasta 120 caracteres y un indicador `activo`. Cada `Requerimiento` tiene una clave foránea obligatoria con protección `PROTECT` y conserva el texto original en `establecimiento_original`. En Django Admin se puede buscar el catálogo por nombre y filtrar por estado activo. Los asociados a requerimientos se pueden desactivar y conservan su uso histórico. El formulario ciudadano ofrece y acepta solo opciones activas.

El catálogo inicial conserva los nombres históricos y las opciones existentes del prototipo: CESFAM Padre Las Casas, CESFAM Pulmahue, CESFAM Conunhuenu y «Otro / No corresponde». Esta última es una opción genérica. La contraparte debe validar el catálogo antes de tratarlo como institucional.

La migración `0002_catalogo_establecimientos` crea el catálogo, conserva el texto bajo `establecimiento_original` y añade la referencia inicialmente opcional. `0003_asociar_establecimientos` asocia por coincidencia exacta y detiene el proceso si encuentra nombres vacíos, con espacios en los bordes o variantes ambiguas por mayúsculas o normalización Unicode. `0004_establecimiento_obligatorio` exige que la referencia esté presente. El campo de texto sigue disponible como evidencia histórica.

Para validar desde el navegador, abre el formulario ciudadano y comprueba las opciones activas. Con una cuenta autorizada, filtra la bandeja por CESFAM Pulmahue y revisa el detalle y la distribución en el panel. En `/admin/`, abre **Establecimientos** para comprobar la búsqueda y el filtro de activos.

## Notificaciones internas

La campana aparece en la cabecera de las cuentas autenticadas con acceso a requerimientos. Muestra el número de avisos sin leer. En **Notificaciones** puedes abrir el detalle interno asociado y marcar cada aviso como leído. Abrir el detalle conserva el estado de lectura. El conteo se actualiza al cargar la portada, al abrir el panel, al volver a la pestaña y después de marcar un aviso.

`NotificacionInterna` guarda el destinatario, el requerimiento, el tipo, la fecha de creación y la fecha opcional de lectura. Existe un aviso por combinación de destinatario, requerimiento y tipo. El alta de un requerimiento desde OIRS o Django Admin crea el aviso **Nuevo requerimiento** dentro de la transacción de alta. Los destinatarios son las cuentas activas que pueden ver ese requerimiento según la matriz y el alcance vigentes en el momento de generar el aviso. Cada consulta o cambio de lectura vuelve a aplicar el alcance. Una reasignación, sede inactiva o pérdida de permiso puede ocultar avisos que permanezcan guardados.

El listado devuelve tipo, folio, fecha del aviso, estado de lectura y enlaces internos. Los nombres, RUT, contactos, asuntos y descripciones quedan fuera del aviso. El endpoint requiere sesión. La lectura individual requiere POST con CSRF y solo modifica la fila del destinatario autorizado.

Puedes ejecutar el comando desde la raíz del proyecto.

```text
python manage.py generar_alertas_plazo
python manage.py generar_alertas_plazo --requerimiento 7
```

El primer comando revisa los requerimientos abiertos y el segundo limita la detección al ID indicado. El comando utiliza `OIRS_PLAZO_DIAS_HABILES`, `OIRS_UMBRAL_VENCIMIENTO_DIAS_HABILES`, los feriados de Django Admin y la zona horaria `America/Santiago`. Crea avisos **Próximo a vencer** o **Vencido** según la situación al ejecutarlo. Un requerimiento que ya esté vencido solo genera el aviso vigente. El comando también puede avisar sobre registros abiertos anteriores cuando necesitan atención en la fecha de ejecución. La migración dejó la tabla vacía y no reconstruyó avisos históricos ni avisos de alta para registros anteriores.

Las reglas son preliminares. Los avisos conservan el evento detectado, aunque luego se resuelva el requerimiento. Una reapertura o un cambio de feriados pueden cambiar su situación en la bandeja. La deduplicación conserva el máximo de un aviso de cada tipo por destinatario y requerimiento. Todavía no hay ejecución programada, envío externo ni paginación del listado.

## Descarga de reportes en Excel y PDF

Instala las dependencias con `python -m pip install -r requirements.txt`. OIRS usa **openpyxl** para generar Excel, **ReportLab** para PDF y **pypdf** para verificar el contenido de los PDF en las pruebas.

- En **Bandeja de solicitudes**, aplica los filtros que quieras y pulsa **Descargar Excel** o **Descargar PDF**. Se exportan folio, establecimiento, fecha de registro, estado, fecha límite, situación del plazo y fecha de resolución si existe. Se aplican los filtros de folio, estado, establecimiento y situación del plazo.
- En **Panel de gestión**, los botones descargan los indicadores acumulados del alcance de la cuenta. El reporte incluye conteos por estado y establecimiento, resolución, satisfacción y puntajes, situaciones de plazo y cumplimiento preliminar.

Los cuatro archivos incluyen título, fecha de generación en `America/Santiago`, filtros aplicados y una nota sobre el carácter preliminar de los plazos y el cumplimiento. Los encabezados del PDF se repiten cuando el reporte ocupa varias páginas. Una bandeja sin coincidencias descarga un archivo válido con sus encabezados y un mensaje de ausencia de registros.

La ruta `GET /reportes/<reporte>/<formato>/` exige el mismo permiso y alcance que la bandeja y el panel. Devuelve HTTP 401 sin sesión, HTTP 403 sin acceso y HTTP 400 si los parámetros son inválidos, desconocidos o repetidos. Un filtro fuera del alcance produce un reporte vacío. Los archivos omiten nombres de ciudadanos, RUT, contactos, asuntos, descripciones y comentarios individuales. Excel guarda los valores de texto como texto, incluidos los que empiezan con caracteres de fórmula.

Los archivos se generan en memoria bajo demanda. El panel exporta los totales de su alcance y todavía carece de filtros propios. Las reglas de cumplimiento siguen pendientes de validación institucional.

## Comprobaciones de configuración

- `python manage.py check` revisa la configuración sin solicitar comprobaciones de base de datos.
- `python manage.py test gestion --settings=config.settings_test` ejecuta 86 pruebas. Incluye pruebas sin base, endpoints con dependencias simuladas y pruebas con cuentas y registros ficticios en SQLite en memoria. La aplicación utiliza PostgreSQL.
- `python manage.py check --deploy` revisa los ajustes de despliegue. Antes de publicar, configura HTTPS, cookies seguras y HSTS según el entorno y repite esta comprobación con los ajustes efectivos del despliegue.

En la comprobación real de la fase 2.1, el alta pública con CSRF devolvió HTTP 201 y el folio `PLC-0001`. Se cerró la conexión y se volvió a leer el registro ficticio `[Consulta] [PRUEBA FICTICIA FASE 2.1] 5752c77340` desde PostgreSQL. El registro quedó guardado.

El usuario confirmó el alta manual desde el navegador con el folio `PLC-0002`. Una consulta de solo lectura en `dsm_padre_las_casas` confirmó el registro con ID 2 y estado `Pendiente`. La prueba manual detectó caracteres sustituidos por signos de interrogación en la confirmación. Se corrigieron esos textos y los casos similares en la ayuda y los mensajes del formulario. Se verificó la codificación UTF-8 de la plantilla y su JavaScript integrado, así como de los módulos Python del alta. No se generó otro folio durante esta revisión.

En la fase 2.2, las nueve pruebas automatizadas con ORM simulado pasaron y Node.js comprobó la sintaxis del JavaScript integrado. En una sesión real de PostgreSQL en modo de solo lectura, el cliente de pruebas de Django consultó `PLC-0001` y `PLC-0002` por la ruta pública. Ambos devolvieron HTTP 200, estado `Pendiente` y fecha `2026-11-26`. La respuesta de cada folio contenía exactamente los tres campos públicos.

En la fase 2.3, pasaron las 14 pruebas automatizadas y la comprobación de sintaxis con Node.js. Una sesión real en modo de solo lectura en `dsm_padre_las_casas` comprobó el listado filtrado y el detalle de `PLC-0001` y `PLC-0002` con HTTP 200. La prueba invocó las vistas con una cuenta existente cuyos permisos verificó Django. El cliente de pruebas también confirmó HTTP 401 en ambas rutas sin sesión y HTTP 200 en la portada. La verificación del inicio de sesión interactivo corresponde al recorrido manual.

En la fase 2.4 pasaron las 19 pruebas automatizadas y se validó la sintaxis del JavaScript con Node.js. La comprobación en PostgreSQL creó el registro ficticio `PLC-0005`, identificado con `[PRUEBA FICTICIA FASE 2.4] 323906183c`. El alta devolvió HTTP 201. El cambio sin CSRF devolvió HTTP 403 y el cambio de `PENDIENTE` a `EN_PROCESO` con CSRF y permiso devolvió HTTP 200. Se verificó la persistencia tras reconectar y el seguimiento público devolvió «En proceso» con HTTP 200. La prueba inyectó en el cliente de Django una cuenta administrativa existente y conservó la validación real de CSRF y permisos. Se verificó que los estados previos siguieran iguales. El registro ficticio quedó guardado.

En la fase 2.5 se encontró una cuenta activa de superusuario y ningún grupo previo. Se crearon los cuatro grupos preliminares sin asignar miembros ni modificar la cuenta. Una segunda ejecución confirmó que el comando preserva esos grupos. Con PostgreSQL en modo de solo lectura, se verificaron los grupos y permisos, el listado autorizado con la cuenta existente y el seguimiento anónimo. El cliente de Django comprobó HTTP 200 en ambos formularios de acceso y HTTP 401 en el listado anónimo. Las 23 pruebas automatizadas pasaron. Para verificar el acceso desde el navegador, inicia sesión en `/acceso/`, comprueba el rol de la cabecera y abre la bandeja. Cierra sesión y comprueba que el listado directo en `/api/requerimientos/` responde HTTP 401 y que el seguimiento sigue disponible.

En la validación manual de la fase 2.5, el resolvedor del servidor no encontró el nombre `salir_oirs` al renderizar la cabecera autenticada. El archivo en disco sí contenía el nombre anterior, por lo que quedó sin confirmar por qué el proceso que falló no lo tenía registrado. Las rutas de sesión quedaron agrupadas bajo `oirs_auth`, con `oirs_auth:acceso` en `/acceso/` y `oirs_auth:salir` en `/salir/`. Las 24 pruebas pasaron, incluida la regresión que carga la portada con y sin sesión y comprueba el formulario de salida. El cierre exige POST con CSRF. Para la prueba manual, reinicia `runserver` si estaba abierto, carga la portada, inicia sesión y pulsa **Cerrar sesión**.

En la fase 2.6 pasaron las 28 pruebas automatizadas. Una prueba JavaScript con DOM y red simulados comprobó el bloqueo de envíos simultáneos y la limpieza tras el éxito. El alta anónima real devolvió HTTP 201 y, después de reconectar a `dsm_padre_las_casas`, se verificó la encuesta ficticia ID 1 con puntaje 4, comentario `[PRUEBA FICTICIA FASE 2.6] 8140efb572` y sin requerimiento asociado. El POST sin CSRF devolvió HTTP 403. Las consultas públicas al listado y al detalle devolvieron HTTP 405 y HTTP 404, respectivamente. La encuesta ficticia quedó guardada.

En la fase 2.7 pasaron las 32 pruebas automatizadas. Una prueba JavaScript con DOM y red simulados verificó la carga, el refresco, los datos vacíos y los errores. En una transacción de solo lectura de `dsm_padre_las_casas`, el endpoint invocado con una cuenta autorizada coincidió con SQL independiente: 5 requerimientos, 3 pendientes, 0 en proceso y 2 resueltos, para un 40 % de resolución. La distribución fue 3 en CESFAM Padre Las Casas y 2 en CESFAM Pulmahue. Hubo 2 encuestas, una con puntaje 4 y una con 5, con promedio 4,5. El endpoint respondió HTTP 401 sin sesión.

En la fase 3.1, antes de migrar `dsm_padre_las_casas`, se creó un respaldo PostgreSQL en formato personalizado fuera del proyecto, en `%USERPROFILE%\OIRS-respaldos\dsm_padre_las_casas_antes_fase_3_1_20261126_225802_256898.dump`. Se verificaron el inventario y la lectura completa del archivo con `pg_restore`. Se aplicaron las tres migraciones y se comparó el contenido de 5 requerimientos, 2 encuestas, 1 usuario y 4 grupos antes y después. Los cinco requerimientos quedaron vinculados y conservaron su texto original. La comprobación posterior, en PostgreSQL de solo lectura, verificó el formulario, el seguimiento, la bandeja, el detalle y el panel. Pasaron las 36 pruebas en SQLite en memoria. Django informó cero incidencias y cero migraciones pendientes.

En la fase 3.2 se verificó un segundo respaldo fuera del proyecto, en `%USERPROFILE%\OIRS-respaldos\dsm_padre_las_casas_antes_fase_3_2_20261126_230814_283356.dump`. La migración `0005_asignacion_establecimiento` creó la tabla de asignaciones y añadió el permiso de lectura a los dos grupos locales existentes. Se verificó que 5 requerimientos, 2 encuestas, 4 establecimientos, 1 usuario y 4 grupos conservaron su contenido. Las membresías y los permisos directos de los usuarios siguieron iguales y la tabla de asignaciones quedó vacía. Las 41 pruebas pasaron en SQLite en memoria. En PostgreSQL, las comprobaciones de solo lectura confirmaron el acceso global del superusuario existente, la administración de asignaciones y el seguimiento público. Django no informó cambios de modelo sin migración ni migraciones pendientes.

En la fase 3.3 se verificó el respaldo externo `%USERPROFILE%\OIRS-respaldos\dsm_padre_las_casas_antes_fase_3_3_20261126_232729_789924.dump` con `pg_restore`. Se aplicó `0006_historial_requerimientos`. Los 5 requerimientos previos, 2 encuestas, 4 establecimientos, 1 asignación, 1 usuario, 4 grupos y sus permisos conservaron su contenido. En la prueba real se creó `PLC-0006` con el marcador `[PRUEBA FICTICIA FASE 3.3] 9a516b932e`. Tras reconectar, se verificaron la creación, el cambio a **En proceso** por API y la resolución por Django Admin, con tres movimientos y la fecha de resolución. Repetir el cambio no generó otro movimiento. El historial administrativo rechazó la edición y el seguimiento público mostró **Resuelto** con los tres campos públicos. La prueba usó CSRF y la cuenta existente en el cliente de Django, sin un inicio de sesión interactivo. El registro ficticio quedó guardado. Las 46 pruebas automatizadas pasaron.

En la fase 3.4 se verificó con `pg_restore` el respaldo externo `%USERPROFILE%\OIRS-respaldos\dsm_padre_las_casas_antes_fase_3_4_20261126_233734_939088.dump`. La migración `0007_feriados_plazos` creó el calendario sin feriados precargados. Los 6 requerimientos, 3 movimientos, 1 asignación, 4 establecimientos, 2 encuestas, 1 usuario, 4 grupos y sus permisos conservaron su contenido. Al 26 de noviembre de 2026, una consulta SQL independiente de solo lectura confirmó el límite del 17 de diciembre de 2026 para los seis requerimientos. Hubo 3 dentro del plazo, 1 resuelto dentro y 2 indeterminados, con cero próximos a vencer, vencidos y resueltos fuera. El 100 % preliminar correspondió a una sola resolución evaluable. Pasaron las 52 pruebas.

En la fase 3.5 se verificó con `pg_restore` el respaldo externo `%USERPROFILE%\OIRS-respaldos\dsm_padre_las_casas_antes_fase_3_5_20261126_234820_344746.dump`. Se aplicó `0008_notificaciones_internas` sin insertar filas retroactivas ni alterar los registros anteriores. Las 57 pruebas de Django pasaron. La prueba real creó `PLC-0007`, identificado con `[PRUEBA FICTICIA FASE 3.5] 0fcda43485`, y limitó el comando a ese requerimiento. Se simularon los cortes del 17 y 18 de diciembre de 2026 para generar y repetir los avisos de plazo. Tras reconectar a PostgreSQL se verificaron tres avisos, uno leído y dos sin leer. Se usó el cliente de pruebas de Django con CSRF y la cuenta existente, sin inicio de sesión interactivo. El requerimiento y sus tres avisos quedaron como evidencia.

En la fase 3.6 pasaron las 63 pruebas. El 27 de noviembre de 2026 se generaron y reabrieron cuatro archivos desde `dsm_padre_las_casas` en una transacción de solo lectura. Los reportes de bandeja incluyeron los 4 requerimientos de CESFAM Pulmahue. Los de indicadores coincidieron con los totales SQL de 7 requerimientos, 2 encuestas y promedio 4,50. El PDF de requerimientos tuvo una página y el de indicadores tuvo dos. Las cuatro rutas devolvieron HTTP 401 sin sesión.
# Ciclo de resolución institucional

En **Bandeja → Ver detalle**, un encargado de la sede debe asumir la solicitud, registrar una gestión y completar el borrador con investigación, antecedentes, acciones, resultado, respuesta y medio. El director autorizado de la sede puede aprobar o devolver con observaciones. Si la devuelve, el encargado prepara otra versión. La persona que redactó la respuesta no puede aprobarla. Para expedientes municipales, la revisión requiere el permiso `gestion.review_respuesta_municipal` y una cuenta distinta de la autora.

Tras la aprobación, registra la comunicación efectiva y su evidencia. El aviso por correo usa la configuración `OIRS_EMAIL_*` y `OIRS_SMTP_*`; el sistema registra aceptación o fallo del backend. Para cerrar, debe quedar acreditada la comunicación efectiva. Al optar por publicar la respuesta, el ciudadano puede consultarla con su folio y código privado. La reapertura requiere justificación y retira la publicación anterior. El cumplimiento preliminar utiliza la fecha de comunicación efectiva; los casos históricos sin esa evidencia se clasifican como indeterminados. La reasignación de expedientes abiertos queda reservada al coordinador DSM con alcance global y exige un motivo.

Las migraciones 0012 a 0014 están aplicadas en el PostgreSQL local. El ciclo de resolución se verificó allí con datos ficticios revertidos y comparación de 13 tablas. La suite en SQLite pasó 77 pruebas, incluida la reasignación. Se probó el correo con el backend de memoria. La validación real del proveedor SMTP sigue pendiente. Los adjuntos privados están disponibles desde la migración 0015.

Para el modo kiosco, abre `/?kiosco=1` o activa **Modo kiosco** en la encuesta. Tras un guardado exitoso, la confirmación se limpia a los 20 segundos. El reinicio no genera otra respuesta.

## Adjuntos e ingreso presencial

1. Abre **Registrar solicitud** y usa datos ficticios. Adjunta opcionalmente un PDF, PNG o JPEG de hasta 2 MiB. Guarda el folio y código privado.
2. Con un coordinador local autorizado, marca **Registrar como atención presencial** y registra un expediente de su propia sede. El funcionario aparecerá en el historial de creación. Una sede fuera del alcance será rechazada.
3. En **Bandeja → Detalle**, usa una cuenta de dirección de la sede para delegar al coordinador habilitado. Comprueba que el motivo quede en las gestiones. Entra como el nuevo responsable, registra una gestión y asocia un archivo a ella.
4. Envía el borrador a revisión. Con una cuenta distinta, apruébalo o devuélvelo para corregir. Tras aprobar, registra una comunicación efectiva con evidencia textual, adjunta el acta y cierra. Comprueba el seguimiento desde una sesión anónima con folio y código. La descarga de archivos solamente está disponible para las cuentas con alcance vigente.
5. Registra una encuesta ficticia con establecimiento y dimensiones. Comprueba conteos y promedios en **Panel de gestión** y descarga Excel y PDF. Abre `/?kiosco=1` para revisar el reinicio posterior al guardado.

La migración 0015 crea `AdjuntoPrivado`, con requerimiento obligatorio, gestión o comunicación opcional, autor cuando existe, nombre, fecha y contenido binario. PostgreSQL almacena el archivo y el respaldo incluye su contenido. Usa copias cifradas con acceso limitado y define la retención antes de producción. La validación por firma y la descarga forzada reducen el riesgo de ejecución en el navegador. Antes de admitir documentación externa, configura límite de cuerpo en el proxy (por ejemplo, 3 MiB para estas cargas) y verifica el análisis antimalware y las políticas de retención.

## Programación de alertas

Las plantillas de `despliegue/systemd/` ejecutan `generar_alertas_plazo` diariamente a las 08:00 de Santiago. En el futuro servidor Linux, ajusta rutas y usuario, configura `/etc/oirs/oirs.env` con acceso restringido y valida ambas unidades con `systemd-analyze verify`. Tras instalar las unidades, ejecuta `sudo systemctl daemon-reload`, prueba `sudo systemctl start oirs-alertas.service`, revisa `journalctl -u oirs-alertas.service` y habilita con `sudo systemctl enable --now oirs-alertas.timer`. La ejecución manual en desarrollo es `python manage.py generar_alertas_plazo`. Las unidades se prepararon en Windows y requieren validación en Linux.

En **Roles y permisos**, los administradores globales con permisos Django para cada catálogo pueden listar, agregar y editar establecimientos o feriados. Los cambios quedan registrados en `django_admin_log`. La sede de derivación municipal permanece protegida en OIRS.

Antes de preparar AWS, aprovisiona Gunicorn en el entorno de producción y adapta `despliegue/systemd/oirs-web.service` y `despliegue/nginx/oirs.conf.example`. Sustituye el dominio ficticio y las rutas de certificados, configura el entorno privado, ejecuta `collectstatic` y valida la configuración con `nginx -t` y `manage.py check --deploy`. Mantén Gunicorn enlazado a loopback. Verifica cabeceras TLS, límites de carga y control de tasa por cliente en el proxy. Con el proxy de ejemplo, el límite local de Django agrupa las peticiones bajo la IP de loopback. El flujo `.github/workflows/pruebas.yml` usa valores ficticios y SQLite. La ejecución en GitHub queda pendiente.

## Demostración integral en navegador

Con el entorno virtual activo y PostgreSQL configurado en `.env`, comprueba el esquema local y habilita las cuentas de evaluación. Los comandos de contraseña son interactivos y deben ejecutarse solo sobre las cuentas ficticias de evaluación.

```powershell
python manage.py check
python manage.py migrate --check
python manage.py preparar_roles_oirs
python manage.py preparar_usuarios_demo
python manage.py changepassword coordinador_dsm
python manage.py changepassword oirs_plc
python manage.py changepassword director_plc
python manage.py changepassword director_pulmahue
python manage.py runserver
```

`preparar_usuarios_demo` conserva las cuentas existentes. Usa el superusuario técnico existente para **Roles y permisos**. Si una cuenta de evaluación existente está inactiva, actívala allí después de comprobar que es la cuenta ficticia correcta. Para probar el aislamiento, usa sesiones separadas con `director_plc` y `director_pulmahue`.

1. Como superusuario, crea una cuenta operativa, asígnale un rol y una sede, cámbiale la contraseña y verifica la auditoría. En la misma sección, agrega una categoría y su subcategoría ficticias. Registra una política nueva solo en una instalación de evaluación, porque afectará futuros ingresos.
2. Como ciudadano, registra una solicitud ficticia con la subcategoría y un PDF de hasta 2 MiB. Guarda el folio y código privado. Comprueba el seguimiento público.
3. Como `oirs_plc`, registra otro expediente ficticio como atención presencial dentro de su sede. En la bandeja, asume el expediente y registra una gestión. Como `director_plc`, verifica el acceso y, si hay otro encargado de evaluación disponible, prueba la delegación.
4. Envía el borrador a revisión. Con el director de la sede, devuélvelo y luego aprueba la versión corregida. Registra evidencia de comunicación, adjunta un acta y cierra. Prueba la denegación en otra sede y la reapertura justificada con el director correspondiente.
5. Filtra la bandeja y el panel por periodo, tipo, categoría, sede, estado, responsable o plazo. Descarga Excel y PDF. Responde una encuesta anónima para comprobar las dimensiones de satisfacción.
6. Consulta **Notificaciones**. En una instalación de evaluación puedes ejecutar `python manage.py generar_alertas_plazo`. Para probar la cola de correo usa una base de evaluación, destinatarios ficticios y un backend local. Configura `OIRS_AVISOS_INTERNOS_CORREO=True` antes de generar los eventos y ejecuta `python manage.py enviar_avisos_oirs`. El proceso registra aceptación, fallo o cancelación. Revisa manualmente un aviso que quede en envío tras una interrupción, para evitar repetir un correo de resultado incierto.

El código privado se entrega en pantalla. Para recuperación manual, tras verificar la identidad por el canal autorizado, el superusuario ejecuta `python manage.py reemitir_seguimiento PLC-0000` en una terminal privada, sustituyendo el ejemplo por el folio correspondiente. El código nuevo invalida el anterior. Las plantillas ciudadanas de recepción y cierre están preparadas y el envío automático requiere un canal verificado.

El catálogo, las políticas y el correo se describen en [modelo_datos.md](modelo_datos.md) y [reglas_negocio.md](reglas_negocio.md). GitHub Actions utiliza SQLite y se debe comprobar en GitHub. Para AWS quedan la validación de las unidades systemd, el entorno de Gunicorn, TLS, límites del proxy, SMTP y las políticas de análisis y retención de adjuntos.

## Operar un expediente desde OIRS

1. En **Roles y permisos → Administrar cuentas**, crea o edita una cuenta activa con rol **Coordinador OIRS de establecimiento** y marca el CESFAM correspondiente. Una cuenta de dirección revisa y asigna expedientes. Para tramitar, se usa la cuenta de coordinación local.
2. Como director de la sede o coordinador DSM, abre **Bandeja de solicitudes → Detalle → Asignar o delegar responsabilidad**. Selecciona a la persona y guarda con un motivo. Si el selector queda sin candidatos, verifica rol, sede y actividad de la cuenta. Un encargado de la sede también puede asumir un expediente sin asignar.
3. Con el encargado, abre el detalle, registra la investigación o gestión, completa y guarda el borrador. Usa **Enviar a revisión**. El director de la sede, con una cuenta distinta, puede aprobar o devolver con observaciones. Si devuelve, corrige, guarda y envía la versión nueva.
4. Tras la aprobación, el encargado registra la comunicación como **Comunicación efectiva** y describe su evidencia. Cuando el detalle diga **Respondido**, selecciona **Cerrar expediente**. Si el responsable perdió acceso tras la aprobación o comunicación, la dirección o coordinación DSM puede sustituirlo antes de continuar.
5. Para reabrir, usa la cuenta de dirección de la sede o coordinación DSM, abre un caso **Cerrado** y selecciona **Reabrir expediente** con un motivo. Si corresponde derivarlo, coordinación DSM puede usar **Reasignar establecimiento** sobre el expediente abierto. Comprueba que ahora aparezca en la bandeja de la sede de destino.

Si el servidor local ya estaba ejecutándose al incorporar los cambios, reinícialo y recarga la página para mostrar las plantillas vigentes. La verificación en Edge usó una base de evaluación SQLite temporal. La persistencia y el aislamiento se comprobaron también en PostgreSQL con datos ficticios revertidos.

## Confirmación y avisos por correo

Con las variables SMTP ya configuradas, reinicia Django. En **Registrar solicitud**, utiliza datos ficticios y una dirección de correo tuya, pulsa **Enviar código de verificación**, ingresa el código de seis dígitos y registra la solicitud. Revisa recibidos y spam. La confirmación incluye folio, código privado de seguimiento, fecha local, establecimiento, estado inicial e indicaciones para consultar. Usa ambos códigos según su propósito. El código de seis dígitos sirve solo para verificar el correo; el código privado que entrega el alta sirve para el seguimiento.

La verificación expira en 10 minutos, admite hasta cinco intentos y se consume una sola vez. Puedes continuar sin verificar y conservar el folio y el código en pantalla. Si el correo falla después del alta, la solicitud sigue registrada. La aceptación del backend SMTP indica que el servidor aceptó el mensaje. Para comprobar la entrega, revisa la cuenta destinataria.

El código privado queda en la base como huella. El mensaje se genera y se envía después del commit, sin guardar el código en una cola, un archivo ni la bitácora. Para estos mensajes se admite SMTP o el backend de memoria de evaluación. Evita usar un backend de consola para reproducciones que contengan códigos.

Los avisos de publicación de una respuesta aprobada y de cierre solo se envían a una dirección que fue verificada en el alta y sigue asociada al expediente. Por correo se avisa la disponibilidad de la respuesta; su contenido se consulta en el seguimiento privado cuando se publica. El cierre sigue exigiendo evidencia de comunicación efectiva. Las solicitudes anteriores a la migración 0018 conservan sus direcciones con verificación desactivada. El código privado no se usa para recuperación automática.

Para avisos internos configura `OIRS_AVISOS_INTERNOS_CORREO=True` y ejecuta `python manage.py enviar_avisos_oirs` o usa el temporizador preparado. Los avisos de asignación comprueban a quién pertenece la responsabilidad al procesarse. En un despliegue multiproceso, configura una caché compartida con incrementos atómicos para la vigencia, cuota e intentos de verificación. Las pruebas usan correo en memoria y destinatarios ficticios.

