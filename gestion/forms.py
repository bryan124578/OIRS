import re
from itertools import cycle

from django import forms
from .models import CategoriaSolicitud, Establecimiento, Solicitante, SubcategoriaSolicitud


ESCALA_SATISFACCION = range(1, 6)
DIMENSIONES_ENCUESTA = {
    "calidad": "Calidad de atención",
    "claridad": "Claridad de la información",
    "trato": "Trato recibido",
}


class EncuestaSatisfaccionForm(forms.Form):
    puntaje = forms.IntegerField(min_value=ESCALA_SATISFACCION.start, max_value=ESCALA_SATISFACCION.stop - 1)
    comentario = forms.CharField(required=False, max_length=500)
    calidad = forms.IntegerField(required=False, min_value=1, max_value=5)
    claridad = forms.IntegerField(required=False, min_value=1, max_value=5)
    trato = forms.IntegerField(required=False, min_value=1, max_value=5)
    establecimiento = forms.ModelChoiceField(queryset=Establecimiento.objects.filter(activo=True), required=False)

    def clean_comentario(self):
        comentario = self.cleaned_data["comentario"]
        try:
            comentario.encode("utf-8")
        except UnicodeEncodeError:
            raise forms.ValidationError("El comentario contiene caracteres inválidos.") from None
        return comentario


class RegistroRequerimientoForm(forms.Form):
    tipos = ("Consulta", "Reclamo", "Sugerencia", "Felicitación")
    categorias = (
        "Calidad de atención",
        "Tiempo de espera",
        "Trato recibido",
        "Información e indicaciones",
        "Infraestructura y accesibilidad",
        "Atención administrativa",
        "Reconocimiento a funcionarios",
        "Otro",
    )
    canales = (
        "Formulario web (demostración)",
        "Atención presencial (ejemplo)",
        "Formulario del establecimiento (ejemplo)",
    )

    opcion_invalida = {"invalid_choice": "Selecciona una de las opciones disponibles."}
    type = forms.ChoiceField(choices=[(value, value) for value in tipos], error_messages=opcion_invalida)
    establishment = forms.ModelChoiceField(
        queryset=Establecimiento.objects.filter(activo=True),
        to_field_name="nombre",
        error_messages=opcion_invalida,
    )
    category = forms.ModelChoiceField(queryset=CategoriaSolicitud.objects.filter(activa=True),
                                     to_field_name="nombre", error_messages=opcion_invalida)
    subcategory = forms.ModelChoiceField(queryset=SubcategoriaSolicitud.objects.filter(activa=True, categoria__activa=True),
                                        required=False, error_messages=opcion_invalida)
    subject = forms.CharField(max_length=100)
    description = forms.CharField(max_length=1000)
    contact = forms.EmailField(max_length=120, required=False)
    channel = forms.ChoiceField(
        choices=[(value, value) for value in canales], required=False, error_messages=opcion_invalida
    )
    nombres = forms.CharField(max_length=80, required=False)
    apellidos = forms.CharField(max_length=80, required=False)
    tipo_documento = forms.ChoiceField(choices=Solicitante.Documento.choices, required=False)
    documento = forms.CharField(max_length=40, required=False)
    telefono = forms.CharField(max_length=24, required=False)
    medio = forms.ChoiceField(choices=Solicitante.Medio.choices, required=False)

    campos_identidad = ("nombres", "apellidos", "tipo_documento", "documento", "telefono", "medio")

    def clean(self):
        datos = super().clean()
        subcategoria = datos.get("subcategory")
        if subcategoria and subcategoria.categoria != datos.get("category"):
            self.add_error("subcategory", "La subcategoría no pertenece a la categoría seleccionada.")
        identificada = any(campo in self.data for campo in self.campos_identidad)
        if not identificada:
            return datos
        for campo in ("nombres", "apellidos", "tipo_documento", "documento", "medio"):
            if not datos.get(campo) and campo not in self.errors:
                self.add_error(campo, "Completa este campo.")
        documento = datos.get("documento", "")
        if documento and datos.get("tipo_documento") == Solicitante.Documento.RUT:
            coincidencia = re.fullmatch(r"([0-9]{1,8}|[0-9]{1,3}(?:\.[0-9]{3}){1,2})-([0-9Kk])", documento)
            if coincidencia:
                numero = coincidencia[1].replace(".", "").lstrip("0")
                resto = 11 - sum(int(n) * factor for n, factor in zip(reversed(numero), cycle(range(2, 8)))) % 11
                digito = {11: "0", 10: "K"}.get(resto, str(resto))
                if 1 <= len(numero) <= 8 and digito == coincidencia[2].upper():
                    datos["documento"] = f"{numero}-{digito}"
                else:
                    self.add_error("documento", "El dígito verificador del RUT no coincide.")
            else:
                self.add_error("documento", "Ingresa un RUT con guion y dígito verificador.")
        elif documento and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ./-]{1,39}", documento):
            self.add_error("documento", "Ingresa un identificador de documento válido.")
        telefono = datos.get("telefono", "")
        if telefono:
            telefono = re.sub(r"[ ()-]", "", telefono)
            if not re.fullmatch(r"\+?[0-9]{8,15}", telefono):
                self.add_error("telefono", "Ingresa un teléfono de 8 a 15 dígitos.")
            else:
                datos["telefono"] = telefono
        if datos.get("medio") == Solicitante.Medio.TELEFONO and not telefono and "telefono" not in self.errors:
            self.add_error("telefono", "Ingresa el número para recibir una respuesta telefónica.")
        if datos.get("medio") == Solicitante.Medio.CORREO and not datos.get("contact") and "contact" not in self.errors:
            self.add_error("contact", "Ingresa el correo donde deseas recibir la respuesta.")
        return datos
