# Modelo de datos OIRS

| Entidad | Relaciones y finalidad |
|---|---|
| Usuario, Grupo y Permiso de Django | Identidad de funcionarios y matriz de acceso. Las cuentas locales se vinculan a establecimientos mediante AsignacionEstablecimiento. |
| Establecimiento | Catálogo institucional preliminar. Requerimiento y EncuestaSatisfaccion pueden usar la sede para el alcance de gestión. |
| Requerimiento y Solicitante | Expediente y datos de identidad en relación uno a uno opcional para registros históricos. El expediente conserva la huella del código de seguimiento y el responsable actual. |
| CategoriaSolicitud y SubcategoriaSolicitud | Catálogo preliminar para nuevas solicitudes. La subcategoría pertenece a una categoría. Requerimiento conserva también las etiquetas vigentes al ingresar. |
| HistorialRequerimiento y GestionInterna | Historial de creación y cambios de estado, asignaciones e investigaciones del expediente. |
| RespuestaInstitucional, EventoResolucion y ComunicacionResolucion | Versiones, revisiones, acciones auditadas y evidencia de la comunicación. |
| AdjuntoPrivado | Documento ligado al expediente y, según su origen, a una gestión o comunicación. El contenido binario comparte las restricciones del expediente. |
| PoliticaPlazo y Feriado | Versiones de plazo y umbral por fecha de ingreso y exclusiones del calendario preliminar. |
| EncuestaSatisfaccion | Evaluación anónima con dimensiones y sede opcionales. |
| NotificacionInterna y AvisoCorreoInterno | Alertas por destinatario y cola interna optativa con resultado de procesamiento. |
| LogEntry de Django | Bitácora de administración y reemisión autorizada. |

## Diccionario de campos incorporados

| Entidad y campo | Tipo y regla |
|---|---|
| CategoriaSolicitud.nombre / activa | Texto único de hasta 120 caracteres y booleano de disponibilidad para nuevas altas. |
| SubcategoriaSolicitud.categoria / nombre / activa | Referencia protegida, etiqueta de hasta 120 caracteres única dentro de la categoría y booleano. |
| Requerimiento.categoria_catalogo / subcategoria_catalogo | Referencias protegidas y opcionales para compatibilidad histórica. El formulario exige que la subcategoría elegida corresponda a su categoría. |
| Requerimiento.categoria_solicitud / subcategoria_solicitud | Etiquetas del ingreso. Los cambios posteriores en el catálogo no las reemplazan. En registros históricos sin subcategoría el valor está vacío. |
| PoliticaPlazo.vigente_desde / autor | Instante de incorporación y cuenta que registró la versión. |
| PoliticaPlazo.dias_habiles / umbral / motivo | Plazo de 1 a 365 días hábiles, umbral de 0 hasta el plazo, motivo de hasta 500 caracteres. |
| AvisoCorreoInterno.notificacion / destinatario | Relación uno a uno con la alerta y dirección interna tomada al encolar. Se comprueban la dirección y el alcance vigente antes del procesamiento. |
| AvisoCorreoInterno.estado / intentos | Pendiente, en envío, aceptado, fallido o cancelado. Se admiten hasta tres intentos por el procesador. |
| AvisoCorreoInterno.creado_en / procesado_en | Fecha de encolado y último resultado registrado. La aceptación del backend no acredita entrega. |

Las migraciones 0016 y 0017 conservan las etiquetas históricas. La 0016 relaciona las categorías históricas solo cuando su texto coincide exactamente con el catálogo inicial.
