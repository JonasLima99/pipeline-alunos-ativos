"""Troca um código de aluno ou de pessoa por um identificador anônimo (decisão D4).

Usa HMAC-SHA256 com um segredo que fica fora do repositório, em variável de
ambiente. Sem o segredo, não dá para refazer o identificador nem testar valores
até acertar. Um hash simples, sem segredo, seria reversível por tentativa e
erro quando o conjunto de valores possíveis é pequeno.
"""
import hashlib
import hmac


def anonimizar(valor, segredo, prefixo=""):
    texto = str(valor).strip()
    if not texto:
        raise ValueError("não dá para anonimizar um valor vazio")
    if not segredo:
        raise ValueError("o segredo não pode ser vazio")

    assinatura = hmac.new(segredo.encode("utf-8"), texto.encode("utf-8"), hashlib.sha256)
    # 16 caracteres bastam como identificador e deixam as tabelas legíveis
    return prefixo + assinatura.hexdigest()[:16]
