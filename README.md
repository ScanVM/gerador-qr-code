# Gerador de QR Code (CSV)

Aplicacao web simples em Flask para gerar QR codes em lote a partir de um arquivo CSV.

## Funcionalidades
- Upload de CSV com colunas `nome` e `link`
- Geracao de QR codes em PNG
- Visualizacao e download individual
- Download de todos os QR codes em um ZIP
- Exclusao individual ou total

## Requisitos
- Python 3.8+

## Como rodar (Windows)
```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Abra no navegador: `http://127.0.0.1:5000`

## Como rodar (Linux/macOS)
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

## Formato do CSV
O arquivo deve conter as colunas `nome` e `link`.

Exemplo:
```
nome,link
Empresa A,https://exemplo.com
Empresa B,https://exemplo.org
```

Arquivo de exemplo: `exemplo.csv`.

## Pastas geradas
- `uploads/`: CSV enviado (removido ao final do processamento)
- `output/`: imagens PNG geradas
