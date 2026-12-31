import json
import math
import os
import sys
import urllib.request
from html import escape
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
RECURSOS = json.loads((CARPETA / "recursos.json").read_text(encoding="utf-8"))
SALIDA = CARPETA.parent / "assets"

CONSULTA = """
query($usuario: String!) {
  user(login: $usuario) {
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount contributionLevel } }
      }
      commitContributionsByRepository(maxRepositories: 100) {
        contributions { totalCount }
        repository {
          nameWithOwner
          languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
            edges { size node { name color } }
          }
        }
      }
    }
  }
}
"""

NIVELES = {
    "NONE": "#2a2a31",
    "FIRST_QUARTILE": "#3fae52",
    "SECOND_QUARTILE": "#4a6cf0",
    "THIRD_QUARTILE": "#f2c230",
    "FOURTH_QUARTILE": "#e0393e",
}
LENGUAJES = {"C#": "#9b5fc0", "Python": "#4fb477", "TypeScript": "#3178c6", "Dart": "#2bb7c9", "JavaScript": "#f0db4f"}
BLANCO, CREMA, GRIS, COBRE = "#f1ece4", "#cfc8bc", "#a29d94", "#e0a468"
LADRILLO = 7
MAXIMO = 8


def consultar(usuario, token):
    pedido = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": CONSULTA, "variables": {"usuario": usuario}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": usuario},
    )
    with urllib.request.urlopen(pedido, timeout=60) as respuesta:
        datos = json.load(respuesta)
    if datos.get("errors") or not (datos.get("data") or {}).get("user"):
        sys.exit(f"GitHub no devolvió los datos: {datos.get('errors')}")
    return datos["data"]["user"]["contributionsCollection"]


def resumir(datos, usuario):
    calendario = datos["contributionCalendar"]
    semanas = [semana["contributionDays"] for semana in calendario["weeks"]][-53:]
    racha = mejor = 0
    for dia in (d for semana in semanas for d in semana):
        racha = racha + 1 if dia["contributionCount"] else 0
        mejor = max(mejor, racha)

    pesos, colores = {}, {}
    for fila in datos["commitContributionsByRepository"]:
        repo = fila["repository"]
        lenguajes = repo["languages"]["edges"]
        total = sum(l["size"] for l in lenguajes)
        if not total or repo["nameWithOwner"].lower() == f"{usuario}/{usuario}".lower():
            continue
        for l in lenguajes:
            nombre = l["node"]["name"]
            pesos[nombre] = pesos.get(nombre, 0) + fila["contributions"]["totalCount"] * l["size"] / total
            colores[nombre] = LENGUAJES.get(nombre) or l["node"]["color"] or GRIS
    suma = sum(pesos.values())
    orden = sorted(pesos, key=lambda n: (-pesos[n], n))
    lista = [(n, colores[n], pesos[n] / suma) for n in orden[:5]]
    if len(orden) > 5:
        lista.append(("Otros", "#8a857c", 1 - sum(p for _, _, p in lista)))

    return {
        "semanas": semanas,
        "total": calendario["totalContributions"],
        "commits": datos["totalCommitContributions"],
        "privadas": datos["restrictedContributionsCount"],
        "racha": mejor,
        "maximo": max((d["contributionCount"] for s in semanas for d in s), default=0),
        "lenguajes": lista,
    }


def tono(color, factor):
    return "#" + "".join(f"{min(255, int(int(color[i:i + 2], 16) * factor)):02x}" for i in (1, 3, 5))


def columna(color, bloques, a, b):
    """Una columna de bloques con sus cuatro botones encima."""
    alto = bloques * LADRILLO
    x, y = a - 0.4, b - 0.2
    partes = []
    if alto:
        partes.append(f'<path d="M{-x:.1f} {-alto}L0 {y - alto:.1f}V{y:.1f}L{-x:.1f} 0Z" fill="{tono(color, .62)}"/>')
        partes.append(f'<path d="M{x:.1f} {-alto}L0 {y - alto:.1f}V{y:.1f}L{x:.1f} 0Z" fill="{tono(color, .82)}"/>')
    partes.append(f'<path d="M0 {-y - alto:.1f}L{x:.1f} {-alto}L0 {y - alto:.1f}L{-x:.1f} {-alto}Z" fill="{color}"/>')
    for n in range(LADRILLO, alto, LADRILLO):
        partes.append(f'<path d="M{-x:.1f} {-n}L0 {y - n:.1f}L{x:.1f} {-n}" fill="none" stroke="{tono(color, .42)}" stroke-width=".9"/>')
    for cx, cy in ((0, -b / 2), (-a * .46, 0), (a * .46, 0), (0, b / 2)):
        for dy, luz in ((.9, .7), (-.7, 1.18)):
            partes.append(f'<ellipse cx="{cx:.1f}" cy="{cy - alto + dy:.1f}" rx="{a * .2:.1f}" ry="{b * .23:.1f}" fill="{tono(color, luz)}"/>')
    return "".join(partes)


def texto(x, y, contenido, color, tamano, grosor=500, espera=0.0):
    return (f'<text class="v" style="animation-delay:{espera:.2f}s" x="{x:.0f}" y="{y:.0f}" font-size="{tamano}" '
            f'font-weight="{grosor}" fill="{color}">{escape(str(contenido))}</text>')


def calendario(resumen, semanas, x0, y0, a):
    b = a / 2
    piezas, grupos = {}, []
    tope = max((d["contributionCount"] for s in semanas for d in s), default=0)
    pato = None
    for w, semana in enumerate(semanas):
        celdas = []
        for dia in semana:
            cantidad, d = dia["contributionCount"], dia["weekday"]
            bloques = math.ceil(MAXIMO * math.sqrt(cantidad / max(resumen["maximo"], 12))) if cantidad else 0
            clave = (dia["contributionLevel"], bloques)
            piezas.setdefault(clave, f"k{len(piezas)}")
            x, y = x0 + (w - d) * a, y0 + (w + d) * b
            celdas.append(f'<use href="#{piezas[clave]}" x="{x:.1f}" y="{y:.1f}"/>')
            if tope and cantidad == tope:
                pato = (x, y - bloques * LADRILLO)
        grupos.append(f'<g class="s" style="animation-delay:{w * .035:.2f}s"><g style="animation-delay:{4 + w * .06:.2f}s">{"".join(celdas)}</g></g>')
    dibujos = "".join(f'<g id="{i}">{columna(NIVELES[nivel], n, a, b)}</g>' for (nivel, n), i in piezas.items())
    salida = f"<defs>{dibujos}</defs>{''.join(grupos)}"
    if pato:
        salida += (f'<g class="v" style="animation-delay:2.4s"><g class="p"><g transform="translate({pato[0] - 24:.0f} {pato[1] - 42:.0f})" '
                   f'shape-rendering="crispEdges">{RECURSOS["pato"]}</g></g></g>')
    return salida


def cifras(r, x, y, ancho):
    dias = f'{r["racha"]} día' + ("" if r["racha"] == 1 else "s")
    datos = [(r["total"], "contribuciones"), (r["commits"], "commits públicos" if r["privadas"] else "commits"),
             (dias, "mejor racha"), (r["maximo"], "en el mejor día")]
    return "".join(texto(x + n % 2 * ancho, y + n // 2 * 62, v, BLANCO, 27, 700, .8 + n * .12)
                   + texto(x + n % 2 * ancho, y + 21 + n // 2 * 62, t, GRIS, 14, 400, .8 + n * .12)
                   for n, (v, t) in enumerate(datos))


def escala(x, y):
    salida = texto(x, y, "menos", GRIS, 13, 400, 1.2)
    for n, color in enumerate(NIVELES.values()):
        salida += f'<rect x="{x + 48 + n * 18}" y="{y - 11}" width="13" height="13" rx="2" fill="{color}"/>'
    return salida + texto(x + 144, y, "más", GRIS, 13, 400, 1.2)


def lenguajes(r, x, y, ancho):
    if not r["lenguajes"]:
        return ""
    mayor = max(p for _, _, p in r["lenguajes"])
    salida = texto(x, y, "Lenguajes", COBRE, 16, 700, 1.2)
    for n, (nombre, color, parte) in enumerate(r["lenguajes"]):
        fila, espera, largo = y + 24 + n * 21, 1.3 + n * .1, max(3, ancho * parte / mayor)
        corto = nombre.replace(" Notebook", "")
        corto = corto if len(corto) <= 12 else corto[:11] + "."
        salida += (f'<g class="v" style="animation-delay:{espera:.1f}s"><rect x="{x}" y="{fila - 10}" width="11" height="11" rx="2" fill="{color}"/>'
                   f'<rect x="{x + 128}" y="{fila - 9}" width="{largo:.0f}" height="9" rx="2" fill="{color}"/></g>')
        porcentaje = f"{parte * 100:.0f}%" if parte >= .01 else "<1%"
        salida += texto(x + 20, fila, corto, CREMA, 14, 500, espera) + texto(x + 136 + largo, fila, porcentaje, GRIS, 13, 400, espera)
    return salida


def tarjeta(ancho, alto, r, contenido):
    nombres = ", ".join(n for n, _, _ in r["lenguajes"])
    detalle = f'{r["total"]} contribuciones en el último año. Mejor racha: {r["racha"]} días. Lenguajes: {nombres}.'
    estilo = (
        f"@font-face{{font-family:J;src:url(data:font/woff2;base64,{RECURSOS['fuente']}) format('woff2');font-weight:100 800}}"
        "text{font-family:J,'JetBrains Mono',Consolas,Menlo,monospace}"
        ".v{animation:v .35s ease-out both}@keyframes v{from{opacity:0}}"
        ".s{animation:s .5s ease-out both}@keyframes s{from{opacity:0;transform:translateY(-34px)}}"
        ".s>g{animation:z 9s ease-in-out infinite}@keyframes z{0%,9%,100%{transform:none}4%{transform:translateY(-6px)}}"
        ".p{animation:p 1.5s ease-in-out infinite}@keyframes p{50%{transform:translateY(-5px)}}"
        "@media(prefers-reduced-motion:reduce){*{animation:none!important}}"
    )
    puntos = "".join(f'<circle cx="{26 + n * 20}" cy="24" r="6" fill="{c}"/>' for n, c in enumerate(("#c8844a", "#b48cf2", "#4fa3f7")))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} {alto}" width="{ancho}" height="{alto}" role="img" aria-labelledby="t d">'
        f'<title id="t">Contribuciones</title><desc id="d">{escape(detalle)}</desc><style>{estilo}</style>'
        f'<rect x=".75" y=".75" width="{ancho - 1.5}" height="{alto - 1.5}" rx="14" fill="#0f0f11" stroke="#3a3a42" stroke-width="1.5"/>'
        f'<path d="M1.5 46V15A13.5 13.5 0 0 1 15 1.5H{ancho - 15}A13.5 13.5 0 0 1 {ancho - 1.5} 15V46Z" fill="#17171a"/>'
        f'<path d="M1.5 46H{ancho - 1.5}" stroke="#2c2c32"/>{puntos}'
        f'<text x="96" y="30" font-size="16" fill="{GRIS}">contribuciones</text>{contenido}</svg>\n'
    )


def dibujar(r):
    computadora = tarjeta(840, 584, r, calendario(r, r["semanas"], 118, 156, 13.1)
                          + cifras(r, 474, 94, 176) + escala(474, 214) + lenguajes(r, 30, 418, 90))
    filas = len(r["lenguajes"])
    telefono = tarjeta(440, 618 + (filas * 21 + 30 if filas else 0), r, cifras(r, 28, 92, 210) + escala(28, 212)
                       + calendario(r, r["semanas"][-26:], 102, 340, 12.4)
                       + texto(28, 592, "Calendario: últimos 6 meses", GRIS, 14, 400, 1.2) + lenguajes(r, 28, 628, 190))
    return computadora, telefono


def main():
    usuario = os.environ["GITHUB_REPOSITORY_OWNER"]
    resumen = resumir(consultar(usuario, os.environ["TOKEN"]), usuario)
    SALIDA.mkdir(exist_ok=True)
    for nombre, imagen in zip(("contribuciones.svg", "contribuciones-telefono.svg"), dibujar(resumen)):
        (SALIDA / nombre).write_text(imagen, encoding="utf-8")
    print(f'Listo: {resumen["total"]} contribuciones y {len(resumen["lenguajes"])} grupos de lenguajes.')


if __name__ == "__main__":
    main()
