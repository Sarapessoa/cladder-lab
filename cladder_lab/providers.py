"""Adaptadores HTTP e contabilização. Não há retries automáticos ou ferramentas externas."""

import json
import re
import urllib.error
import urllib.request
from decimal import Decimal, ROUND_CEILING

from .dataset import require


ENDPOINTS = {"openai": "https://api.openai.com/v1/responses",
             "deepseek": "https://api.deepseek.com/chat/completions"}


class ProviderError(RuntimeError):
    def __init__(self, details):
        self.details = details
        super().__init__(f"Falha no provedor: {details['kind']}; confira calls.jsonl")


def money_micro(usd):
    value = Decimal(str(usd))
    require(value.is_finite() and value > 0, "Orçamento deve ser positivo e finito")
    return int(value * 1_000_000)


def usd(micro):
    return f"{Decimal(micro) / 1_000_000:.6f}"


def micro_cost(terms):
    return int(sum((Decimal(tokens) * Decimal(rate) for tokens, rate in terms), Decimal(0)).to_integral_value(rounding=ROUND_CEILING))


def build_payload(model, messages, max_tokens):
    require(model["temperature"] == 0, "O protocolo exige temperatura zero")
    require(all(set(message) == {"role", "content"} and message["role"] in {"user", "assistant"}
                and isinstance(message["content"], str) for message in messages), "Mensagens inválidas")
    if model["provider"] == "openai":
        require(model["reasoning"] == {"effort": "none"}, "GPT-5.4 com temperatura configurável exige reasoning none")
        return {"model": model["model"], "input": messages, "temperature": 0,
                "reasoning": {"effort": "none"}, "max_output_tokens": max_tokens,
                "store": False, "service_tier": "default"}
    require(model["provider"] == "deepseek", "Provedor desconhecido")
    require(model["thinking"] == {"type": "disabled"}, "Thinking deve estar desativado")
    require(model["reasoning_effort"] == "none", "DeepSeek deve usar modo sem thinking")
    return {"model": model["model"], "messages": messages, "temperature": 0,
            "thinking": {"type": "disabled"}, "reasoning_effort": "none", "max_tokens": max_tokens, "stream": False}


def reserve_cost(messages, max_tokens, prices):
    # Texto apenas: cada byte é contado como um token, com folga para envelopes.
    # É uma reserva conservadora, não tokenização exata nem garantia da fatura.
    upper_input = sum(len(message["content"].encode("utf-8")) + 1024 for message in messages) + 1024
    require(upper_input < 200_000, "Entrada fora do regime de preço curto configurado")
    return micro_cost([(upper_input, prices["input"]), (max_tokens, prices["output"])])


def normalize_response(provider, raw, prices):
    usage = raw.get("usage")
    require(isinstance(usage, dict), "Resposta sem usage: custo indeterminado")
    def number(key, default=None, source=None):
        value = (usage if source is None else source).get(key, default)
        require(type(value) is int and value >= 0, f"Contagem inválida de tokens: {key}")
        return value
    base = number("prompt_tokens" if provider == "deepseek" else "input_tokens")
    output = number("completion_tokens" if provider == "deepseek" else "output_tokens")
    cached = created = 0
    if provider == "openai":
        details = usage.get("input_tokens_details") or {}
        cached = number("cached_tokens", 0, details)
        require(cached <= base, "Tokens de cache maiores que tokens de entrada")
        terms = [(base - cached, prices["input"]), (cached, prices["cached_input"]), (output, prices["output"])]
        blocks = [content for item in raw.get("output", []) if item.get("type") == "message"
                  for content in item.get("content", [])]
        text = "\n".join(block.get("text", "") for block in blocks if block.get("type") == "output_text")
        refusal = any(block.get("type") == "refusal" for block in blocks)
        complete = raw.get("status") == "completed" and not refusal and bool(text.strip())
        stop = raw.get("status")
        tier = raw.get("service_tier", "default")
        require(tier in {None, "default"}, "Tarifa inesperada na resposta OpenAI")
        total_input = base
    else:
        require(provider == "deepseek", "Provedor desconhecido")
        cached = number("prompt_cache_hit_tokens", 0)
        miss = number("prompt_cache_miss_tokens", base - cached)
        require(cached + miss == base, "Contagem de cache DeepSeek inconsistente")
        terms = [(miss, prices["input"]), (cached, prices["cached_input"]), (output, prices["output"])]
        choices = raw.get("choices", [])
        require(len(choices) == 1, "Esperada uma única resposta DeepSeek")
        message = choices[0]["message"]
        text = message.get("content") or ""
        require(isinstance(text, str), "Resposta DeepSeek não textual")
        require(not message.get("tool_calls"), "Chamada inesperada de ferramenta")
        stop = choices[0].get("finish_reason")
        refusal = bool(message.get("refusal")) or stop == "content_filter"
        complete = stop == "stop" and not refusal and bool(text.strip())
        total_input = base
    return {"text": text, "complete": complete, "stop_reason": stop, "refusal": refusal,
            "response_id": raw.get("id"), "model_returned": raw.get("model"),
            "system_fingerprint": raw.get("system_fingerprint"),
            "input_tokens": total_input, "output_tokens": output, "cached_input_tokens": cached,
            "cache_write_tokens": created, "estimated_cost_micro_usd": micro_cost(terms)}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ProviderError({"kind": "redirect_refused", "status": code})


def http_call(model, payload, key, timeout=180):
    provider = model["provider"]
    headers = {"Content-Type": "application/json", "User-Agent": "cladder-lab/1"}
    require(provider in ENDPOINTS, "Provedor não suportado")
    headers["Authorization"] = "Bearer " + key
    request = urllib.request.Request(ENDPOINTS[provider], data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = json.loads(response.read())
            return raw, {name: response.headers[name] for name in ("x-request-id", "request-id") if name in response.headers}
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace").replace(key, "[REDACTED]")
        body = re.sub(r"sk-[A-Za-z0-9_.*-]+", "[REDACTED]", body)
        raise ProviderError({"kind": "http_error", "status": error.code, "body": body}) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        # Não gravar repr(error), que pode conter dados do transporte/autenticação.
        raise ProviderError({"kind": type(error).__name__, "message": "Resposta ausente ou ilegível; resultado e cobrança podem ser indeterminados"}) from None
