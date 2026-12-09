# Administração de Condomínio (Windows)

Requisitos: Python 3.10+ (Tkinter já vem no Windows).

    pip install -r requirements.txt      # reportlab (boletos PDF) e openpyxl (Excel)
    python main.py                       # abre o app
    python -m unittest discover -s tests # testa a lógica, sem interface
    build.bat                            # gera dist\Condominio.exe (pip install pyinstaller)

## Arquitetura
- core/calculos.py       rateio, multa/juros, moeda (funções puras)
- core/seguranca.py      hash de senha (PBKDF2-SHA256 + sal), perfis e permissões
- core/autenticacao.py   usuários, login com bloqueio, auditoria
- core/dashboard.py      indicadores do painel
- core/validacao.py      CPF
- core/database.py       SQLite (centavos; migra bancos antigos automaticamente)
- core/servicos.py       regras de negócio (única porta de entrada da UI)
- core/boleto.py         código de barras e linha digitável FEBRABAN
- core/boleto_pdf.py     PDF dos boletos (reportlab)
- core/remessa.py        remessa CNAB 400 (modelo básico)
- core/importacao.py     CSV -> serviço
- core/exportacao.py     serviço -> CSV
- core/exportacao_xlsx.py serviço -> Excel (6 abas)
- ui/app.py, login.py, graficos.py   Tkinter (telas e gráficos em Canvas), só chamam o core

## Acesso e perfis
- No primeiro uso o app pede para criar o administrador; depois, todo acesso exige login.
- Senha: 8+ caracteres com letras e números (guardada só como hash). 5 erros seguidos bloqueiam o usuário por 5 min.
- admin: tudo, incluindo Usuários, Configurações e auditoria.
- operador: cadastros, despesas, cobranças, pagamentos, boletos e exportações.
- consulta: somente visualizar e exportar.
- Sempre há ao menos um administrador ativo (o app impede inativar ou rebaixar o último).
- Esqueceu a senha do único admin? Apague a tabela de usuários ou restaure um backup do condominio.db.

## Dashboard
Cobrado, recebido, em aberto, adimplência, despesas, inadimplência total, saldo do fundo; gráfico dos últimos
6 meses, despesas por categoria, inadimplência por faixa de atraso e maiores inadimplentes.

## Primeiro uso
1. Aba Configurações: preencha beneficiário, CNPJ, banco, agência, conta, carteira e o % do fundo de reserva.
2. Cadastre unidades e moradores; lance despesas; gere cobranças; emita boletos.

## Fundo de reserva
- Ao gerar cobranças, o fundo (% configurável, padrão 10%) é somado às despesas ordinárias e rateado.
- Despesas com categoria "Fundo de reserva" são saídas do fundo e não entram no rateio.
- Saldo = fundo das cobranças pagas − saídas do fundo.

## Importação CSV (; ou , )
- unidades:  numero;bloco;proprietario;fracao_ideal
- despesas:  competencia;descricao;categoria;valor
- moradores: unidade;bloco;nome;tipo;cpf;telefone;email   (tipo: proprietario | inquilino)

## Limites importantes
- Campo livre do boleto segue o layout do Bradesco (237). Outro banco: ajuste Boleto.campo_livre.
- Remessa CNAB 400 é um modelo: confira posições e códigos com o manual do seu banco antes de enviar.
- Antes de usar em produção, valide um boleto de teste com o banco (registro e leitura do código de barras).
