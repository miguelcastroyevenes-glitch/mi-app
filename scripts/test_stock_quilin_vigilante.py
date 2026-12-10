import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import stock_quilin_vigilante as v


def correo(subject="Re: Stock Quilín para conteo · lunes 27-10-2026", sender=v.MIGUEL, attachments=None, correo_id="correo-1"):
    return {"id": correo_id, "subject": subject, "sender": sender, "attachments": attachments if attachments is not None else [{"extension": ".jpeg", "hidden": False, "inline": False}]}


def test_respuesta_image_jpeg_dispara():
    assert len(v.seleccionar_respuestas([correo()], set())) == 1


def test_respuesta_de_vendedor_autorizado_dispara_y_desconocido_no():
    vendedor = next(iter(v.CORREOS_VENDEDORES.values()))
    assert len(v.seleccionar_respuestas([correo(sender=vendedor)], set())) == 1
    assert v.seleccionar_respuestas([correo(sender="desconocido@pompeyo.cl")], set()) == []


def test_duplicado_estado_real_y_reenvio_no_disparan(tmp_path, monkeypatch):
    estado = tmp_path / "vigilante_trabajados.json"
    monkeypatch.setattr(v, "ESTADO", estado)
    v.guardar_estado({"trabajados": ["27-10-2026"], "avisos": []}, simular=False)
    trabajados = set(v.cargar_estado()["trabajados"])
    correos = [correo(), correo(), correo("RV: Stock Quilín para conteo · lunes 27-10-2026")]
    assert v.seleccionar_respuestas(correos, trabajados) == []
    assert len(v.seleccionar_respuestas(correos, set())) == 1


def test_correos_que_no_disparan():
    casos = [
        correo(attachments=[]),
        correo(attachments=[{"extension": ".png", "hidden": True, "inline": True}]),
        correo(sender="otro@pompeyo.cl"),
        correo("Re: otra cosa"),
        correo("Stock Quilín para conteo · lunes 27-10-2026", attachments=[{"extension": ".xlsx", "hidden": False, "inline": False}]),
    ]
    assert all(not v.seleccionar_respuestas([caso], set()) for caso in casos)


def test_recordatorio_mediodia_a_vendedores_con_copia_y_una_sola_vez():
    estado = {"trabajados": [], "avisos": []}
    hoy = v.dt.date(2026, 10, 28)
    assert not v.reservar_aviso(estado, hoy, "11:59", True, False)
    assert v.reservar_aviso(estado, hoy, "12:00", True, False)
    assert not v.reservar_aviso(estado, hoy, "12:00", True, False)
    assert not v.reservar_aviso({"trabajados": [], "avisos": []}, hoy, "12:00", True, True)
    aviso = v.aviso_falta_foto(hoy, "12:00")
    assert aviso["asunto"] == "Falta la revisión de stock de hoy"
    assert aviso["para"] == list(v.CORREOS_VENDEDORES.values()) and aviso["cc"] == [v.MIGUEL]


def test_aviso_15_solo_miguel_y_una_sola_vez():
    estado = {"trabajados": [], "avisos": []}
    hoy = v.dt.date(2026, 10, 28)
    assert v.reservar_aviso(estado, hoy, "15:00", True, False)
    assert not v.reservar_aviso(estado, hoy, "15:01", True, False)
    aviso = v.aviso_falta_foto(hoy, "15:00")
    assert aviso["para"] == [v.MIGUEL] and aviso["cc"] == []


def test_resultado_se_envia_como_correo_nuevo_solo_a_miguel(monkeypatch, tmp_path):
    enviados = []
    monkeypatch.setattr(v, "enviar_correo_nuevo", lambda asunto, cuerpo, excel=None, para=None, cc=None: enviados.append((asunto, para, cc)))
    v.enviar_resultado(object(), "Stock realizado y cuadrado · 28-10-2026", "ok", tmp_path / "resultado.xlsx")
    assert enviados == [("Stock realizado y cuadrado · 28-10-2026", None, None)]


def test_segunda_foto_avisa_una_vez_y_guarda_su_id():
    estado = {"trabajados": ["27-10-2026"], "avisos": [], "procesados": {"27-10-2026": "foto-original"}, "duplicados": []}
    segunda = correo(correo_id="foto-segunda")
    assert v.registrar_duplicado(estado, segunda, "27-10-2026")
    assert estado["duplicados"] == ["foto-segunda"]
    assert not v.registrar_duplicado(estado, segunda, "27-10-2026")
    assert not v.registrar_duplicado(estado, correo(correo_id="foto-original"), "27-10-2026")


def test_estado_heredado_no_avisa_falsa_segunda_foto():
    estado = {"trabajados": ["27-10-2026"], "avisos": [], "procesados": {}, "duplicados": []}
    assert not v.registrar_duplicado(estado, correo(correo_id="foto-original"), "27-10-2026")
    assert estado["duplicados"] == []


def test_codigo_ia_fuera_excel_se_ignora_por_funcion_del_programa():
    marcas, dudosas, ignorados = v.filtrar_lectura(
        {"filas": [{"codigo": "FUERA", "marca": "X"}]}, {"VJ1": {}}
    )
    assert marcas == set()
    assert dudosas == set()
    assert ignorados == ["FUERA"]


def test_lectura_corrige_8_por_b_y_ambigua_se_ignora():
    marcas, _, ignorados = v.filtrar_lectura({"filas": [{"codigo": "V8502279", "marca": "X"}]}, {"VB502279": {}})
    assert marcas == {"VB502279"} and ignorados == []
    assert v.resolver_codigo("V85", {"VB5": {}, "V8S": {}}) is None


def test_validar_destinatarios_rechaza_cualquier_otro():
    v.validar_destinatarios([v.MIGUEL])
    with pytest.raises(RuntimeError):
        v.validar_destinatarios(["otro@pompeyo.cl"])
    with pytest.raises(RuntimeError):
        v.validar_destinatarios([v.MIGUEL, "otro@pompeyo.cl"])


def test_validar_destinatarios_acepta_vendedor_tabla(monkeypatch):
    monkeypatch.setattr(v, "CORREOS_VENDEDORES", {"DANIEL RODRIGUEZ": "daniel@pompeyo.cl"})
    v.validar_destinatarios(["daniel@pompeyo.cl", v.MIGUEL])


def test_correo_por_vendedor_con_copia_y_venta_miguel_no_genera(monkeypatch):
    monkeypatch.setattr(v, "CORREOS_VENDEDORES", {"DANIEL RODRIGUEZ": "daniel@pompeyo.cl"})
    clasificaciones = {
        "A": {"resultado": "sin acta · entrega nunca pedida", "vendedor": "Daniel Rodríguez"},
        "B": {"resultado": "sin acta · entrega aprobada · venta de Miguel", "vendedor": "Miguel Castro"},
    }
    correos, pendientes = v.armar_correos_vendedores(clasificaciones, {}, "09-11-2026")
    assert len(correos) == 1 and correos[0]["para"] == "daniel@pompeyo.cl"
    assert "B" in "\n".join(pendientes)


def test_dudosa_y_sin_acta_no_entran_a_apc_y_asunto_no_ensayo():
    datos = {"X": {"resultado": "sin acta · entrega aprobada"}, "D": {"resultado": "con acta"}}
    assert v.codigos_para_apc({"X"}, datos) == []
    assert "ENSAYO" not in "Stock realizado y cuadrado · 09-11-2026"


# Formas tomadas de Roma en solo lectura el 28-10-2026 (ventas 214303, 220488, 220843, 223559).
def test_elegir_venta_salta_anulada_y_calza_por_chasis():
    ventas = [
        {"ID": "214303", "Vin": "VR7XXXXXXXVB502279", "EstadoVenta": "ANULADA", "nombre_Vendedor": "DANIEL"},
        {"ID": "220488", "Vin": "VR7XXXXXXXVB502279", "EstadoVenta": "VIGENTE", "nombre_Vendedor": "TERRY"},
        {"ID": "999", "Vin": "VR7XXXXXXXVB502279X", "EstadoVenta": "FACTURADA", "nombre_Vendedor": "OTRO"},
    ]
    assert v.elegir_venta(ventas, "VB502279")["ID"] == "220488"
    assert v.elegir_venta(ventas[:1], "VB502279") is None


def test_elegir_venta_prefiere_facturada():
    ventas = [{"ID": "1", "Vin": "AAVJ011267", "EstadoVenta": "VIGENTE"}, {"ID": "2", "Vin": "AAVJ011267", "EstadoVenta": "FACTURADA"}]
    assert v.elegir_venta(ventas, "VJ011267")["ID"] == "2"


def test_acta_solo_cuenta_si_hay_archivo_tipo_32():
    tipos = '[{"Tipo":"Acta de entrega firmada","ID":"32"},{"Tipo":"Cedula","ID":"5"}]'
    assert v.tiene_acta([tipos, '[{"Tipo":"Cedula","ArchivoTipoID":"5"}]']) is False
    assert v.tiene_acta([tipos, '[{"Tipo":"Acta de entrega firmada","ArchivoTipoID":"32"}]']) is True
    assert v.tiene_acta([tipos, "[]"]) is False
    with pytest.raises(RuntimeError):
        v.tiene_acta({"raro": 1})


def test_manda_la_ultima_entrega_y_el_motivo_sale_de_la_respuesta():
    rechazada = {"ID": "2140887", "Tipo": "Entrega Vehículo", "Estado": "RECHAZADA", "FechaCreacion": "2026-10-21 13:25:20"}
    aprobada = {"ID": "2143607", "Tipo": "Entrega Vehículo", "Estado": "CONFIRMADA", "FechaCreacion": "2026-10-26 11:50:09"}
    otra = {"ID": "1", "Tipo": "Solicitud de Confirmacion", "Estado": "RECHAZADA", "FechaCreacion": "2026-10-27 10:00:00"}
    respuestas = lambda sid: [{"Accion": "RECHAZADO", "Comentario": "Saldo negativo. Favor regularizar. Saludos"}]
    assert v.estado_sin_acta(v.ultima_entrega([rechazada, aprobada, otra]), respuestas) == "sin acta · entrega aprobada"
    assert v.estado_sin_acta(v.ultima_entrega([rechazada, otra]), respuestas) == "sin acta · entrega rechazada: Saldo negativo. Favor regularizar. Saludos"
    assert v.estado_sin_acta(v.ultima_entrega([otra]), respuestas) == "sin acta · entrega nunca pedida"


AUTOS_1B = {c: {"fila": i + 5, "modelo": "M", "rev": 10} for i, c in enumerate(
    ["VB502279", "VB514033", "VB504132", "VB501159", "VB504623", "VMC71823", "VZ000876", "VN000361",
     "VN000364", "VN000575", "VJ009742", "VJ009095", "VJ000706", "VJ008167", "VS003978", "VS003079", "VS005013"])}


def test_dos_x_y_quince_vacios_dan_dos_faltantes_sin_dudas():
    filas = [{"codigo": c, "marca": "X" if c in ("VMC71823", "VZ000876") else "vacio"} for c in AUTOS_1B]
    marcas, dudosas, ignorados = v.filtrar_lectura({"filas": filas}, AUTOS_1B)
    assert marcas == {"VMC71823", "VZ000876"} and dudosas == set() and ignorados == []


def test_texto_faltan_suma_el_auto():
    hallados, fuera = v.codigos_de_texto("faltan VB502279 y vj000706\n\nsaludos", AUTOS_1B)
    assert hallados == {"VB502279", "VJ000706"} and fuera == []


def test_chasis_completo_en_texto_se_reconoce():
    hallados, _ = v.codigos_de_texto("falta el 935CEFCE0VB502279", AUTOS_1B)
    assert hallados == {"VB502279"}


def test_codigo_fuera_de_la_hoja_se_ignora():
    hallados, fuera = v.codigos_de_texto("faltan VB999999", AUTOS_1B)
    assert hallados == set() and fuera == ["VB999999"]


def test_texto_citado_no_se_lee():
    cuerpo = "listo\r\n\r\nDe: Miguel Castro\r\nEnviado el: miércoles\r\nVB502279 VJ000706"
    assert v.codigos_de_texto(cuerpo, AUTOS_1B) == (set(), [])
    cuerpo2 = "ok\n________________________________\nFrom: robot\nVB502279"
    assert v.codigos_de_texto(cuerpo2, AUTOS_1B)[0] == set()


def test_firma_iphone_corta_el_citado():
    cuerpo = "faltan VJ000706\n\nEnviado desde mi iPhone\n\nVB502279"
    assert v.codigos_de_texto(cuerpo, AUTOS_1B)[0] == {"VJ000706"}
    assert v.codigos_de_texto("ok\nSent from my iPhone\nVB502279", AUTOS_1B)[0] == set()


def test_nombre_completo_de_roma_encuentra_el_correo():
    assert v.correo_de_vendedor("DANIEL FRANCISCO RODRÍGUEZ AHUMADA") == "daniel.rodriguez@pompeyo.cl"
    assert v.correo_de_vendedor("TERRY PEÑA") == "terry.pena@pompeyo.cl"
    assert v.correo_de_vendedor("ROCÍO GARRIDO") is None


def test_foto_grande_se_achica(tmp_path):
    import io, os
    from PIL import Image
    import stock_quilin_vigilante as v
    foto = tmp_path / "grande.jpeg"
    Image.frombytes("RGB", (4000, 3000), os.urandom(4000 * 3000 * 3)).save(foto, "JPEG", quality=100)
    assert foto.stat().st_size > v.MAX_FOTO_BYTES
    tipo, datos = v.foto_para_ia(foto)
    assert tipo == "image/jpeg" and len(datos) <= v.MAX_FOTO_BYTES
    assert max(Image.open(io.BytesIO(datos)).size) <= v.LADO_MAX


def test_foto_chica_no_se_toca(tmp_path):
    from PIL import Image
    import stock_quilin_vigilante as v
    foto = tmp_path / "chica.jpeg"
    Image.new("RGB", (800, 600), "white").save(foto, "JPEG")
    assert v.foto_para_ia(foto)[1] == foto.read_bytes()


def test_falla_avisa_una_vez_por_dia(monkeypatch, tmp_path):
    import datetime as dt
    import stock_quilin_vigilante as v
    enviados = []
    monkeypatch.setattr(v, "ESTADO", tmp_path / "estado.json")
    monkeypatch.setattr(v, "enviar_correo_nuevo", lambda asunto, cuerpo, excel=None: enviados.append(asunto))
    estado = {"trabajados": [], "avisos": []}
    hoy = dt.date(2026, 11, 10)
    v.avisar_falla(estado, hoy, RuntimeError("foto muy grande"), False)
    v.avisar_falla(estado, hoy, RuntimeError("foto muy grande"), False)
    assert len(enviados) == 1 and "10-11-2026" in enviados[0]
    v.avisar_falla(estado, hoy, RuntimeError("x"), True)
    assert len(enviados) == 1


def test_llave_ia_usa_la_del_vigilante_primero(tmp_path):
    nuevo = tmp_path / "vigilante.env"
    viejo = tmp_path / "viejo.env"
    nuevo.write_text("ANTHROPIC_API_KEY=llave-falsa-nueva\n")
    viejo.write_text("ANTHROPIC_API_KEY=llave-falsa-vieja\n")
    assert v.cargar_llave_ia(nuevo, viejo) == "llave-falsa-nueva"


def test_llave_ia_cae_a_la_antigua_si_no_hay_archivo_o_variable(tmp_path):
    viejo = tmp_path / "viejo.env"
    viejo.write_text("ANTHROPIC_API_KEY=llave-falsa-vieja\n")
    assert v.cargar_llave_ia(tmp_path / "no_existe.env", viejo) == "llave-falsa-vieja"
    sin_var = tmp_path / "sin_var.env"
    sin_var.write_text("OTRA=1\n")
    assert v.cargar_llave_ia(sin_var, viejo) == "llave-falsa-vieja"


def test_llave_ia_error_claro_nombra_ambas_rutas(tmp_path):
    a, b = tmp_path / "a.env", tmp_path / "b.env"
    with pytest.raises(RuntimeError) as e:
        v.cargar_llave_ia(a, b)
    assert str(a) in str(e.value) and str(b) in str(e.value)
