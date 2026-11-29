#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Atualização diária — Lenister Dashboard.
Executado pelo GitHub Actions às 06:00 BRT (09:00 UTC).
Lê credenciais de variáveis de ambiente (Secrets do GitHub).
Localmente usa os arquivos em C:\\Users\\DanielNS\\Lenister\\ por fallback.
"""
import os
import sys
import json
import subprocess
from datetime import datetime


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def setup_credentials():
    """Cria arquivos de credenciais a partir de env vars (GitHub Actions)."""

    # Google Service Account JSON
    google_creds = os.environ.get('GOOGLE_CREDENTIALS_JSON')
    if google_creds:
        with open('credenciais.json', 'w') as f:
            f.write(google_creds)
        log("✅ credenciais.json criado a partir de GOOGLE_CREDENTIALS_JSON")

    # ML Token — forçar renovação via refresh_token
    refresh_token = os.environ.get('ML_REFRESH_TOKEN')
    if refresh_token:
        token_data = {
            "refresh_token": refresh_token,
            "access_token": "",
            "saved_at": "2000-01-01T00:00:00",  # força renovação imediata
        }
        token_path = os.path.abspath('ml_token.json')
        with open(token_path, 'w') as f:
            json.dump(token_data, f, indent=2)
        # Garante que processos filhos encontrem o arquivo no diretório corrente
        os.environ['ML_TOKEN_FILE'] = token_path
        log(f"✅ ml_token.json criado com ML_REFRESH_TOKEN → {token_path}")

    # Validar credenciais Google
    if google_creds:
        try:
            parsed = json.loads(google_creds)
            campos = parsed.keys() if isinstance(parsed, dict) else []
            obrigatorios = {'client_email', 'token_uri', 'private_key'}
            faltando = obrigatorios - set(campos)
            if faltando:
                log(f"⚠️  GOOGLE_CREDENTIALS_JSON está malformado — faltam campos: {faltando}")
                log("   Certifique-se de colar o JSON bruto do credenciais.json SEM usar ConvertTo-Json")
            else:
                log(f"✅ GOOGLE_CREDENTIALS_JSON válido ({len(campos)} campos)")
        except json.JSONDecodeError as e:
            log(f"⚠️  GOOGLE_CREDENTIALS_JSON não é JSON válido: {e}")

    if not google_creds and not refresh_token:
        log("ℹ️  Nenhuma env var de credenciais — usando arquivos locais")


def run(script, extra_env=None):
    log(f"▶ {script}...")
    env = {**os.environ}
    if extra_env:
        env.update(extra_env)
    # coletar_desempenho.py tem 15 produtos × ~10s cada + overhead = ~180s,
    # folga confortável dentro do timeout de 600s
    timeout = 600 if script == 'coletar_desempenho.py' else 300
    try:
        r = subprocess.run(
            [sys.executable, script],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        log(f"❌ {script} TIMEOUT após {timeout}s")
        return False
    if r.returncode == 0:
        log(f"✅ {script} OK")
        if r.stdout:
            log(r.stdout[-500:])
        return True
    else:
        log(f"❌ {script} ERRO (código {r.returncode})")
        if r.stderr:
            log(r.stderr[-800:])
        if r.stdout:
            log(r.stdout[-300:])
        return False


if __name__ == '__main__':
    log("=" * 50)
    log("  Atualização Diária — Lenister Dashboard")
    log("=" * 50)

    setup_credentials()

    # Ordem obrigatória
    scripts = [
        'renovar_token.py',
        'coletar_ads_api.py',
        'coletar_vendas_api.py',
        'coletar_custos_api_v2_reports.py',
        # coletar_desempenho.py saiu desta rotina em 28/11/2026: a coleta de
        # desempenho roda fora do GitHub Actions. Nao recolocar sem desligar a outra.
        'coletar_promocoes.py',
    ]

    # Scripts Selenium precisam de CHROME_HEADLESS=1 no CI (GitHub Actions) —
    # sem chrome_profile local, dependem de ML_COOKIES_JSON pra autenticar.
    SCRIPTS_SELENIUM = {'coletar_promocoes.py'}

    # coletar_custos_api_v2_reports.py: o endpoint /reports/sales que ele usa
    # foi DESCONTINUADO pela API do Mercado Livre (confirmado ao vivo em
    # 17/09/2026, 404 "resource not found" -- nao e bug de parametro, e o
    # recurso nao existe mais). O script agora falha alto (antes reportava
    # sucesso falso, ver AJ-C2 no roadmap). Ate haver decisao de aposentar
    # este passo ou trocar a fonte de dado, tratado como nao-critico pelo
    # mesmo motivo dos scripts Selenium: falha conhecida, sem conserto local.
    SCRIPTS_CONHECIDOS_QUEBRADOS = {'coletar_custos_api_v2_reports.py'}
    SCRIPTS_NAO_CRITICOS = SCRIPTS_SELENIUM | SCRIPTS_CONHECIDOS_QUEBRADOS

    resultados = {}
    for s in scripts:
        extra = {'CHROME_HEADLESS': '1'} if s in SCRIPTS_SELENIUM else None
        resultados[s] = run(s, extra_env=extra)

    log("\n=== RESUMO ===")
    for s, ok in resultados.items():
        log(f"  {'✅' if ok else '❌'} {s}")

    falhas = [s for s, ok in resultados.items() if not ok]

    # Scripts nao-criticos nao derrubam o job -- mas continuam aparecendo com
    # ❌ no resumo acima, entao a falha fica visivel sem travar tudo.
    falhas_criticas = [f for f in falhas if f not in SCRIPTS_NAO_CRITICOS]

    if falhas:
        log(f"\n⚠️  {len(falhas)} script(s) com falha: {falhas}")
        if not falhas_criticas:
            log(f"   (apenas nao-criticos: {[f for f in falhas if f in SCRIPTS_NAO_CRITICOS]})")

    if falhas_criticas:
        log(f"\n❌ {len(falhas_criticas)} falha(s) crítica(s) — saindo com código 1")
        sys.exit(1)

    log("\n✅ Atualização concluída!")
