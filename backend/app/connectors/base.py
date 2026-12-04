# Piezas comunes a todos los conectores
# -------------------------------------
# Cada conector (OpenAlex, Crossref, ERIC) usa este mismo tipo de error.
# Así el motor de búsqueda sabe reconocerlo, venga de la fuente que venga.


class ErrorDeConector(Exception):
    """Error con un mensaje pensado para leerlo la persona usuaria."""


# Formato común de cada resultado. Todos los conectores devuelven
# un diccionario con estas mismas claves. Si una fuente no tiene un dato,
# lo dejamos en None (vacío) en lugar de inventarlo.
#
#   fuente               nombre de la base de datos
#   id_fuente            identificador del trabajo dentro de esa base
#   titulo, autores, anio, revista, idioma, doi, enlace
#   acceso_abierto       True, False o None (si la fuente no lo informa)
#   enlace_texto_completo
#   citas                número, o None si la fuente no lo informa
#   revisado_por_pares   True, False o None
#   resumen
#   autores_detalle      lista de {"apellido", "nombre"}, o None si la fuente no los separa
#   tipo                 "articulo" (de revista) o "documento" (informe, libro, tesis...)
#   volumen, numero, paginas   datos de la revista para la referencia APA
