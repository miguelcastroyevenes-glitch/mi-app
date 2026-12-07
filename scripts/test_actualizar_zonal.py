import datetime as dt
from pathlib import Path

import actualizar_zonal as a
import openpyxl


def test_limpio_normaliza_espacios_y_nulos():
    assert a.limpio("  Nuevo\n  2008  ") == "Nuevo 2008"
    assert a.limpio(None) == ""


def test_fecha_de_acepta_formatos_y_descarta_fechas_invalidas():
    assert a.fecha_de("Stock al 7.10.26") == dt.date(2026, 10, 7)
    assert a.fecha_de("corte 07-10-2026") == dt.date(2026, 10, 7)
    assert a.fecha_de("sin fecha") is None
    assert a.fecha_de("al 31/02/2026") is None


def test_cant_txt_convierte_x_numeros_y_vacios():
    assert a.cant_txt("X") == "+10"
    assert a.cant_txt(" 2.0 ") == "2"
    assert a.cant_txt(0) is None
    assert a.cant_txt(-1) is None
    assert a.cant_txt("") is None
    assert a.cant_txt("texto") is None


def test_cant_txt_no_acepta_booleanos_como_cantidad():
    assert a.cant_txt(True) is None


def test_zonal_actual_y_escribir_reemplazan_el_bloque():
    html = '<script>\nconst zonal = {"peugeot":null,"citroen":null};\nconst otro = 1;\n</script>\n'
    zonal = a.zonal_actual(html)
    assert zonal == {"peugeot": None, "citroen": None}
    nuevo = {"peugeot": {"fecha": "07-10-2026"}, "citroen": None}
    escrito = a.escribir(html, nuevo)
    assert a.zonal_actual(escrito) == nuevo
    assert "const otro = 1;" in escrito


def test_zonal_actual_convierte_el_formato_js_antiguo():
    html = """<script>
const zonal = {citroen:{fecha:"07-10-2026",items:[{modelo:"C3",colores:[{color:"ROJO",cant:"X"}]}]},peugeot:null};
</script>
"""
    zonal = a.zonal_actual(html)
    assert zonal["citroen"]["fecha"] == "07-10-2026"
    assert zonal["citroen"]["fuente"] == "planilla cargada a mano"
    assert zonal["citroen"]["chile"][0]["colores"][0]["cant"] == "+10"
    assert zonal["citroen"]["transito"] == []
    assert zonal["peugeot"] is None


def test_leer_citroen_acepta_uno_dos_y_tres_bloques():
    for bloques in (1, 2, 3):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Citroen"
        for i in range(bloques):
            inicio = 1 + i * 4
            ws.cell(3, inicio, "Modelo/Versión")
            ws.cell(3, inicio + 1, f"COLOR {i}")
            if i:
                ws.cell(3, inicio + 2, "ENTERGAS DESDE")  # error real del envío 24-11
                ws.merge_cells(start_row=4, start_column=inicio + 2, end_row=5, end_column=inicio + 2)
                ws.cell(4, inicio + 2, f"2{i}-12-2026")
            ws.cell(4, inicio, f"Modelo {i}")
            ws.cell(4, inicio + 1, i + 1)

        leido = a.leer_citroen(wb)

        assert [x["modelo"] for x in leido["chile"]] == ["Modelo 0"]
        assert [x["modelo"] for x in leido["transito"]] == [f"Modelo {i}" for i in range(1, bloques)]
        assert [x["entrega"] for x in leido["transito"]] == [f"2{i}-12-2026" for i in range(1, bloques)]


def test_fixtures_zonales_se_reconocen_por_nombre_y_conservan_sus_totales():
    """Planillas reales copiadas localmente: cabeceras, orden y hoja cambian entre cortes."""
    esperados = {
        "cristian-20261119-Libro1.xlsx": ("peugeot", 18, 23, 1464),
        "cristian-20261127-Libro2.xlsx": ("peugeot", 17, 12, 1140),
        "cristian-20261204-Libro1.xlsx": ("peugeot", 13, 19, 1419),
        "benjamin-20261124.xlsx": ("citroen", 19, 10, 435),
        "benjamin-20261127.xlsx": ("citroen", 22, 6, 453),
        "benjamin-20261203.xlsx": ("citroen", 18, 6, 448),
    }
    fixtures = Path(__file__).parent / "fixtures" / "zonal"
    for nombre, esperado in esperados.items():
        marca, datos = a.leer_planilla(fixtures / nombre)
        assert (marca, len(datos["chile"]), len(datos["transito"]), a.total_unidades(datos)) == esperado


def test_cambio_razonable_bloquea_un_recorte_abrupto():
    previo = {"chile": [{"colores": [{"cant": "100"}]}], "transito": []}
    assert not a.cambio_razonable(previo, {"chile": [{"colores": [{"cant": "10"}]}], "transito": []})
    assert a.cambio_razonable(previo, {"chile": [{"colores": [{"cant": "60"}]}], "transito": []})


def test_peugeot_ubica_cabecera_fuera_de_fila_uno_y_columnas_renombradas():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Datos nuevos"
    encabezados = ["Código SAP", "Marca", "Descripción vehículo", "Tono", "Ubicación actual", "Modelo"]
    for col, valor in enumerate(encabezados, 1):
        ws.cell(5, col, valor)
    for fila, valores in enumerate((
        ("A1", "Peugeot", "2008 Allure", "Gris", "Piso", 2008),
        ("A2", "Peugeot", "2008 Allure", "Rojo", "Piso", 2008),
        ("A3", "Peugeot", "2008 Allure", "Gris", "Tránsito", 2008),
    ), 6):
        for col, valor in enumerate(valores, 1):
            ws.cell(fila, col, valor)
    datos = a.leer_peugeot(wb)
    assert a.total_unidades(datos) == 3
    assert [x["modelo"] for x in datos["chile"]] == ["2008 Allure"]
    assert datos["transito"][0]["entrega"] == "Tránsito"
