# Gerador de Placas com QR Code (CSV)

Aplicacao web em Flask para gerar placas estilizadas em lote a partir de um CSV.
Cada placa final e um PNG 300 DPI com:

- arte de fundo renderizada do PDF oficial do cliente
- QR code centralizado no quadro da placa
- titulo dinamico (coluna `nome`) em caixa alta com ajuste automatico

## Funcionalidades
- Upload de CSV com colunas `nome` e `link`
- Geracao de placas em PNG (300 DPI)
- Visualizacao e download individual
- Download de todas as placas em ZIP
- Exclusao individual ou total
- Linhas invalidas no CSV sao ignoradas e reportadas no retorno da API
- Valores numericos no `nome` viram `CAMAROTE XX` automaticamente

## Requisitos
- Python 3.8 a 3.12 (recomendado para compatibilidade com `pypdfium2`)
- Dependencias de `requirements.txt` (inclui `pypdfium2`)

## Como rodar (Windows)
```bash
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Abra no navegador: `http://127.0.0.1:5000`

## Como rodar (Linux/macOS)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

## Formato do CSV
O arquivo deve conter as colunas `nome` e `link`.

Exemplo:
```csv
nome,link
Camarote 01,https://exemplo.com/atendimento-01
Camarote Premium,https://exemplo.com/atendimento-premium
```

Arquivo de exemplo: `exemplo.csv`.

## Estrutura de layout
- Configuracao: `config/layout.concierge_vip.json`
- PDF oficial da arte: `wetransfer_placa-concierge-vip_2026-02-20_1830/CONCIERGE VIP_placa 10x14_QR Code.pdf`
- Template PNG de apoio (opcional): `assets/templates/placa_concierge_vip_base_300dpi.png`
- Fontes: `assets/fonts/GOTHIC.TTF` e `assets/fonts/GOTHICB.TTF`

Para ajustar posicao/tamanho do QR ou titulo, altere apenas o JSON de configuracao.

## Regenerar template base
Quando o PDF de origem mudar, renderize novamente o PNG base:

```bash
python scripts/build_base_template.py
```

## Pastas geradas
- `uploads/`: CSV enviado (removido ao final do processamento)
- `output/`: placas PNG geradas
