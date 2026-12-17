#!/usr/bin/env python3
"""Renderiza o e-mail de pré-renovação (D-30) da Hamsa a partir de um JSON.

Uso:
  python3 -I render_email.py dados.json --out email.html --base-url https://.../assets
  python3 -I render_email.py dados.json --out email.html --preview     # imagens locais, só para ver

Regras de ouro (não negociáveis):
  * Campo ausente/nulo => a bolinha correspondente é OMITIDA. Nunca se inventa valor.
  * A seção de retrospectiva só aparece se retro.apresentado > 0.
  * Sem --base-url público e sem --preview => erro (e-mail com imagem quebrada não sai).
  * Nenhum dado clínico: só valores agregados.
Saída em stdout: JSON com versao, assunto, bolinhas omitidas e avisos.
"""
import argparse
import html
import json
import pathlib
import sys

ASSETS = pathlib.Path(__file__).resolve().parent.parent / "assets"


def esc(v):
    return html.escape(str(v), quote=True)


def vazio(v):
    return v is None or (isinstance(v, str) and not v.strip())


def lista_hospitais(nomes):
    nomes = [n for n in (nomes or []) if not vazio(n)]
    if not nomes:
        return None
    return " ou ".join(f"no {n}" for n in nomes)


def money(v):
    """Aceita número ou string já formatada. Número vira 'US$ 1.234'."""
    if isinstance(v, (int, float)):
        return "US$ " + f"{v:,.0f}".replace(",", ".")
    return str(v)


def construir_bolinhas_plano(d, avisos, omitidos):
    b = []

    def add(chave, icone, valor, legenda):
        b.append((icone, valor, legenda))

    def omit(chave, motivo):
        omitidos.append(chave)
        avisos.append(f"bolinha '{chave}' omitida: {motivo}")

    if not vazio(d.get("data_vencimento")):
        leg = "vencimento do seu plano"
        if not vazio(d.get("seguradora")):
            leg += f" {d['seguradora']}"
        leg += f". Faltam {d['dias']} dias." if not vazio(d.get("dias")) else "."
        add("vencimento", "calendario", d["data_vencimento"], leg)
    else:
        omit("vencimento", "data_vencimento ausente")

    if not vazio(d.get("qtd_pessoas")):
        n = d["qtd_pessoas"]
        add("pessoas", "pessoas", n, "pessoa protegida no seu plano." if str(n) == "1" else "pessoas protegidas no seu plano.")
    else:
        omit("pessoas", "qtd_pessoas ausente")

    if not vazio(d.get("limite_anual")):
        add("limite", "escudo", money(d["limite_anual"]), "de limite anual de cobertura.")
    else:
        omit("limite", "limite_anual ausente")

    if not vazio(d.get("franquia")):
        leg = "de franquia."
        hosp = lista_hospitais(d.get("franquia_isenta_hospitais"))
        if hosp:
            leg += f" Isenta se o atendimento for {hosp}."
        add("franquia", "franquia", money(d["franquia"]), leg)
    else:
        omit("franquia", "franquia ausente")

    if not vazio(d.get("prazo_preautorizacao")):
        add("preautorizacao", "preautorizacao", d["prazo_preautorizacao"],
            "de antecedência para pedir pré-autorização de consulta ou exame planejado.")
    else:
        omit("preautorizacao", "prazo_preautorizacao ausente (regra da seguradora não verificada)")

    if not vazio(d.get("prazo_reembolso")):
        add("reembolso", "reembolso", d["prazo_reembolso"],
            "para enviar seu pedido de reembolso, com nota e relatório médico.")
    else:
        omit("reembolso", "prazo_reembolso ausente (regra da seguradora não verificada)")

    if not vazio(d.get("telemedicina")):
        add("telemedicina", "telemedicina", d["telemedicina"], "telemedicina para dúvidas sem urgência.")
    else:
        omit("telemedicina", "telemedicina ausente (regra da seguradora não verificada)")

    if not vazio(d.get("telefone_emergencia")):
        add("emergencia", "emergencia", d["telefone_emergencia"],
            "emergência 24h. Vá direto ao hospital e depois nos avise.")
    else:
        omit("emergencia", "telefone_emergencia ausente")
    return b


def construir_bolinhas_retro(retro, avisos, omitidos):
    b = []
    pedidos = retro.get("qtd_pedidos")
    leg = "em reembolsos apresentados no seu ano de apólice"
    if not vazio(pedidos):
        leg += f", em {pedidos} pedido" + ("" if str(pedidos) == "1" else "s")
    b.append(("apresentado", money(retro["apresentado"]), leg + "."))

    if not vazio(retro.get("devolvido")):
        leg = "já devolvidos para você."
        if not vazio(retro.get("pct_devolvido")):
            leg = f"já devolvidos para você. {retro['pct_devolvido']}% do que foi apresentado."
        b.append(("devolvido", money(retro["devolvido"]), leg))
    else:
        omitidos.append("retro_devolvido")
        avisos.append("bolinha 'devolvido' omitida: retro.devolvido ausente")

    em_analise = retro.get("em_analise")
    if not vazio(em_analise) and em_analise not in (0, "0"):
        b.append(("analise", money(em_analise), "ainda em análise na seguradora. Acompanhamos por você."))

    at = retro.get("atendimentos")
    if not vazio(at) and at not in (0, "0"):
        b.append(("utilizacao", f"{at} atendimento" + ("" if str(at) == "1" else "s"),
                  "usando o seu plano neste ano de apólice, entre consultas e exames."))
    return b


def celula(base, icone, valor, legenda, colspan=1):
    cs = f' colspan="{colspan}"' if colspan > 1 else ""
    w = "100%" if colspan > 1 else "50%"
    return f'''<td width="{w}"{cs} valign="top" align="center" style="padding:18px 8px;">
<img src="{esc(base)}/icones/{esc(icone)}.png" width="200" height="180" alt="" style="display:block;border:0;margin:0 auto 4px;">
<div style="font-size:19px;font-weight:bold;color:#0b1424;line-height:1.2;">{esc(valor)}</div>
<div style="font-size:12.5px;line-height:1.45;color:#6b7a93;padding-top:5px;max-width:210px;">{esc(legenda)}</div>
<div style="width:30px;height:2px;background:#d4b16d;margin:12px auto 0;font-size:0;line-height:0;">&nbsp;</div></td>'''


def tabela(base, bolinhas):
    linhas = []
    i = 0
    while i < len(bolinhas):
        if i + 1 < len(bolinhas):
            linhas.append("<tr>" + celula(base, *bolinhas[i]) + celula(base, *bolinhas[i + 1]) + "</tr>")
            i += 2
        else:  # ímpar: a última fica centralizada
            linhas.append("<tr>" + celula(base, *bolinhas[i], colspan=2) + "</tr>")
            i += 1
    return '<table role="presentation" width="100%" cellpadding="0" cellspacing="0">' + "".join(linhas) + "</table>"


def titulo(h, sub):
    return f'''<tr><td align="center" style="padding:26px 28px 6px;">
<div style="font-size:19px;font-weight:bold;color:#0b1424;">{esc(h)}</div>
<div style="width:48px;height:2px;background:#d4b16d;margin:12px auto;font-size:0;line-height:0;">&nbsp;</div>
<div style="font-size:13px;color:#6b7a93;">{esc(sub)}</div></td></tr>'''


def render(d, base, aviso_exemplo):
    avisos, omitidos = [], []
    plano = construir_bolinhas_plano(d, avisos, omitidos)
    if len(plano) < 4:
        raise SystemExit("ERRO: menos de 4 bolinhas do plano com dado confiável. Não gerar e-mail; revisar dados.")

    retro = d.get("retro")
    com_retro = bool(retro) and not vazio(retro.get("apresentado")) and retro["apresentado"] not in (0, "0")
    retro_html = ""
    if com_retro:
        rb = construir_bolinhas_retro(retro, avisos, omitidos)
        periodo = ""
        if not vazio(d.get("inicio_apolice")) and not vazio(d.get("data_vencimento")):
            periodo = f"De {d['inicio_apolice']} a {d['data_vencimento']}. "
        retro_html = titulo("Seu ano de apólice em retrospectiva",
                            periodo + "Como você usou o plano e como andam os seus reembolsos.")
        retro_html += f'<tr><td style="padding:14px 18px 8px;">{tabela(base, [(a, b, c) for a, b, c in rb])}</td></tr>'

    tag = ""
    if aviso_exemplo:
        tag = '<tr><td align="center" style="background:#fff3cd;color:#7a5b00;font-size:12px;padding:6px;">PRÉVIA — não enviar</td></tr>'

    dias = d.get("dias")
    sub_hero = f"Faltam {dias} dias para a renovação do seu plano" if not vazio(dias) else "A renovação do seu plano está chegando"
    nome = d.get("nome") or ""
    saudacao = f'Olá, <span style="color:#d4b16d;">{esc(nome)}</span>' if nome else "Olá"

    doc = f'''<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Seu plano, antes da renovação</title></head>
<body style="margin:0;padding:0;background:#e9edf3;font-family:Helvetica,Arial,sans-serif;color:#1f2f4a;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#e9edf3;"><tr><td align="center" style="padding:24px 0;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:600px;max-width:100%;background:#ffffff;">
{tag}
<tr><td align="center" style="background:#0b1424;padding:28px 24px 32px;">
<img src="{esc(base)}/logo-horizontal-oficial.png" width="150" alt="Hamsa" style="display:block;border:0;margin:0 auto;">
<div style="color:#ffffff;font-size:26px;padding-top:18px;">{saudacao}</div>
<div style="color:#9fb0c8;font-size:14px;padding-top:6px;">{esc(sub_hero)}</div>
<div style="width:48px;height:2px;background:#d4b16d;margin:14px auto 0;font-size:0;line-height:0;">&nbsp;</div></td></tr>
{titulo("O que você precisa saber do seu plano", "Salve este e-mail. Vai servir quando você precisar.")}
<tr><td style="padding:14px 18px 8px;">{tabela(base, plano)}</td></tr>
{retro_html}
<tr><td align="center" style="background:#0b1424;padding:30px 28px;">
<div style="font-size:20px;color:#d4b16d;padding-bottom:8px;">Quer viajar tranquilo?</div>
<div style="font-size:14px;line-height:1.55;color:#cdd6e4;">Deixe tudo já resolvido antes de embarcar.</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:20px;"><tr><td width="4" style="background:#d4b16d;font-size:0;">&nbsp;</td>
<td align="center" style="background:#ffffff;padding:20px;">
<div style="font-size:17px;color:#0b1424;padding-bottom:6px;">Quer adiantar a sua renovação?</div>
<div style="font-size:13px;line-height:1.5;color:#4b5b75;">É só falar. Se mudou de endereço, entrou alguém na família ou trocou de cartão, aproveite para nos avisar.</div>
<a href="{esc(d.get('link_cta') or 'mailto:concierge@chamsa.com.br?subject=Quero%20adiantar%20minha%20renova%C3%A7%C3%A3o')}" style="display:inline-block;background:#d4b16d;color:#0b1424;text-decoration:none;font-weight:bold;font-size:14px;padding:12px 24px;border-radius:6px;margin-top:14px;">Adiantar minha renovação</a></td></tr></table></td></tr>
<tr><td align="center" style="background:#06101d;color:#7d8ca6;font-size:11px;line-height:1.6;padding:18px;">Hamsa Group · Seguros de saúde internacional<br>Você recebe este e-mail por ser cliente Hamsa. Para não receber mais, responda “sair”.</td></tr>
</table></td></tr></table></body></html>'''

    versao = "com_reembolso" if com_retro else "sem_reembolso"
    assunto = (f"Sua apólice renova em {dias} dias: seu ano em resumo" if com_retro
               else f"Sua apólice renova em {dias} dias: tudo o que você precisa saber") if not vazio(dias) else "Sua apólice está para renovar"
    return doc, {"versao": versao, "assunto": assunto, "bolinhas_plano": len(plano),
                 "omitidas": omitidos, "avisos": avisos}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dados")
    ap.add_argument("--out", required=True)
    ap.add_argument("--base-url", default=None, help="URL pública da pasta assets (sem barra final)")
    ap.add_argument("--preview", action="store_true", help="usa imagens locais; HTML NÃO pode ser enviado")
    a = ap.parse_args()

    d = json.loads(pathlib.Path(a.dados).read_text(encoding="utf-8"))
    if a.preview:
        base = ASSETS.as_uri()
    elif a.base_url:
        if not a.base_url.startswith("https://"):
            sys.exit("ERRO: --base-url precisa ser https://")
        base = a.base_url.rstrip("/")
    else:
        sys.exit("ERRO: informe --base-url público (https) ou use --preview. Imagens relativas quebram no Gmail.")

    doc, meta = render(d, base, aviso_exemplo=a.preview)
    pathlib.Path(a.out).write_text(doc, encoding="utf-8")
    meta["preview"] = a.preview
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
