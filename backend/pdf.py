import io
import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, Image
from reportlab.lib.utils import ImageReader

PRIMARY = colors.HexColor("#1e3a5f")
GREY = colors.HexColor("#64748b")
st = ParagraphStyle("b", fontName="Helvetica", fontSize=8.5, leading=11)
st_small = ParagraphStyle("s", parent=st, fontSize=7.5, leading=9.5, textColor=GREY)
st_title = ParagraphStyle("t", parent=st, fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=PRIMARY)
st_bold = ParagraphStyle("bb", parent=st, fontName="Helvetica-Bold")

TRAT_TXT = {"exento": "Exento", "isp": "Inversión sujeto pasivo", "no_sujeto": "No sujeto"}


def eur(x) -> str:
    s = f"{float(x or 0):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def fecha(iso) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}" if iso else ""


def _p(t, s=st):
    return Paragraph(str(t or "").replace("\n", "<br/>"), s)


def build_pdf(doc: dict, empresa: dict, kind: str, logo: bytes | None = None, borrador: bool = False) -> bytes:
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=16 * mm,
                            title=f"{kind} {doc.get('numero') or 'borrador'}")
    cli = doc.get("cliente_snapshot") or doc.get("cliente") or {}
    story = []
    emp_txt = "<br/>".join(x for x in [f"<b>{empresa.get('nombre', '')}</b>", f"NIF: {empresa.get('nif', '')}",
                                        empresa.get("domicilio_fiscal") or empresa.get("direccion", ""),
                                        " ".join(filter(None, [empresa.get("cp"), empresa.get("poblacion"), empresa.get("provincia")])),
                                        " · ".join(filter(None, [empresa.get("telefono"), empresa.get("email")]))] if x)
    logo_cell = ""
    if logo:
        ir = ImageReader(io.BytesIO(logo))
        w, h = ir.getSize()
        logo_cell = Image(io.BytesIO(logo), width=38 * mm, height=38 * mm * h / w if w else 20 * mm)
    head = Table([[logo_cell, _p(emp_txt)]], colWidths=[48 * mm, 130 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
    story += [head, Spacer(1, 6 * mm)]

    if kind == "factura":
        titulo = "FACTURA RECTIFICATIVA" if doc.get("tipo_factura", "F1").startswith("R") else "FACTURA"
    else:
        titulo = "PRESUPUESTO"
    if borrador:
        titulo += " — BORRADOR (sin validez fiscal)"
    story.append(_p(titulo, st_title))
    meta = [["Número", doc.get("numero") or "—"], ["Fecha", fecha(doc.get("fecha"))]]
    if kind == "factura":
        if doc.get("fecha_operacion") and doc.get("fecha_operacion") != doc.get("fecha"):
            meta.append(["Fecha operación", fecha(doc["fecha_operacion"])])
        meta.append(["Vencimiento", fecha(doc.get("vencimiento"))])
        if doc.get("factura_rectificada_numero"):
            meta.append(["Rectifica a", f"{doc['factura_rectificada_numero']} ({fecha(doc.get('factura_rectificada_fecha'))})"])
            meta.append(["Tipo", f"{doc.get('tipo_factura')} · {'por sustitución' if doc.get('tipo_rectificativa') == 'S' else 'por diferencias'}"])
    else:
        meta.append(["Validez", f"{doc.get('validez_dias', 30)} días"])
    cli_txt = "<br/>".join(x for x in [f"<b>{cli.get('nombre', '')}</b>", f"NIF: {cli.get('nif', '')}" if cli.get("nif") else "",
                                        cli.get("direccion", ""), " ".join(filter(None, [cli.get("cp"), cli.get("poblacion"), cli.get("provincia")]))] if x)
    lug = doc.get("lugar_snapshot")
    if lug:
        cli_txt += f"<br/><font color='#64748b'>Lugar: {lug.get('nombre', '')} — {lug.get('direccion', '')}</font>"
    mt = Table([[Table([[_p(a, st_small), _p(b, st_bold)] for a, b in meta], colWidths=[28 * mm, 55 * mm]), _p("<font color='#64748b'>CLIENTE</font><br/>" + cli_txt)]],
               colWidths=[88 * mm, 90 * mm])
    mt.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOX", (1, 0), (1, 0), 0.5, colors.HexColor("#cbd5e1")),
                            ("LEFTPADDING", (1, 0), (1, 0), 8), ("TOPPADDING", (1, 0), (1, 0), 6), ("BOTTOMPADDING", (1, 0), (1, 0), 6)]))
    story += [Spacer(1, 3 * mm), mt, Spacer(1, 5 * mm)]
    if doc.get("titulo") or doc.get("descripcion"):
        story += [_p(f"<b>{doc.get('titulo', '')}</b>"), _p(doc.get("descripcion", "")), Spacer(1, 3 * mm)]

    rows = [["Concepto", "Cant.", "Precio", "Dto.", "IVA", "Importe"]]
    for ln in doc.get("lineas", []):
        iva = f"{ln['tipo_iva']:g}%" if ln.get("tratamiento_iva", "sujeto") == "sujeto" else TRAT_TXT.get(ln["tratamiento_iva"], "")
        rows.append([_p(ln.get("descripcion")), f"{ln['cantidad']:g} {ln.get('unidad') or ''}", eur(ln["precio"]),
                     f"{ln['descuento']:g}%" if ln.get("descuento") else "", _p(iva, st_small), eur(ln["importe"])])
    lt = Table(rows, colWidths=[78 * mm, 20 * mm, 22 * mm, 12 * mm, 22 * mm, 24 * mm], repeatRows=1)
    lt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaedf2")), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                            ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#e2e8f0"))]))
    story += [lt, Spacer(1, 4 * mm)]

    drows = [["Base imponible", "Tipo", "Cuota"]]
    menciones = []
    for d in doc.get("desglose_iva", []):
        t = d["tratamiento_iva"]
        drows.append([eur(d["base"]), f"{d['tipo_iva']:g}%" if t == "sujeto" else TRAT_TXT.get(t, t), eur(d["cuota"])])
        if t == "exento":
            menciones.append(f"Operación exenta de IVA: {d.get('causa_exencion') or 'indicar artículo de la Ley 37/1992'}.")
        elif t == "isp":
            menciones.append("Inversión del sujeto pasivo (art. 84.Uno.2º Ley 37/1992 del IVA).")
        elif t == "no_sujeto":
            menciones.append(f"Operación no sujeta a IVA. {d.get('causa_exencion') or ''}")
    dt = Table(drows, colWidths=[30 * mm, 26 * mm, 26 * mm])
    dt.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8), ("TEXTCOLOR", (0, 0), (-1, 0), GREY), ("ALIGN", (0, 0), (-1, -1), "RIGHT")]))
    tt = Table([["Base imponible", eur(doc.get("base_imponible"))], ["Cuota IVA", eur(doc.get("cuota_iva"))], ["TOTAL", eur(doc.get("total"))]],
               colWidths=[32 * mm, 32 * mm])
    tt.setStyle(TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold"), ("FONTSIZE", (0, 2), (-1, 2), 11),
                            ("LINEABOVE", (0, 2), (-1, 2), 1, PRIMARY), ("TEXTCOLOR", (0, 2), (-1, 2), PRIMARY)]))
    tot = Table([[dt, tt]], colWidths=[100 * mm, 78 * mm])
    tot.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
    story += [tot, Spacer(1, 4 * mm)]
    for m_ in menciones:
        story.append(_p(m_, st_small))
    if doc.get("motivo_rectificacion"):
        story.append(_p(f"Motivo de la rectificación: {doc['motivo_rectificacion']}", st_small))
    if kind == "factura":
        pago = " · ".join(filter(None, [doc.get("forma_pago"), f"IBAN {empresa['iban']}" if empresa.get("iban") else ""]))
        if pago:
            story.append(_p(f"Forma de pago: {pago}", st_small))
        if empresa.get("texto_pie_factura"):
            story.append(_p(empresa["texto_pie_factura"], st_small))
    else:
        for t in (doc.get("condiciones"), empresa.get("texto_presupuesto")):
            if t:
                story += [Spacer(1, 2 * mm), _p(t, st_small)]
    if doc.get("observaciones"):
        story += [Spacer(1, 2 * mm), _p(doc["observaciones"], st_small)]
    if kind == "factura" and doc.get("qr_url") and not borrador:
        img = qrcode.make(doc["qr_url"], box_size=4, border=1)
        b = io.BytesIO()
        img.save(b, format="PNG")
        b.seek(0)
        q = Table([[Image(b, width=30 * mm, height=30 * mm),
                    _p("<b>QR tributario:</b><br/>Factura verificable en la sede electrónica de la AEAT<br/><b>VERI*FACTU</b>", st)]],
                  colWidths=[34 * mm, 90 * mm])
        q.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story += [Spacer(1, 5 * mm), q]
    if empresa.get("registro_mercantil"):
        story += [Spacer(1, 3 * mm), _p(empresa["registro_mercantil"], st_small)]
    pdf.build(story)
    return buf.getvalue()
