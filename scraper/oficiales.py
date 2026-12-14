"""URL del programa oficial (el que imprime cada hipódromo), por hipódromo y fecha.

Cada función devuelve la URL (un PDF, salvo La Plata: una página web) o None si el
sitio todavía no lo publicó (suelen subirlo el día anterior a la reunión).
"""

import json
import re
from datetime import date
from functools import cache

from bs4 import BeautifulSoup

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def _soup(session, url: str) -> BeautifulSoup:
    r = session.get(url, timeout=30)
    r.raise_for_status()
    return BeautifulSoup(r.content, "html.parser")


@cache
def _palermo_programas(session) -> dict[date, str]:
    """Palermo solo lista el/los programas vigentes: {fecha: página de la reunión}."""
    soup = _soup(session, "https://old.palermo.com.ar/es/turf/programa-oficial")
    programas = {}
    for tr in soup.select("table.tabla_ver_dia tr"):
        a = tr.select_one("a[href*='/programa-oficial-reunion/']")
        m = re.search(r"(\d{1,2}) de (\w+) de (\d{4})", tr.get_text(" "))
        if a and m and m.group(2).lower() in MESES:
            programas[date(int(m.group(3)), MESES.index(m.group(2).lower()) + 1, int(m.group(1)))] = a["href"]
    return programas


def palermo(session, fecha: date) -> str | None:
    pagina = _palermo_programas(session).get(fecha)
    if not pagina:
        return None
    a = _soup(session, pagina).select_one("a[href*='/app_programa_oficial/file/'][href$='.pdf']")
    return a["href"] if a else None


def san_isidro(session, fecha: date) -> str | None:
    r = session.get(f"https://hipodromosanisidro.com/programacion/programa-oficial/{fecha.isoformat()}", timeout=30)
    if r.status_code == 404:  # fecha sin reunión publicada
        return None
    r.raise_for_status()
    datos = BeautifulSoup(r.content, "html.parser").select_one('script[data-page="app"]')
    reunion = json.loads(datos.string)["props"].get("reunion") or {} if datos else {}
    # Hay también "Programa Oficial Compacto", "Tela del Programa Oficial", etc.: solo el completo.
    for doc in reunion.get("documentos") or []:
        if doc.get("documento", "").strip().lower() == "programa oficial":
            return doc["url"]
    return None


LA_PLATA = "https://www.hipodromolaplata.gba.gov.ar/h"


@cache
def _la_plata_reuniones(session, anio: int, mes: int) -> dict[str, str]:
    """{fecha ISO: número de reunión} según el calendario del mes."""
    s = _soup(session, f"{LA_PLATA}/index.php?mes={mes}&ano={anio}")
    return {m.group(2): m.group(1) for a in s.select("a[href*='busqueda.php?numReu=']")
            if (m := re.search(r"numReu=(\d+).*fecha=(\d{4}-\d{2}-\d{2})", a["href"]))}


def la_plata(session, fecha: date) -> str | None:
    """La Plata publica en PDF solo el formato revista; el formato lista es una página
    web (la que imprimen desde el navegador), así que se linkea esa página."""
    num = _la_plata_reuniones(session, fecha.year, fecha.month).get(fecha.isoformat())
    if not num:
        return None
    url = (f"{LA_PLATA}/wsAdmin/programaOficial/verTelas.php"
           f"?numReu={num}&ano={fecha.year}&fecha={fecha:%d-%m-%Y}")
    # Sin programa publicado la página viene vacía (sin filas de caballos).
    return url if _soup(session, url).select_one(".mandil") else None


POR_HIPODROMO = {"Palermo": palermo, "San Isidro": san_isidro, "La Plata": la_plata}


def pdf_oficial(session, hipodromo: str, fecha: date) -> str | None:
    buscar = POR_HIPODROMO.get(hipodromo)
    return buscar(session, fecha) if buscar else None
