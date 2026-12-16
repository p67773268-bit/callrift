# Callrift em português

[English](../README.md) · [Como o algoritmo funciona](algorithm.md) · [GitHub Actions](actions.md)

**Quais chamadas podem quebrar na próxima versão de uma biblioteca Python?** O Callrift compara duas versões, monta uma chamada pequena que antes era aceita e localiza as linhas afetadas em projetos que usam a biblioteca.

O programa lê arquivos `.py`, pastas de código-fonte e pacotes `.whl`. A análise funciona localmente, sem instalar nem importar as bibliotecas examinadas.

## Teste rápido

Você pode [baixar o pacote da versão mais recente](https://github.com/p67773268-bit/callrift/releases/latest) ou clonar o repositório para experimentar os exemplos. Use um ambiente virtual com Python 3.11 ou mais recente.

```sh
git clone https://github.com/p67773268-bit/callrift.git
cd callrift
python -m pip install .
callrift examples/before examples/after --consumer examples/consumer --format html --output relatorio.html --fail-on never
```

Abra `relatorio.html` no navegador. No exemplo, o programa identifica três mudanças.

- `dispatch` deixou de aceitar `express`. A chamada em `checkout.py:6` passa a falhar.
- `route` trocou a ordem dos parâmetros. O Python ainda aceita a chamada em `checkout.py:7`, mas a origem e o destino se invertem.
- `track` foi removida. O programa não localizou usos dela no código analisado.

## Caso real

O HTTPX 0.28.0 removeu o argumento `app` de `Client`. Ao comparar o HTTPX 0.27.2 com o 0.28.0, o Callrift identificou a chamada em `starlette/testclient.py:429` na versão 0.36.3 do Starlette. Na versão 0.37.2, a mesma incompatibilidade deixou de aparecer.

```sh
python scripts/reproduce.py
python scripts/reproduce.py --offline
```

A primeira execução baixa quatro arquivos públicos do PyPI e confere seus hashes SHA-256. A segunda reutiliza os arquivos salvos. Consulte os [resultados e as limitações](httpx-starlette.md).

## Uso em revisão de código

Passe primeiro a versão antiga e depois a candidata. Use pastas com a mesma raiz de importação, por exemplo duas pastas `src/`. A opção `--consumer` recebe o projeto que depende da biblioteca.

| Opção | Como interpretar |
| --- | --- |
| `--fail-on breaking` | Interrompe a verificação em caso de incompatibilidade. É o padrão |
| `--fail-on review` | Inclui os casos que exigem revisão humana |
| `--fail-on affected` | Considera somente mudanças com chamadas localizadas no consumidor |
| `--fail-on never` | Gera o relatório sem bloquear por causa dos achados |
| `--format` | Escolha `text`, `json`, `markdown` ou `html` |
| `--scope 'pacote.Client*'` | Restringe a análise aos nomes que correspondem ao padrão |

O código de saída é `0` quando a política passa, `1` quando há um achado que bloqueia a verificação e `2` em caso de erro de uso ou leitura.

A análise é estática. Chamadas dinâmicas, valores padrão, código nativo, decoradores e herança complexa exigem testes adicionais. A ausência de alertas não garante compatibilidade completa.

Aceitamos [relatos e contribuições](../CONTRIBUTING.md) em português ou inglês. Licença [MIT](../LICENSE).
