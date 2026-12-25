"""Comparación del radar con el informe preliminar de siniestralidad fatal de la ANSV.

Uso: comparar_ansv.py [carpeta_datos] [referencia.json] [carpeta_salida]
  carpeta_datos   datos publicados del tablero (eventos.json y meta.json). Por defecto docs/data: traer antes lo que
                  publicó Actions (git pull), porque la copia local se atrasa.
  referencia.json cifras del informe, transcriptas a mano. Por defecto data/referencias/ansv_2026_ene-sep.json.
  carpeta_salida  por defecto salida/comparacion_ansv (escribe index.html y copia el logo).

Los períodos no se superponen (la ANSV cubre enero a septiembre y el radar empieza el 18-10), así que se comparan
ritmos por día y proporciones sobre los datos válidos, nunca totales. CABA queda afuera de los dos lados porque el
informe no la tiene. Ritmo: solo la corrida diaria (desde `inicio_diario`); proporciones: todo el registro.
Los textos interpretativos se escribieron con los datos de diciembre de 2026: revisarlos si se corre con otros datos.
"""
from __future__ import annotations

import json
import shutil
import sys
from collections import Counter
from datetime import date, timedelta
from html import escape
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
datos = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "docs" / "data"
ref_path = Path(sys.argv[2]) if len(sys.argv) > 2 else RAIZ / "data" / "referencias" / "ansv_2026_ene-sep.json"
salida = Path(sys.argv[3]) if len(sys.argv) > 3 else RAIZ / "salida" / "comparacion_ansv"

ROJO, AZUL = "#E73743", "#4886C6"     # radar / ANSV (validados con el validador de paletas: pasan CVD)
MIN_CASOS = 5                          # como MIN_CASOS_TASA del tablero

ansv = json.loads(ref_path.read_text(encoding="utf-8"))
eventos = json.loads((datos / "eventos.json").read_text(encoding="utf-8"))
meta = json.loads((datos / "meta.json").read_text(encoding="utf-8"))
config = yaml.safe_load((RAIZ / "config" / "config.yaml").read_text(encoding="utf-8"))
nombre_prov = {p["id"]: p["nombre"] for p in meta["provincias"]}

inicio = date.fromisoformat(meta["inicio_cobertura"])
inicio_diario = date.fromisoformat(str(config["inicio_diario"]))
hasta = date.fromisoformat(meta["corte"]) - timedelta(days=meta.get("dias_en_carga", 0))   # último día cerrado
dias_diario = (hasta - inicio_diario).days + 1


# ---------- formato ----------
def N(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".")


def D(x: float, n: int = 1) -> str:
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def P(a: float, b: float) -> str:
    return f"{100 * a / b:.0f}%" if b else "s/d"


def dm(d: date) -> str:
    return f"{d.day}/{d.month}"


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def largo(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]}"


# ---------- datos del radar ----------
def fatales(desde: date, hasta_: date) -> list[dict]:
    """Siniestros con al menos una persona fallecida, sin CABA (el informe no la tiene)."""
    return [e for e in eventos if (e.get("fallecidos") or 0) > 0 and e.get("provincia") != "02"
            and desde.isoformat() <= e["fecha"] <= hasta_.isoformat()]


def con_texto(e: dict) -> bool:
    return not e.get("solo_titulos")


diario = fatales(inicio_diario, hasta)
todo = fatales(inicio, hasta)
dias_todo = (hasta - inicio).days + 1

r_sf = len(diario) / dias_diario
r_vf = sum(e["fallecidos"] for e in diario) / dias_diario
r_sf_txt = sum(1 for e in diario if con_texto(e)) / dias_diario
r_vf_txt = sum(e["fallecidos"] for e in diario if con_texto(e)) / dias_diario
titulares = [e for e in diario if not con_texto(e)]
tit_fecha_aprox = sum(1 for e in titulares if e.get("fecha_aproximada"))
tit_una_fuente = sum(1 for e in titulares if e.get("n_fuentes", 1) == 1)
sin_prov_diario = sum(1 for e in diario if not e.get("provincia"))
vf_por_sf_radar = sum(e["fallecidos"] for e in diario) / len(diario)
vf_por_sf_ansv = ansv["totales"]["victimas_fatales"] / ansv["totales"]["siniestros_fatales"]

# Bloques de 7 días contados hacia atrás desde el último día cerrado (solo bloques completos).
bloques = []
fin = hasta
while fin - timedelta(days=6) >= inicio:
    ini = fin - timedelta(days=6)
    xs = fatales(ini, fin)
    bloques.append({"ini": ini, "fin": fin,
                    "vf_txt": sum(e["fallecidos"] for e in xs if con_texto(e)) / 7,
                    "vf_tit": sum(e["fallecidos"] for e in xs if not con_texto(e)) / 7,
                    "sf": len(xs) / 7, "sf_txt": sum(1 for e in xs if con_texto(e)) / 7})
    fin = ini - timedelta(days=1)
bloques.reverse()

# ANSV: víctimas por día de cada mes (para la banda de referencia).
ansv_meses = []
for mes, vf, sf in zip(ansv["meses"], ansv["vf_por_mes"], ansv["sf_por_mes"]):
    a, m = map(int, mes.split("-"))
    dias = ((date(a + (m == 12), m % 12 + 1, 1)) - date(a, m, 1)).days
    ansv_meses.append({"mes": MESES[m - 1].capitalize(), "vf": vf, "sf": sf, "vf_dia": vf / dias})
banda = (min(x["vf_dia"] for x in ansv_meses), max(x["vf_dia"] for x in ansv_meses))
mes_min = min(ansv_meses, key=lambda x: x["vf_dia"])["mes"]
mes_max = max(ansv_meses, key=lambda x: x["vf_dia"])["mes"]


# ---------- proporciones (todo el registro) ----------
def reparto(mapa: dict[str, str | None], campo: str) -> tuple[Counter, int]:
    c = Counter()
    for e in todo:
        k = mapa.get(e.get(campo) or "", None)
        if k:
            c[k] += 1
    return c, sum(c.values())


VIA = {"urbana": "urbana", "rural": "urbana", "ruta_nacional": "ruta_nacional", "ruta_provincial": "ruta_provincial",
       "autopista": "autopista"}
HORA = {"madrugada": "nocturno", "noche": "nocturno", "manana": "diurno", "tarde": "diurno"}
TIPO = {"choque_frontal": "colision", "choque_por_alcance": "colision", "choque_lateral": "colision",
        "choque_sin_detalle": "colision", "multiple": "colision", "caida": "caida", "vuelco": "vuelco",
        "atropello": "atropello_peaton", "despiste": "choque", "tren": "otro"}   # "otro" del radar = sin dato
via_r, via_n = reparto(VIA, "tipo_via")
hora_r, hora_n = reparto(HORA, "franja")
tipo_r, tipo_n = reparto(TIPO, "tipo")
# El atropello de la ANSV es solo a peatones: el de un ciclista es una colisión entre vehículos.
atropello_sin_peaton = sum(1 for e in todo if e.get("tipo") == "atropello" and "peaton" not in (e.get("vehiculos") or []))
tipo_r["atropello_peaton"] -= atropello_sin_peaton
tipo_r["colision"] += atropello_sin_peaton
despiste_moto = sum(1 for e in todo if e.get("tipo") == "despiste" and (e.get("vehiculos") or []) in (["moto"], ["bicicleta"]))
despiste_total = tipo_r["choque"]

con_veh = [e for e in todo if e.get("vehiculos")]
moto_pct = 100 * sum(1 for e in con_veh if "moto" in e["vehiculos"]) / len(con_veh)
peaton_pct = 100 * sum(1 for e in con_veh if "peaton" in e["vehiculos"]) / len(con_veh)

prov_r = Counter(e["provincia"] for e in todo if e.get("provincia"))
prov_r_n = sum(prov_r.values())
sin_prov_todo = sum(1 for e in todo if not e.get("provincia"))
prov_a = ansv["provincias_sf"]
prov_a_n = sum(prov_a.values())
dias_ansv = ansv["dias_promedio"]
provincias = sorted(prov_a, key=lambda k: (-prov_a[k], nombre_prov[k]))
filas_prov = [{"id": k, "nombre": nombre_prov[k], "a": prov_a[k], "r": prov_r.get(k, 0),
               "pa": 100 * prov_a[k] / prov_a_n, "pr": 100 * prov_r.get(k, 0) / prov_r_n} for k in provincias]
for f in filas_prov:
    f["razon"] = f["pr"] / f["pa"] if f["pa"] else 0
fiables = [f for f in filas_prov if f["r"] >= MIN_CASOS and f["a"] >= MIN_CASOS]
de_mas = sorted([f for f in fiables if f["razon"] >= 1.5], key=lambda f: -f["razon"])
de_menos = sorted([f for f in fiables if f["razon"] <= 0.67], key=lambda f: f["razon"])


def lista_nombres(fs: list[dict]) -> str:
    nombres = [escape(f["nombre"]) for f in fs]
    return nombres[0] if len(nombres) == 1 else ", ".join(nombres[:-1]) + " y " + nombres[-1]


def pct_r(c: Counter, n: int, k: str) -> float:
    return 100 * c.get(k, 0) / n if n else 0


# ---------- piezas gráficas ----------
def grafico_ritmo() -> str:
    """Barras apiladas de muertes por día en bloques de 7 días, con la banda mensual de la ANSV detrás."""
    an, alto, izq, der, arriba, abajo = 760, 300, 40, 150, 16, 46
    tope = max([b["vf_txt"] + b["vf_tit"] for b in bloques] + [banda[1]])
    tope_eje = 5 * (int(tope // 5) + 1)
    h = alto - arriba - abajo
    y = lambda v: arriba + h - h * v / tope_eje  # noqa: E731
    ancho = (an - izq - der) / len(bloques)
    p = [f'<svg viewBox="0 0 {an} {alto}" class="grafico" role="img" aria-labelledby="t-ritmo">',
         '<title id="t-ritmo">Personas fallecidas por día: radar por semana y rango mensual de la ANSV</title>',
         f'<defs><pattern id="rayado" patternUnits="userSpaceOnUse" width="6" height="6" patternTransform="rotate(45)">'
         f'<rect width="6" height="6" fill="#fff"/><line x1="0" y1="0" x2="0" y2="6" stroke="{ROJO}" stroke-width="2.6"/>'
         f'</pattern></defs>']
    for v in range(0, tope_eje + 1, 5):
        p.append(f'<line x1="{izq}" x2="{an - der}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grilla"/>'
                 f'<text x="{izq - 8}" y="{y(v) + 4:.1f}" class="eje" text-anchor="end">{v}</text>')
    # Banda de la ANSV (rango de los meses) y línea del promedio.
    p.append(f'<rect x="{izq}" y="{y(banda[1]):.1f}" width="{an - der - izq}" height="{y(banda[0]) - y(banda[1]):.1f}" '
             f'fill="{AZUL}" fill-opacity=".16"><title>ANSV, enero a septiembre: entre {D(banda[0])} y {D(banda[1])} '
             f'personas fallecidas por día según el mes</title></rect>')
    p.append(f'<line x1="{izq}" x2="{an - der}" y1="{y(ansv["totales"]["vf_por_dia"]):.1f}" '
             f'y2="{y(ansv["totales"]["vf_por_dia"]):.1f}" stroke="{AZUL}" stroke-width="2"/>')
    ly = y(ansv["totales"]["vf_por_dia"])
    p.append(f'<text x="{an - der + 8}" y="{ly - 6:.1f}" class="rotulo">ANSV ene-sep</text>'
             f'<text x="{an - der + 8}" y="{ly + 9:.1f}" class="rotulo-n">{D(ansv["totales"]["vf_por_dia"])} por día</text>'
             f'<text x="{an - der + 8}" y="{ly + 24:.1f}" class="eje">Meses: {D(banda[0])} a {D(banda[1])}</text>')
    for i, b in enumerate(bloques):
        x = izq + i * ancho + ancho * 0.18
        w = ancho * 0.64
        total = b["vf_txt"] + b["vf_tit"]
        ayuda = (f'{dm(b["ini"])} al {dm(b["fin"])}: {D(total)} personas fallecidas por día '
                 f'({D(b["vf_txt"])} con texto de la nota, {D(b["vf_tit"])} solo por titulares)')
        p.append(f'<g class="marca"><title>{escape(ayuda)}</title>')
        p.append(f'<rect x="{x - ancho * 0.18:.1f}" y="{arriba}" width="{ancho:.1f}" height="{h}" fill="transparent"/>')
        if b["vf_txt"]:
            p.append(f'<rect x="{x:.1f}" y="{y(b["vf_txt"]):.1f}" width="{w:.1f}" height="{y(0) - y(b["vf_txt"]):.1f}" fill="{ROJO}"/>')
        if b["vf_tit"]:
            y0 = y(b["vf_txt"]) - (2 if b["vf_txt"] else 0)
            p.append(f'<rect x="{x + .6:.1f}" y="{y(total) - 2 + .6:.1f}" width="{w - 1.2:.1f}" '
                     f'height="{max(0, y0 - y(total) - .6 + 2 - .6):.1f}" fill="url(#rayado)" stroke="{ROJO}" stroke-width="1.2"/>')
        p.append(f'<text x="{x + w / 2:.1f}" y="{y(total) - 6:.1f}" class="valor" text-anchor="middle">{D(total)}</text>')
        p.append("</g>")
        p.append(f'<text x="{x + w / 2:.1f}" y="{alto - abajo + 16}" class="eje" text-anchor="middle">{dm(b["ini"])} al</text>'
                 f'<text x="{x + w / 2:.1f}" y="{alto - abajo + 29}" class="eje" text-anchor="middle">{dm(b["fin"])}</text>')
    # Línea del comienzo de la corrida diaria.
    for i, b in enumerate(bloques):
        if b["ini"] <= inicio_diario <= b["fin"]:
            xc = izq + i * ancho + ancho * (inicio_diario - b["ini"]).days / 7
            p.append(f'<line x1="{xc:.1f}" x2="{xc:.1f}" y1="{arriba}" y2="{alto - abajo}" class="corte"/>'
                     f'<text x="{xc - 6:.1f}" y="{arriba + 10}" class="corte-txt" text-anchor="end">Notas recuperadas</text>'
                     f'<text x="{xc + 6:.1f}" y="{arriba + 10}" class="corte-txt">Corrida diaria</text>')
    p.append("</svg>")
    return "".join(p)


def pares(titulo: str, filas: list[tuple[str, float, float]], base_a: int, base_r: int, nota: str = "") -> str:
    """Barras pareadas ANSV / radar en porcentaje de los datos válidos."""
    tope = max([max(a, r) for _, a, r in filas] + [1])
    out = [f'<div class="tarjeta"><h3>{escape(titulo)}</h3><div class="pares">']
    for nombre, a, r in filas:
        out.append(f'<div class="par" title="{escape(nombre)}: ANSV {a:.0f}%, radar {r:.0f}%">'
                   f'<span class="nom">{escape(nombre)}</span>'
                   f'<span class="pista"><span class="b ansv" style="width:{100 * a / tope:.1f}%"></span></span><span class="val">{a:.0f}%</span>'
                   f'<span class="pista"><span class="b radar" style="width:{100 * r / tope:.1f}%"></span></span><span class="val">{r:.0f}%</span></div>')
    out.append(f'</div><p class="base">Base válida: ANSV {N(base_a)} siniestros fatales · radar {N(base_r)}.{(" " + nota) if nota else ""}</p>')
    tabla_filas = [[n, f"{a:.0f}%", f"{r:.0f}%", f"{r - a:+.0f}".replace("+0", "0")] for n, a, r in filas]
    out.append(f'<details><summary>Ver datos</summary>{tabla(["Categoría", "ANSV", "Radar", "Diferencia (puntos)"], tabla_filas, (1, 2, 3))}</details></div>')
    return "".join(out)


def tabla(encabezados: list[str], filas: list[list], numericas=()) -> str:
    out = ['<div class="tabla-env"><table><thead><tr>']
    out += [f'<th{" class=num" if i in numericas else ""}>{escape(h)}</th>' for i, h in enumerate(encabezados)]
    out.append("</tr></thead><tbody>")
    for f in filas:
        out.append("<tr>" + "".join(f'<td{" class=num" if i in numericas else ""}>{escape(str(v))}</td>'
                                    for i, v in enumerate(f)) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def mancuernas() -> str:
    """Una fila por provincia: participación en los siniestros fatales según la ANSV (azul) y el radar (rojo)."""
    tope = 5 * (int(max(max(f["pa"], f["pr"]) for f in filas_prov) // 5) + 1)
    marcas = "".join(f'<span class="tic{"" if v % 10 == 0 else " menor"}" style="left:{100 * v / tope:.1f}%">{v}%</span>'
                     for v in range(0, tope + 1, 5))
    out = [f'<div class="mancuernas"><div class="fila-m eje-m"><span></span><span class="pista-m">{marcas}</span><span class="val-m">ANSV · radar</span></div>']
    for f in filas_prov:
        poco = f["r"] < MIN_CASOS
        a, r = 100 * f["pa"] / tope, 100 * f["pr"] / tope
        ayuda = (f'{f["nombre"]}: {f["pa"]:.1f}% de los siniestros fatales según la ANSV ({N(f["a"])}), '
                 f'{f["pr"]:.1f}% en el radar ({N(f["r"])})' + (" - pocos casos en el radar" if poco else "")).replace(".", ",")
        out.append(f'<div class="fila-m{" poco" if poco else ""}" title="{escape(ayuda)}"><span class="nom">{escape(f["nombre"])}</span>'
                   f'<span class="pista-m"><span class="union" style="left:{min(a, r):.1f}%;width:{abs(a - r):.1f}%"></span>'
                   f'<span class="punto ansv" style="left:{a:.1f}%"></span><span class="punto radar" style="left:{r:.1f}%"></span></span>'
                   f'<span class="val-m">{f["pa"]:.0f}% · {f["pr"]:.0f}%</span></div>')
    out.append("</div>")
    return "".join(out)


# ---------- textos ----------
diferencia_txt = r_vf / ansv["totales"]["vf_por_dia"]
hallazgos = [
    f"<strong>Cuánto ve el radar.</strong> En la corrida diaria ({largo(inicio_diario)} al {largo(hasta)}) el radar registró "
    f"{D(r_vf_txt)} personas fallecidas por día en siniestros con el texto de al menos una nota, casi lo mismo que las "
    f"{D(ansv['totales']['vf_por_dia'])} por día del informe oficial (no quiere decir que vea casi todas las muertes: "
    f"esa cuenta deja afuera siniestros reales conocidos solo por titulares, y los períodos son distintos). Si se suman los siniestros conocidos solo por "
    f"titulares, el radar llega a {D(r_vf)} por día ({D(diferencia_txt)} veces la cifra oficial). La cifra sube semana a "
    f"semana, al mismo tiempo que el radar procesa más notas por corrida (en la última, {D(bloques[-1]['vf_txt'])} con texto y "
    f"{D(bloques[-1]['vf_txt'] + bloques[-1]['vf_tit'])} en total): no hay una proporción fija entre las dos fuentes.",
    f"<strong>La diferencia está en los titulares.</strong> De los {N(len(titulares))} siniestros fatales conocidos solo por "
    f"titulares, {P(tit_una_fuente, len(titulares))} tienen una sola nota y {P(tit_fecha_aprox, len(titulares))} llevan como "
    f"fecha la de publicación, no la del hecho. Probablemente ahí estén las notas de seguimiento de siniestros ya contados y los duplicados que la "
    f"agrupación no puede separar sin el texto (falta revisarlos uno por uno). La cifra del radar está entre las dos.",
    f"<strong>Horario: casi igual.</strong> {pct_r(hora_r, hora_n, 'nocturno'):.0f}% de los siniestros fatales del radar con "
    f"hora conocida fueron de noche o de madrugada, contra {ansv['horario']['porcentajes']['nocturno']}% en el informe.",
    f"<strong>La prensa mira más las rutas nacionales y las autopistas.</strong> Rutas nacionales: "
    f"{pct_r(via_r, via_n, 'ruta_nacional'):.0f}% en el radar y {ansv['tipo_via']['porcentajes']['ruta_nacional']}% en la ANSV; "
    f"autopistas: {pct_r(via_r, via_n, 'autopista'):.0f}% y {ansv['tipo_via']['porcentajes']['autopista']}%. Las rutas "
    f"provinciales quedan abajo ({pct_r(via_r, via_n, 'ruta_provincial'):.0f}% contra "
    f"{ansv['tipo_via']['porcentajes']['ruta_provincial']}%).",
    f"<strong>Tipos de siniestro parecidos.</strong> Las colisiones entre vehículos pesan casi lo mismo "
    f"({pct_r(tipo_r, tipo_n, 'colision'):.0f}% en el radar y {ansv['tipo_siniestro']['porcentajes']['colision']}% en la ANSV). "
    f"Los siniestros de un solo vehículo se reparten distinto: el radar anota pocas caídas "
    f"({pct_r(tipo_r, tipo_n, 'caida'):.0f}% contra {ansv['tipo_siniestro']['porcentajes']['caida']}%) porque muchas quedan "
    f"como despiste ({despiste_moto} de sus {despiste_total} despistes fatales tienen solo una moto o una bicicleta). Caídas y "
    f"despistes juntos suman {pct_r(tipo_r, tipo_n, 'caida') + pct_r(tipo_r, tipo_n, 'choque'):.0f}%, contra "
    f"{ansv['tipo_siniestro']['porcentajes']['caida'] + ansv['tipo_siniestro']['porcentajes']['choque']}% de caídas y choques "
    f"en el informe. Los atropellos de peatones aparecen algo más en el radar "
    f"({pct_r(tipo_r, tipo_n, 'atropello_peaton'):.0f}% contra {ansv['tipo_siniestro']['porcentajes']['atropello_peaton']}%).",
    f"<strong>Provincias con menos prensa que siniestros:</strong> {lista_nombres(de_menos)}. "
    f"<strong>Con más:</strong> {lista_nombres(de_mas)}. El radar refleja cuánto publican los medios de cada provincia, "
    f"no solo cuántos siniestros hay.",
]

for_arriba = [
    "Siniestros contados dos veces: sin el texto de la nota, la agrupación no siempre puede saber que dos titulares hablan del mismo choque.",
    "Notas de seguimiento (una excarcelación, una muerte posterior) que quedan como un siniestro nuevo cuando la nota no da la fecha del hecho.",
    "La corrida diaria no tuvo la revisión manual que se hizo sobre lo recuperado (que sacó siniestros de otros países y balances).",
]
for_abajo = [
    "Muertes posteriores: la ANSV cuenta a quien muere hasta 30 días después; la prensa casi nunca vuelve sobre el caso.",
    "Siniestros que no llegan a ningún medio, o a medios que Google News y los feeds del radar no leen.",
    "En las grandes ciudades un choque fatal compite con más noticias: Buenos Aires tiene la cuarta parte de los siniestros fatales del informe y una parte menor del radar.",
]
sobre_ansv = [
    f"Es un informe parcial y preliminar con datos al {ansv['datos_al'][8:10]}/{ansv['datos_al'][5:7]}/{ansv['datos_al'][:4]}: "
    "la base se sigue completando y las cifras pueden cambiar en la próxima actualización.",
    "Las víctimas de Buenos Aires y Mendoza llevan un factor de ajuste de 1,3 (esas provincias informan solo las muertes en el lugar). "
    "Por eso las provincias se comparan por siniestros fatales, que no tienen ajuste.",
    f"Cubre enero a septiembre y el radar, octubre a diciembre. Entre meses, la ANSV va de {D(banda[0])} ({mes_min.lower()}) "
    f"a {D(banda[1])} ({mes_max.lower()}) personas fallecidas por día: la época del año no alcanza para explicar que el "
    "total del radar casi duplique la cifra oficial.",
]

# ---------- página ----------
tiles = [
    (D(ansv["totales"]["vf_por_dia"]), "Personas fallecidas por día según la ANSV (enero a septiembre, sin CABA)", "ansv"),
    (D(r_vf_txt), f"Por día en el radar, siniestros con el texto de la nota ({dm(inicio_diario)} al {dm(hasta)})", "radar"),
    (D(r_vf), "Por día en el radar, sumando los conocidos solo por titulares", "radar-claro"),
    (f"{D(vf_por_sf_ansv, 2)} · {D(vf_por_sf_radar, 2)}", "Personas fallecidas por siniestro fatal: ANSV · radar", ""),
]
html_tiles = "".join(f'<div class="tile {c}"><span class="tile-n">{v}</span><span class="tile-l">{escape(l)}</span></div>'
                     for v, l, c in tiles)

tabla_bloques = tabla(
    ["Días", "Fallecidos por día (con texto)", "Fallecidos por día (solo titulares)", "Total por día", "Siniestros fatales por día"],
    [[f'{dm(b["ini"])} al {dm(b["fin"])}', D(b["vf_txt"]), D(b["vf_tit"]), D(b["vf_txt"] + b["vf_tit"]), D(b["sf"])]
     for b in bloques], (1, 2, 3, 4))
tabla_meses = tabla(["Mes", "Siniestros fatales", "Víctimas fatales", "Víctimas por día"],
                    [[m["mes"], N(m["sf"]), N(m["vf"]), D(m["vf_dia"])] for m in ansv_meses], (1, 2, 3))
tabla_prov = tabla(
    ["Provincia", "ANSV: siniestros fatales", "ANSV: %", "Radar: siniestros fatales", "Radar: %", "Radar / ANSV"],
    [[f["nombre"], N(f["a"]), D(f["pa"]), N(f["r"]), D(f["pr"]),
      (D(f["razon"], 2) if f["r"] >= MIN_CASOS else "Pocos casos")] for f in filas_prov], (1, 2, 3, 4, 5))

pv, ph, pt = ansv["tipo_via"]["porcentajes"], ansv["horario"]["porcentajes"], ansv["tipo_siniestro"]["porcentajes"]
graf_hora = pares("Horario", [("Noche y madrugada", ph["nocturno"], pct_r(hora_r, hora_n, "nocturno")),
                              ("Mañana y tarde", ph["diurno"], pct_r(hora_r, hora_n, "diurno"))],
                  ansv["horario"]["base_valida"], hora_n,
                  "ANSV: nocturno de 19:01 a 7:00. Radar: noche (19 a 24 h) y madrugada (0 a 6 h); la hora de 6 a 7 queda del lado diurno.")
graf_via = pares("Tipo de vía", [("Calles, avenidas y caminos", pv["urbana"], pct_r(via_r, via_n, "urbana")),
                                 ("Rutas nacionales", pv["ruta_nacional"], pct_r(via_r, via_n, "ruta_nacional")),
                                 ("Rutas provinciales", pv["ruta_provincial"], pct_r(via_r, via_n, "ruta_provincial")),
                                 ("Autopistas y autovías", pv["autopista"], pct_r(via_r, via_n, "autopista"))],
                 ansv["tipo_via"]["base_valida"], via_n,
                 "Los caminos rurales del radar van con las calles, como en el informe.")
graf_tipo = pares("Tipo de siniestro", [("Colisión entre vehículos", pt["colision"], pct_r(tipo_r, tipo_n, "colision")),
                                        ("Caída de moto o bicicleta", pt["caida"], pct_r(tipo_r, tipo_n, "caida")),
                                        ("Vuelco", pt["vuelco"], pct_r(tipo_r, tipo_n, "vuelco")),
                                        ("Atropello de peatón", pt["atropello_peaton"], pct_r(tipo_r, tipo_n, "atropello_peaton")),
                                        ("Choque (ANSV) · despiste (radar)", pt["choque"], pct_r(tipo_r, tipo_n, "choque")),
                                        ("Otro (en el radar: con un tren)", pt["otro"], pct_r(tipo_r, tipo_n, "otro"))],
                  ansv["tipo_siniestro"]["base_valida"], tipo_n,
                  f"Equivalencia hecha por el radar, aproximada: los atropellos de ciclistas del radar ({atropello_sin_peaton}) van con las "
                  f"colisiones; el despiste (salida de la calzada o choque contra un objeto fijo) se compara con el choque del informe. "
                  f"Los siniestros del radar sin tipo descripto no cuentan.")

leyenda = (f'<div class="leyenda"><span><span class="muestra" style="background:{AZUL}"></span>ANSV (informe oficial)</span>'
           f'<span><span class="muestra" style="background:{ROJO}"></span>Radar Vial</span></div>')

html = f"""<!DOCTYPE html>
<html lang="es-AR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Radar Vial y el informe de la ANSV</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Encode+Sans:wght@400;500;600;700;800;900&display=swap" rel="stylesheet">
<style>
/* Tokens del tablero de Radar Vial (Cruz Roja Argentina). Radar en rojo, ANSV en azul de la paleta institucional. */
:root {{
  --rojo: {ROJO}; --rojo-texto: #C11F2A; --azul: {AZUL}; --azul-texto: #2F6DAE; --tinta: #231F20; --pizarra: #5E686F;
  --papel: #FAF8F7; --bruma: #F1F3F4; --blanco: #FFFFFF; --linea: #E3E6E8; --linea-fuerte: #C9CFD3;
  --fuente: 'Encode Sans', 'Helvetica Neue', Arial, sans-serif;
  color-scheme: light;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--papel); color: var(--tinta); font-family: var(--fuente); font-size: 16px; line-height: 1.55; }}
.envoltura {{ max-width: 1040px; margin: 0 auto; padding: 32px 16px 56px; }}
.antetitulo {{ display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 13px; letter-spacing: .12em; text-transform: uppercase; color: var(--rojo-texto); margin: 0 0 10px; }}
.antetitulo::before {{ content: ""; width: 24px; height: 3px; background: var(--rojo); }}
h1 {{ font-weight: 900; font-size: clamp(30px, 5vw, 48px); line-height: 1.06; letter-spacing: -.02em; margin: 0; text-wrap: balance; }}
h2 {{ font-weight: 800; font-size: 24px; line-height: 1.2; margin: 44px 0 6px; text-wrap: balance; }}
h3 {{ font-weight: 700; font-size: 17px; margin: 0 0 12px; }}
p, li {{ max-width: 72ch; }}
.bajada {{ font-size: 19px; color: var(--pizarra); margin: 14px 0 0; }}
.sub {{ color: var(--pizarra); font-size: 15px; margin: 0 0 14px; }}
.tiles {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin: 28px 0 8px; }}
.tile {{ background: var(--blanco); border: 1px solid var(--linea); border-radius: 8px; padding: 16px; display: flex; flex-direction: column; gap: 6px; border-top: 4px solid var(--linea-fuerte); }}
.tile.ansv {{ border-top-color: var(--azul); }}
.tile.radar {{ border-top-color: var(--rojo); }}
.tile.radar-claro {{ border-top: 4px dashed var(--rojo); }}
.tile-n {{ font-size: 36px; font-weight: 900; line-height: 1; font-variant-numeric: tabular-nums; }}
.tile-l {{ font-size: 14px; color: var(--pizarra); line-height: 1.35; }}
.aviso {{ border-left: 4px solid var(--rojo); background: var(--blanco); padding: 14px 18px; margin: 24px 0; border-radius: 0 8px 8px 0; }}
.aviso p {{ margin: 6px 0; }}
ul.hallazgos {{ padding-left: 20px; display: grid; gap: 10px; margin: 0; }}
.tarjeta {{ background: var(--blanco); border: 1px solid var(--linea); border-radius: 8px; padding: 18px; margin: 14px 0; min-width: 0; }}
.grilla-3 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; align-items: start; }}
.grilla-3 .tarjeta {{ margin: 0; }}
svg.grafico {{ width: 100%; height: auto; display: block; }}
svg .grilla {{ stroke: var(--linea); stroke-width: 1; }}
svg .eje {{ fill: var(--pizarra); font-size: 11px; font-family: var(--fuente); }}
svg .valor {{ fill: var(--tinta); font-size: 12px; font-weight: 700; font-family: var(--fuente); paint-order: stroke; stroke: #fff; stroke-width: 4px; stroke-linejoin: round; }}
svg .rotulo {{ fill: var(--tinta); font-size: 12px; font-weight: 700; font-family: var(--fuente); }}
svg .rotulo-n {{ fill: var(--tinta); font-size: 12px; font-family: var(--fuente); }}
svg .corte {{ stroke: var(--tinta); stroke-width: 1.2; stroke-dasharray: 4 3; }}
svg .corte-txt {{ fill: var(--pizarra); font-size: 11px; font-weight: 600; font-family: var(--fuente); }}
svg .marca:hover rect[fill="transparent"] {{ fill: rgba(35,31,32,.05); }}
.leyenda {{ display: flex; flex-wrap: wrap; gap: 8px 18px; font-size: 13px; color: var(--pizarra); margin: 10px 0 0; }}
.muestra {{ display: inline-block; width: 12px; height: 12px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }}
.muestra.rayada {{ background: repeating-linear-gradient(45deg, var(--rojo) 0 2px, #fff 2px 5px); outline: 1px solid var(--rojo); outline-offset: -1px; }}
.muestra.banda {{ background: rgba(72,134,198,.16); border-top: 2px solid var(--azul); border-radius: 0; }}
.pares {{ display: grid; gap: 10px; }}
.par {{ display: grid; grid-template-columns: 1fr 42px; gap: 3px 8px; align-items: center; font-size: 14px; }}
.par .nom {{ grid-column: 1 / -1; font-weight: 600; }}
.pista {{ background: var(--bruma); height: 12px; border-radius: 3px; overflow: hidden; }}
.b {{ display: block; height: 100%; border-radius: 0 4px 4px 0; }}
.b.ansv {{ background: var(--azul); }}
.b.radar {{ background: var(--rojo); }}
.val {{ text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; font-size: 13px; }}
.base {{ font-size: 12px; color: var(--pizarra); margin: 12px 0 0; }}
.mancuernas {{ display: grid; gap: 2px; }}
.fila-m {{ display: grid; grid-template-columns: minmax(96px, 180px) 1fr 78px; gap: 10px; align-items: center; font-size: 14px; padding: 3px 0; border-radius: 4px; }}
.fila-m:not(.eje-m):hover {{ background: var(--bruma); }}
.pista-m {{ position: relative; height: 16px; }}
.fila-m:not(.eje-m) .pista-m {{ background: linear-gradient(var(--linea), var(--linea)) center / 100% 1px no-repeat; }}
.eje-m .pista-m {{ height: 18px; }}
.tic {{ position: absolute; top: 0; transform: translateX(-50%); font-size: 11px; color: var(--pizarra); }}
.tic:first-child {{ transform: none; }}
.tic:last-child {{ transform: translateX(-100%); }}
.union {{ position: absolute; top: 50%; height: 2px; margin-top: -1px; background: var(--linea-fuerte); }}
/* ANSV es un anillo y el radar un punto lleno: si coinciden, el punto queda dentro del anillo y se ven los dos. */
.punto {{ position: absolute; top: 50%; border-radius: 50%; transform: translate(-50%, -50%); }}
.punto.ansv {{ width: 12px; height: 12px; background: var(--blanco); border: 3px solid var(--azul); }}
.punto.radar {{ width: 10px; height: 10px; background: var(--rojo); }}
.fila-m.poco .punto.radar {{ background: var(--blanco); border: 2px solid var(--rojo); width: 6px; height: 6px; }}
.muestra.anillo {{ background: var(--blanco); border: 3px solid var(--azul); border-radius: 50%; width: 12px; height: 12px; box-sizing: border-box; }}
.muestra.punto-r {{ background: var(--rojo); border-radius: 50%; }}
.fila-m.poco .nom::after {{ content: " *"; color: var(--pizarra); }}
.val-m {{ text-align: right; font-variant-numeric: tabular-nums; font-size: 13px; color: var(--pizarra); white-space: nowrap; }}
.tabla-env {{ overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; font-size: 14px; margin-top: 8px; }}
th, td {{ text-align: left; padding: 7px 10px; border-bottom: 1px solid var(--linea); }}
th {{ font-size: 12px; letter-spacing: .04em; color: var(--pizarra); font-weight: 700; }}
td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
details summary {{ cursor: pointer; color: var(--rojo-texto); font-weight: 600; margin-top: 12px; font-size: 14px; }}
.columnas {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }}
.columnas .tarjeta {{ margin: 0; }}
.columnas ul {{ padding-left: 18px; margin: 0; display: grid; gap: 8px; font-size: 15px; }}
.tag {{ display: inline-block; font-size: 12px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; padding: 2px 8px; border-radius: 999px; margin-bottom: 10px; }}
.tag.arriba {{ background: #FCE4E6; color: var(--rojo-texto); }}
.tag.abajo {{ background: #E3EDF8; color: var(--azul-texto); }}
.tag.neutro {{ background: var(--bruma); color: var(--pizarra); }}
.nocomp {{ background: var(--bruma); border-radius: 8px; padding: 16px 20px; }}
.nocomp ul {{ padding-left: 20px; margin: 8px 0 0; display: grid; gap: 8px; }}
.nocomp li, .nocomp p {{ max-width: 96ch; }}
.pie {{ margin-top: 48px; padding-top: 18px; border-top: 2px solid var(--rojo); color: var(--pizarra); font-size: 13px; display: grid; gap: 14px; }}
.pie p {{ margin: 0; max-width: none; }}
.pie img {{ width: min(440px, 100%); height: auto; }}
.desplazable {{ overflow-x: auto; }}
@media (max-width: 560px) {{
  .fila-m {{ grid-template-columns: 92px 1fr 62px; gap: 6px; font-size: 13px; }}
  .tic.menor {{ display: none; }}
  .desplazable svg.grafico {{ min-width: 620px; }}
  .tile-n {{ font-size: 30px; }}
}}
</style>
</head>
<body>
<main class="envoltura">
<p class="antetitulo">Radar Vial · Comparación con datos oficiales</p>
<h1>El radar frente al informe de siniestralidad fatal de la ANSV</h1>
<p class="bajada">El informe preliminar de la Agencia Nacional de Seguridad Vial cubre de enero a septiembre de 2026; el radar
registra desde el {largo(inicio)}. Los períodos no se superponen: se comparan ritmos por día y proporciones, no totales.</p>

<div class="tiles">{html_tiles}</div>

<div class="aviso">
<p><strong>Cómo leer esta comparación.</strong> La ANSV cuenta las muertes que informan las provincias (policías y
observatorios), incluidas las que ocurren hasta 30 días después del siniestro. El radar cuenta lo que publica la prensa.
En los dos lados queda afuera la Ciudad de Buenos Aires, que no está en el informe. El ritmo del radar sale de la corrida
diaria ({largo(inicio_diario)} al {largo(hasta)}, {dias_diario} días cerrados); las proporciones, de todo el registro
({largo(inicio)} al {largo(hasta)}, {N(len(todo))} siniestros fatales), para tener más casos.</p>
</div>

<h2>Lo principal</h2>
<ul class="hallazgos">{"".join(f"<li>{x}</li>" for x in hallazgos)}</ul>

<h2>Cuántas muertes por día</h2>
<p class="sub">Personas fallecidas por día en el radar, en bloques de 7 días, frente al rango de los meses del informe oficial.
Antes del {largo(inicio_diario)} son notas recuperadas después, casi todas solo con el título: la parte rayada no se compara
de un lado al otro de la línea.</p>
<div class="tarjeta">
<div class="desplazable">{grafico_ritmo()}</div>
<div class="leyenda"><span><span class="muestra" style="background:{ROJO}"></span>Radar: siniestros con el texto de al menos una nota</span>
<span><span class="muestra rayada"></span>Radar: conocidos solo por titulares</span>
<span><span class="muestra banda"></span>ANSV: promedio de enero a septiembre y rango de los meses</span></div>
<details><summary>Ver datos del radar</summary>{tabla_bloques}</details>
<details><summary>Ver datos de la ANSV por mes</summary>{tabla_meses}</details>
</div>

<h2>Dónde: participación de cada provincia</h2>
<p class="sub">Porcentaje de los siniestros fatales del país (sin CABA) que ocurrió en cada provincia. Ordenadas según el informe
oficial. Se usan siniestros y no víctimas porque las víctimas de Buenos Aires y Mendoza llevan un ajuste en el informe.
* Menos de {MIN_CASOS} casos en el radar: el punto hueco no es confiable.{f" {N(sin_prov_todo)} siniestros fatales del radar no tienen provincia y no cuentan acá." if sin_prov_todo else ""}</p>
<div class="tarjeta">
<div class="leyenda"><span><span class="muestra anillo"></span>ANSV (informe oficial)</span><span><span class="muestra punto-r"></span>Radar Vial</span></div>
{mancuernas()}
<details><summary>Ver datos por provincia</summary>{tabla_prov}
<p class="base">Radar / ANSV: cuántas veces pesa la provincia en el radar respecto del informe. Más de 1, la prensa la
muestra más de lo que pesa en las cifras oficiales; menos de 1, menos.</p></details>
</div>

<h2>Cómo fueron</h2>
<p class="sub">Porcentaje sobre los siniestros fatales con el dato conocido, como en el informe. En el radar, la mayoría de los
siniestros conocidos solo por titulares no tienen hora ni tipo de vía y no entran en estas cuentas.</p>
{leyenda}
<div class="grilla-3">{graf_hora}{graf_via}{graf_tipo}</div>

<h2>Por qué los números no coinciden</h2>
<div class="columnas">
<div class="tarjeta"><span class="tag arriba">Suben el radar</span><ul>{"".join(f"<li>{escape(x)}</li>" for x in for_arriba)}</ul></div>
<div class="tarjeta"><span class="tag abajo">Bajan el radar</span><ul>{"".join(f"<li>{escape(x)}</li>" for x in for_abajo)}</ul></div>
<div class="tarjeta"><span class="tag neutro">Sobre el informe oficial</span><ul>{"".join(f"<li>{escape(x)}</li>" for x in sobre_ansv)}</ul></div>
</div>

<h2>Lo que todavía no se puede comparar</h2>
<div class="nocomp">
<ul>
<li><strong>Tipo de usuario de la víctima.</strong> La ANSV dice que {ansv['usuario_victima']['porcentajes']['moto']}% de las
personas fallecidas iban en moto y {ansv['usuario_victima']['porcentajes']['peaton']}% eran peatones. El radar registra los
vehículos de cada siniestro, no quién murió: hay una moto en el {moto_pct:.0f}% de sus siniestros fatales y un peatón en el
{peaton_pct:.0f}%, pero un choque entre una moto y un camión cuenta para los dos.</li>
<li><strong>Edad.</strong> El informe da edades de las víctimas; el radar anota grupos de edad de todas las personas
involucradas y con otros cortes.</li>
<li><strong>Género.</strong> El radar no lo registra.</li>
</ul>
<p>Para comparar el perfil de las víctimas, la ficha del radar tendría que anotar el tipo de usuario de cada persona fallecida.</p>
</div>

<footer class="pie">
<p><strong>Fuentes.</strong> {escape(ansv["cita"])}: {escape(ansv["titulo"])}, datos parciales y preliminares al
{ansv['datos_al'][8:10]}/{ansv['datos_al'][5:7]}/{ansv['datos_al'][:4]}, sin CABA. Radar Vial, Observatorio Humanitario de
Cruz Roja Argentina: siniestros detectados en la prensa, datos publicados el {meta["generado"][8:10]}/{meta["generado"][5:7]}/{meta["generado"][:4]},
días cerrados hasta el {largo(hasta)}.</p>
<p>Equivalencias del radar: noche y madrugada = nocturno; caminos rurales = vías urbanas; colisión = choque frontal, por
alcance, lateral, sin detalle y múltiple, más los atropellos de ciclistas; atropello = solo con un peatón; despiste se 
compara con choque; con un tren = otro. Un siniestro del radar es
fatal si alguna nota informa al menos una persona fallecida.</p>
<img src="logo-observatorio-humanitario.png" alt="Cruz Roja Argentina · Observatorio Humanitario">
</footer>
</main>
</body>
</html>
"""

assert "—" not in html, "sin rayas largas"
salida.mkdir(parents=True, exist_ok=True)
(salida / "index.html").write_text(html, encoding="utf-8", newline="\n")
shutil.copyfile(RAIZ / "docs" / "assets" / "logo-observatorio-humanitario.png", salida / "logo-observatorio-humanitario.png")
print("ok", salida / "index.html", len(html))
print(f"diario {dias_diario} d: SF {D(r_sf)} VF {D(r_vf)} | con texto SF {D(r_sf_txt)} VF {D(r_vf_txt)} | sin prov {sin_prov_diario}")
print("bloques", [(dm(b["ini"]), D(b["vf_txt"]), D(b["vf_tit"])) for b in bloques])
print("via", dict(via_r), via_n, "| hora", dict(hora_r), hora_n, "| tipo", dict(tipo_r), tipo_n)
print("de mas", [(f["nombre"], D(f["razon"], 2)) for f in de_mas], "| de menos", [(f["nombre"], D(f["razon"], 2)) for f in de_menos])
