"""Provedores da avaliação do teste: Z.ai (GLM-5.3) e DeepSeek.

`providers.py` é parte do protocolo congelado do piloto (GPT-5.4 + DeepSeek) e
não é alterado. Este módulo acrescenta a Z.ai e delega os demais provedores.
"""

import json
import re
import urllib.error
import urllib.request

from . import providers
from .dataset import require
from .providers import NoRedirect, ProviderError, micro_cost, reserve_cost  # noqa: F401 (reexportado)


ZAI_ENDPOINT = "https://api.z.ai/api/paas/v4/chat/completions"
# Tokens do template de chat do GLM que às vezes vazam no conteúdo (observado no piloto de validação).
# São removidos do texto visível; a resposta bruta permanece intacta em calls.jsonl.
ZAI_SPECIAL_TOKENS = re.compile(r"<\|(?:assistant|user|system|observation|endoftext)\|>")


def build_payload(model, messages, max_tokens):
    if model["provider"] != "zai":
        return providers.build_payload(model, messages, max_tokens)
    require(model["temperature"] == 0, "O protocolo exige temperatura zero")
    require(all(set(message) == {"role", "content"} and message["role"] in {"user", "assistant"}
                and isinstance(message["content"], str) for message in messages), "Mensagens inválidas")
    # GLM-5.3 não aceita thinking desativado; o protocolo usa o menor esforço aceito.
    require(model["thinking"] == {"type": "enabled"} and model["reasoning_effort"] == "low",
            "GLM-5.3 deve usar thinking habilitado com reasoning_effort low")
    require(model["do_sample"] is False, "GLM deve usar decodificação sem amostragem")
    return {"model": model["model"], "messages": messages, "temperature": 0, "do_sample": False,
            "thinking": {"type": "enabled"}, "reasoning_effort": "low", "max_tokens": max_tokens, "stream": False}


def normalize_response(provider, raw, prices):
    if provider != "zai":
        return providers.normalize_response(provider, raw, prices)
    usage = raw.get("usage")
    require(isinstance(usage, dict), "Resposta sem usage: custo indeterminado")
    def number(source, key, default=None):
        value = source.get(key, default)
        require(type(value) is int and value >= 0, f"Contagem inválida de tokens: {key}")
        return value
    base, output = number(usage, "prompt_tokens"), number(usage, "completion_tokens")
    cached = number(usage.get("prompt_tokens_details") or {}, "cached_tokens", 0)
    require(cached <= base, "Tokens de cache maiores que tokens de entrada")
    terms = [(base - cached, prices["input"]), (cached, prices["cached_input"]), (output, prices["output"])]
    choices = raw.get("choices", [])
    require(len(choices) == 1, "Esperada uma única resposta GLM")
    message = choices[0]["message"]
    original = message.get("content") or ""
    require(isinstance(original, str), "Resposta GLM não textual")
    text = ZAI_SPECIAL_TOKENS.sub("", original).strip()
    require(not message.get("tool_calls"), "Chamada inesperada de ferramenta")
    # Raciocínio oculto é preservado para auditoria, mas não entra no parser nem na conversa seguinte.
    hidden = message.get("reasoning_content") or ""
    require(isinstance(hidden, str), "reasoning_content não textual")
    stop = choices[0].get("finish_reason")
    refusal = stop == "sensitive"
    complete = stop == "stop" and bool(text.strip())
    return {"text": text, "complete": complete, "stop_reason": stop, "refusal": refusal,
            "response_id": raw.get("id"), "model_returned": raw.get("model"),
            "system_fingerprint": raw.get("system_fingerprint"),
            "input_tokens": base, "output_tokens": output, "cached_input_tokens": cached,
            "cache_write_tokens": 0, "hidden_reasoning": hidden,
            "removed_special_tokens": len(ZAI_SPECIAL_TOKENS.findall(original)), "estimated_cost_micro_usd": micro_cost(terms)}


def http_call(model, payload, key, timeout=180):
    if model["provider"] != "zai":
        return providers.http_call(model, payload, key, timeout)
    headers = {"Content-Type": "application/json", "User-Agent": "cladder-lab/1", "Authorization": "Bearer " + key}
    request = urllib.request.Request(ZAI_ENDPOINT, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = json.loads(response.read())
            return raw, {name: response.headers[name] for name in ("x-request-id", "request-id") if name in response.headers}
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace").replace(key, "[REDACTED]")
        body = re.sub(r"[A-Za-z0-9]{24,}\.[A-Za-z0-9]{8,}", "[REDACTED]", body)
        raise ProviderError({"kind": "http_error", "status": error.code, "body": body}) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        # Não gravar repr(error), que pode conter dados do transporte/autenticação.
        raise ProviderError({"kind": "transport_error", "message": "Resposta ausente ou ilegível; resultado e cobrança podem ser indeterminados"}) from None
