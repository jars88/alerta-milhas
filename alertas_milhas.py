import os
import csv
import re
from html import unescape
from datetime import datetime, timezone, timedelta, time
import requests
import feedparser

# Configurações do Telegram
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# Portais agregadores de promoções
FEEDS = [
    "https://www.melhorescartoes.com.br/feed",
    "https://passageirodeprimeira.com/feed/",
    "https://pontospravoar.com/feed/"
]

# 1. Termos de Transferência Bonificada e Multiplicadores
TERMOS_TRANSFERENCIA = [
    "transferência", "transfira", "transferir", "bônus", "% de bônus",
    "bonificada", "bonificação", "bonificados", "pontos bônus", "milhas bônus",
    "conversão bonificada", "converta", "pontos extras", "milhas extras",
    "multiplicador", "dobro de milhas", "dobro de pontos", "em dobro"
]

# 2. Termos de Compras no Varejo (Pontos por R$)
TERMOS_COMPRA_VAREJO = [
    "pontos por real", "pontos por r$", "pontos/r$", "compre e ganhe",
    "compre e pontue", "acumule pontos", "pts por real", "pts/real",
    "pontos a cada real", "pts a cada real", "milhas por real", "milhas por r$"
]

# 3. Termos de Compra de Pontos / Milhas com Desconto
TERMOS_COMPRA_PONTOS_DESCONTO = [
    "compra de pontos", "comprar pontos", "compre pontos", "venda de pontos",
    "desconto na compra de pontos", "pontos com desconto", "milhas com desconto",
    "desconto em pontos", "desconto nos pontos", "pacote de pontos",
    "milheiro", "pontos mais baratos", "desconto especial", "off"
]

# 4. Termos Estratégicos de Clubes de Pontos e Assinaturas Rentáveis
TERMOS_CLUBES_PONTOS = [
    "clube livelo", "clube smiles", "clube azul", "clube c6", "club tap",
    "clube tap", "assine o clube", "assinatura do clube", "bônus no clube",
    "upgrade de clube", "milhas no clube", "pontos no clube",
    "adesão ao clube", "promoção do clube", "assinatura de clube"
]

# 5. Sinais de bônus imediato ou prazo mais curto em clubes
TERMOS_CLUBE_BONUS_RAPIDO = [
    "na hora", "imediato", "imediata", "imediatamente", "na adesão",
    "ao assinar", "adesão", "6 meses", "até 6 meses", "prazo curto",
    "parcelas menores", "bônus extra", "milhas bônus"
]

# 6. Outras ações fáceis e gratuitas relevantes
TERMOS_MILHAS_FACEIS = [
    "cadastre-se", "cadastro", "inscreva-se", "registro",
    "grátis", "gratuito", "sem custo", "sem gastar", "sem compra",
    "ganhe pontos", "ganhe milhas", "receba pontos", "receba milhas",
    "bônus de cadastro", "pontos de boas-vindas", "milhas de boas-vindas",
    "missão", "desafio", "campanha", "ative a oferta", "ative a promoção",
    "baixe o aplicativo", "instale o aplicativo", "faça login", "primeiro acesso",
    "pesquisa", "responda", "questionário", "confirme seus dados"
]

# Termos que devem ser ignorados para evitar ruído
TERMOS_BLOQUEADOS = [
    "streaming", "revista", "jornal", "vinho", "café", "pet", "curso",
    "academia", "seguro", "consórcio", "cartão de crédito sem anuidade"
]

# Mapeamento de Programas e Ícones Visuais
PROGRAMAS = {
    "latam": ("🔴 LATAM PASS", ["latam", "latam pass"]),
    "smiles": ("🟠 SMILES", ["smiles", "gol"]),
    "azul": ("🔵 AZUL FIDELIDADE", ["azul", "tudoazul", "azul fidelidade"]),
    "livelo": ("🩷 LIVELO", ["livelo"]),
    "atomos": ("⚫ C6 ÁTOMOS", ["átomos", "atomos", "c6 bank", "c6"]),
    "esfera": ("🟢 ESFERA", ["esfera", "santander"]),
    "tap": ("⚪ TAP MILES&GO", ["tap miles", "miles&go", "tap"]),
    "accor": ("🏨 ALL ACCOR", ["all accor", "accor"])
}

BANCOS_ALCANCAVEIS_C6 = ["livelo", "átomos", "atomos", "c6", "smiles", "gol", "azul", "tudoazul"]
SINONIMOS_TAP = ["tap miles", "miles&go", "tap"]
SINONIMOS_C6 = ["átomos", "atomos", "c6 bank", "c6"]

ARQUIVO_HISTORICO_TXT = "enviados.txt"
ARQUIVO_HISTORICO_CSV = "historico_alertas.csv"


def obter_horario_brasilia():
    fuso_brasilia = timezone(timedelta(hours=-3))
    return datetime.now(fuso_brasilia)


def carregar_enviados():
    if not os.path.exists(ARQUIVO_HISTORICO_TXT):
        return set()
    with open(ARQUIVO_HISTORICO_TXT, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())


def salvar_enviado(link):
    with open(ARQUIVO_HISTORICO_TXT, "a", encoding="utf-8") as f:
        f.write(f"{link}\n")


def registrar_historico_csv(data_hora, categoria, programas, detalhe, titulo, link):
    arquivo_novo = not os.path.exists(ARQUIVO_HISTORICO_CSV)

    with open(ARQUIVO_HISTORICO_CSV, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        if arquivo_novo:
            writer.writerow(["Data", "Hora", "Categoria", "Programas", "Detalhe_Extraido", "Titulo", "Link"])

        writer.writerow([
            data_hora.strftime("%d/%m/%Y"),
            data_hora.strftime("%H:%M:%S"),
            categoria,
            programas,
            detalhe,
            titulo,
            link
        ])


def limpar_html(texto):
    if not texto:
        return ""
    sem_tags = re.sub(r"<[^>]+>", " ", texto)
    texto_limpo = unescape(sem_tags)
    return re.sub(r"\s+", " ", texto_limpo).strip()


def identificar_programas(texto):
    texto_lower = texto.lower()
    tags = []
    for _, (tag_nome, sinonimos) in PROGRAMAS.items():
        if any(s in texto_lower for s in sinonimos):
            tags.append(tag_nome)
    return " | ".join(tags) if tags else "🌐 PROGRAMAS / PARCEIROS"


def extrair_percentuais_bonus(texto_lower):
    padroes = [
        r"(\d{1,3}(?:[.,]\d+)?)\s*%\s*(?:de\s+)?(?:bônus|bonus|extra|extras|desconto|off)?",
        r"(?:bônus|bonus|transferência|transfira|bonificação|desconto)[^\n.]{0,50}?(\d{1,3}(?:[.,]\d+)?)\s*%"
    ]
    valores = []
    for padrao in padroes:
        for m in re.finditer(padrao, texto_lower, re.IGNORECASE):
            try:
                val = float(m.group(1).replace(",", "."))
                if 0 < val <= 300:
                    valores.append(val)
            except ValueError:
                pass
    return valores


def tem_multiplicador_ou_bonus(texto_lower):
    if extrair_percentuais_bonus(texto_lower):
        return True
    sinais = [
        "bônus", "bonus", "bonificação", "bonificada", "bonificados",
        "dobro de milhas", "dobro de pontos", "em dobro", "multiplicador",
        "milhas extras", "pontos extras"
    ]
    return any(s in texto_lower for s in sinais)


def eh_bonus_tap_qualquer(texto_lower, tem_transf):
    tem_tap = any(t in texto_lower for t in SINONIMOS_TAP)
    if not tem_tap:
        return False

    # Aceita qualquer bônus/multiplicador na TAP ou transferência envolvendo TAP
    return tem_multiplicador_ou_bonus(texto_lower) or tem_transf


def eh_rota_remanejamento_util(texto_lower, tem_transf, tem_compra_pontos):
    alcancavel_pelo_c6 = any(b in texto_lower for b in BANCOS_ALCANCAVEIS_C6)
    if not alcancavel_pelo_c6:
        return False

    return (tem_transf and tem_multiplicador_ou_bonus(texto_lower)) or (
        tem_compra_pontos and any(b in texto_lower for b in ["livelo", "átomos", "atomos", "c6 bank", "c6"])
    )


def eh_clube_bonus_rapido(texto_lower):
    menciona_clube = any(cl in texto_lower for cl in TERMOS_CLUBES_PONTOS) or (
        "clube" in texto_lower and any(p in texto_lower for p in ["milhas", "pontos", "assine", "assinatura"])
    )
    if not menciona_clube:
        return False

    return any(sinal in texto_lower for sinal in TERMOS_CLUBE_BONUS_RAPIDO)


def classificar_e_validar(titulo, resumo=""):
    texto_completo = f"{titulo} {resumo}".strip()
    texto_lower = texto_completo.lower()

    if any(bloco in texto_lower for bloco in TERMOS_BLOQUEADOS):
        return None

    tem_transf = any(t in texto_lower for t in TERMOS_TRANSFERENCIA)
    tem_varejo = any(c in texto_lower for c in TERMOS_COMPRA_VAREJO)
    tem_compra_pontos = any(p in texto_lower for p in TERMOS_COMPRA_PONTOS_DESCONTO)
    tem_clube = any(cl in texto_lower for cl in TERMOS_CLUBES_PONTOS)
    tem_facil = any(f in texto_lower for f in TERMOS_MILHAS_FACEIS)
    is_meu_banco = any(b in texto_lower for b in ["livelo", "átomos", "atomos", "c6 bank", "c6"])
    tem_c6 = any(b in texto_lower for b in SINONIMOS_C6)

    # 1. Qualquer bônus ou transferência na TAP (com destaque se citar C6/Átomos)
    if eh_bonus_tap_qualquer(texto_lower, tem_transf):
        if tem_c6:
            return "🎯 ALVO C6 → TAP MILES&GO (QUALQUER BÔNUS)"
        return "🎯 ALVO TAP MILES&GO (QUALQUER BÔNUS)"

    # 2. Compra de pontos com desconto em C6 / Livelo
    if tem_compra_pontos and is_meu_banco:
        return "💳 COMPRA DE PONTOS COM DESCONTO (C6 / LIVELO)"

    # 3. Clube com bônus imediato ou prazo mais curto
    if eh_clube_bonus_rapido(texto_lower):
        return "⚡ CLUBE COM BÔNUS IMEDIATO / PRAZO CURTO"

    # 4. Remanejamento / bônus em programas alcançáveis via C6
    if eh_rota_remanejamento_util(texto_lower, tem_transf, tem_compra_pontos):
        return "🔀 REMANEJAMENTO / BÔNUS VIA C6 & PARCEIROS"

    # 5. Clube de Pontos e Assinaturas Estratégicas
    if tem_clube:
        return "🧩 CLUBE DE PONTOS & ASSINATURA ESTRATÉGICA"

    # 6. Transferência Bonificada geral
    if tem_transf and not tem_varejo:
        return "🔄 TRANSFERÊNCIA BONIFICADA"

    # 7. Compra Bonificada no Varejo (Restrita a Livelo / C6 Átomos)
    if tem_varejo and not tem_transf:
        if is_meu_banco:
            return "🛍️ COMPRA BONIFICADA (PONTOS POR REAL)"
        return None

    # 8. Ações Gratuitas e Milhas Fáceis
    if tem_facil and not tem_varejo:
        return "🎁 MILHAS FÁCEIS & BÔNUS GRATUITOS"

    return None


def extrair_detalhe(texto):
    texto_lower = texto.lower()

    pcts_bonus = extrair_percentuais_bonus(texto_lower)
    if pcts_bonus:
        maior_pct = max(pcts_bonus)
        formatado = str(int(maior_pct)) if maior_pct.is_integer() else str(maior_pct)
        return f"Até {formatado}% (bônus / multiplicador)"

    if "dobro" in texto_lower or "em dobro" in texto_lower:
        return "Em dobro / 2x (multiplicador)"

    match_mult = re.search(r"\b(\d+(?:[.,]\d+)?)\s*x\b", texto_lower)
    if match_mult:
        return f"Multiplicador {match_mult.group(1)}x"

    if eh_clube_bonus_rapido(texto_lower):
        match_milhas = re.search(r"(\d{1,3}(?:[.,]\d{3})*)\s*(?:mil\s+)?(?:milhas|pontos)", texto, re.IGNORECASE)
        if match_milhas:
            return f"Clube / Bônus rápido: {match_milhas.group(0)}"
        return "Clube com bônus imediato / prazo curto"

    match_pts = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:pontos|pts)", texto, re.IGNORECASE)
    if match_pts:
        return f"{match_pts.group(1)} pontos / referência"

    return "Oportunidade Estratégica"


def enviar_telegram(titulo, link, categoria, programas, detalhe):
    mensagem = (
        f"<b>{categoria}</b>\n"
        f"🏷️ <i>{programas}</i>\n"
        f"🎁 <b>Detalhe:</b> {detalhe}\n\n"
        f"📌 <b>{titulo}</b>\n\n"
        f"🔗 <a href='{link}'>Clique aqui para conferir os detalhes</a>"
    )

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": mensagem,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"Erro ao disparar mensagem no Telegram: {e}")


def executar():
    agora = obter_horario_brasilia()
    hora_minuto_atual = agora.time()

    inicio_silencio = time(23, 59, 0)
    fim_silencio = time(5, 59, 59)

    if hora_minuto_atual >= inicio_silencio or hora_minuto_atual <= fim_silencio:
        print(f"Modo noturno ativo ({agora.strftime('%H:%M')}). Alertas silenciados.")
        return

    enviados = carregar_enviados()
    novos_enviados = 0

    for url_feed in FEEDS:
        try:
            feed = feedparser.parse(url_feed)
            for entry in feed.entries[:15]:
                titulo = entry.get("title", "").strip()
                link = entry.get("link", "").strip()
                resumo = limpar_html(entry.get("summary", "") or entry.get("description", ""))

                if link and link not in enviados:
                    texto_analise = f"{titulo} {resumo}".strip()
                    categoria = classificar_e_validar(titulo, resumo)

                    if categoria:
                        programas = identificar_programas(texto_analise)
                        detalhe = extrair_detalhe(texto_analise)

                        enviar_telegram(titulo, link, categoria, programas, detalhe)
                        salvar_enviado(link)
                        registrar_historico_csv(agora, categoria, programas, detalhe, titulo, link)

                        enviados.add(link)
                        novos_enviados += 1
        except Exception as e:
            print(f"Erro ao processar feed {url_feed}: {e}")

    print(f"Execução concluída. {novos_enviados} novos alertas processados.")


if __name__ == "__main__":
    executar()