# Reglas de negocio y supuestos

## Implementadas en la revisión

- El folio identifica la solicitud. El código privado autoriza el seguimiento público y se conserva en base únicamente como huella. Se entrega en el alta y no va en la URL.
- Los registros antiguos quedan protegidos mientras carezcan de código. La reemisión administrativa sustituye la huella y registra la acción sin incluir el código.
- Las cuentas de demostración conservan la matriz de permisos existente y requieren configurar una contraseña segura antes de iniciar sesión.
- El alta web identificada valida el RUT o documento alternativo y exige contacto según el medio elegido. La API anterior conserva un alta de compatibilidad cuando no recibe campos de identidad.
- El encargado de un establecimiento asignado puede asumir un caso abierto. El coordinador DSM puede asumir «Otro / No corresponde». Solo quien asumió el caso puede registrar gestiones y tramitar su respuesta. El director local revisa y el permiso explícito de revisión municipal se administra por separado.
- Para aprobar o devolver, el revisor debe ser distinto del autor. Una respuesta devuelta o reabierta requiere otra versión. El correo aceptado por el backend se registra como intento de entrega. El cumplimiento se fija al documentar la comunicación efectiva. El cierre requiere aprobación y evidencia. Reabrir conserva la fecha inicial y la evidencia histórica.
- La instalación actual conserva el calendario y plazo preliminar de 15 días hábiles, con aviso a tres días y corte en America/Santiago. Esta regla no certifica cumplimiento legal.

## Supuestos y decisiones pendientes de validación

- Antes de activar registro identificado se requiere aplicar minimización, control de accesos, conservación de adjuntos y pautas institucionales para identidad y canales verificados.
- El futuro expediente debe exigir una gestión documentada, aprobación por otra cuenta y comunicación comprobada antes del cierre. Las resoluciones anteriores requieren una categoría histórica sin inventar evidencia.
- Deben validarse el tratamiento de solicitudes municipales, suplencias de revisores, reaperturas, reasignaciones y el uso de la comunicación válida como hito preliminar de cumplimiento.
- Los plazos legales, la conservación de datos, el uso de correo y el análisis de adjuntos requieren validación institucional y operativa.
## Adjuntos, delegación e ingreso presencial

Los adjuntos son parte del expediente y heredan su alcance actual. El ingreso permite un archivo; el responsable puede asociar archivos a una gestión o comunicación del mismo expediente antes del cierre. Límites técnicos iniciales de diez adjuntos por expediente, hasta 2 MiB por archivo y formatos PDF, PNG o JPEG. La evidencia textual continúa siendo obligatoria en una comunicación efectiva.

El ingreso presencial requiere identificación del solicitante y medio de respuesta. El funcionario queda en el historial de creación. El coordinador local se limita a sedes activas asignadas y el coordinador DSM necesita alcance global. El canal se determina en el servidor.

La delegación requiere un motivo y queda como gestión de asignación. Puede ejecutarla el director de la sede o el coordinador DSM global antes de la revisión. El receptor debe ser un encargado activo con alcance para la sede. Se conserva cualquier borrador previo y la nueva persona responsable crea una versión propia. Las reglas operativas siguen pendientes de validación institucional.

## Catálogo, cuentas y parámetros

- El catálogo de categorías es una propuesta pendiente de validación. Una desactivación impide elegir el elemento en nuevas solicitudes. Los expedientes conservan su etiqueta de ingreso y su referencia. La subcategoría es opcional y pertenece a la categoría elegida.
- La gestión de cuentas se reserva al superusuario activo con alcance global. La interfaz asigna exactamente un grupo operativo con los permisos previstos y exige sedes activas para los perfiles locales. Las cuentas técnicas se gestionan por el mecanismo técnico. Las contraseñas se validan con Django y quedan almacenadas mediante su función de hash.
- Las políticas de plazo se incorporan como versiones sucesivas y se aplican según el instante de ingreso. Las solicitudes anteriores a la primera política usan las variables de plazo iniciales, que deben conservarse para reproducir esos resultados. El calendario de feriados sigue siendo compartido y su modificación en OIRS exige confirmar y auditar el posible recálculo.
- Las encuestas del panel se filtran por sede y periodo. Los demás filtros solo se aplican a los expedientes, dado que las encuestas anónimas pueden carecer de vínculo con una solicitud.
- El tiempo promedio mide horas corridas desde el ingreso hasta la comunicación efectiva registrada. Solo se incluyen casos respondidos o cerrados con fecha válida. El tablero muestra el número de casos utilizados.
- La recuperación automática permanece deshabilitada hasta contar con un canal previamente verificado. Un superusuario puede reemitir el código en una terminal privada después de verificar la identidad por un canal institucional autorizado.

