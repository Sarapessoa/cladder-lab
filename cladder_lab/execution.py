"""Histórico de chamadas em memória sob lock externo, com gravação durável.

O piloto permanece intacto. A avaliação final evita reler milhares de respostas
brutas a cada chamada; a retomada reconstrói o estado do mesmo JSONL auditável.

Chamadas simultâneas (várias threads) são permitidas: reserva, registro e baixa
acontecem sob uma trava interna; só a requisição HTTP fica fora dela. Reservas em
andamento contam para o teto, então a soma nunca o ultrapassa.
"""

import threading
import time

from .dataset import digest, json_bytes, require
from .experiment import append_event, ledger_state, now
from .model_api import build_payload, http_call, normalize_response, reserve_cost
from .providers import ProviderError, money_micro


class CallLedger:
    """Usar somente enquanto o processo detém run.lock do diretório."""

    def __init__(self, run_dir, plan, budget, transport=http_call):
        self.path = run_dir / "calls.jsonl"
        self.plan, self.settings, self.transport = plan, plan["settings"], transport
        self.budget = money_micro(budget["budget_usd"])
        self.authorization_sha256 = digest(json_bytes(budget))
        self.starts, self.finishes, self.known, self.unknown = ledger_state(self.path)
        self.in_flight, self.lock = 0, threading.Lock()
        models = {m["provider"]: m for m in plan["models"]}
        jobs = {j["job_id"]: j for j in plan["jobs"]}
        for call_id, event in self.starts.items():
            require(event["plan_sha256"] == plan["plan_sha256"], "Histórico pertence a outro plano")
            require(event.get("authorization_sha256") == self.authorization_sha256, "Autorização de custo alterada")
            job_id, stage = call_id.rsplit("/", 1)
            require(job_id in jobs and stage in ({"direct"} if jobs[job_id]["condition"] == "direct" else {"reasoning", "final"}),
                    "Chamada fora do plano")
            require(event["provider"] == jobs[job_id]["provider"] and
                    event["request_sha256"] == digest(json_bytes(event["request"])), "Solicitação registrada alterada")
            require(call_id in self.finishes and self.finishes[call_id].get("normalized") is not None,
                    "Chamada com resultado/custo indeterminado; revisar antes de retomar")
            previous = self.finishes[call_id]
            require(previous["cost_micro_usd"] == previous["normalized"]["estimated_cost_micro_usd"], "Custo registrado inconsistente")
            self.validate_response(models[event["provider"]], previous["normalized"], event["reserved_micro_usd"])
        require(self.known + self.unknown <= self.budget, "Histórico excede o teto autorizado")

    def call(self, model, call_id, messages, max_tokens, key):
        require(model["provider"] in self.settings["providers"], "Provedor não autorizado")
        payload = build_payload(model, messages, max_tokens)
        fingerprint = digest(json_bytes(payload))
        prices = self.settings["pricing_usd_per_million"][model["provider"]]
        with self.lock:
            # unknown = chamadas com resultado indeterminado (falhas); bloqueia novas chamadas.
            require(self.unknown == 0, "Chamada com resultado/custo indeterminado; revisar antes de continuar")
            if call_id in self.starts:
                require(self.starts[call_id]["request_sha256"] == fingerprint, "Retomada com solicitação diferente")
                require(call_id in self.finishes, "Chamada já em andamento; não repetir")
                previous = self.finishes[call_id]["normalized"]
                self.validate_response(model, previous, self.starts[call_id]["reserved_micro_usd"])
                return previous
            # Provedores cujo raciocínio oculto não é limitado por max_tokens recebem folga de saída na reserva.
            extra = self.settings.get("reservation_extra_output_tokens", {}).get(model["provider"], 0)
            reserved = reserve_cost(messages, max_tokens + extra, prices)
            require(self.known + self.unknown + self.in_flight + reserved <= self.budget,
                    "Orçamento insuficiente para reservar a próxima chamada; execução interrompida")
            started = {"event": "started", "call_id": call_id, "at_utc": now(),
                       "plan_sha256": self.plan["plan_sha256"], "authorization_sha256": self.authorization_sha256,
                       "provider": model["provider"], "model_requested": model["model"],
                       "request_sha256": fingerprint, "request": payload, "reserved_micro_usd": reserved}
            append_event(self.path, started)
            self.starts[call_id] = started
            self.in_flight += reserved
        start, raw = time.monotonic(), None
        try:
            raw, headers = self.transport(model, payload, key, self.settings["http_timeout_seconds"])
            normalized = normalize_response(model["provider"], raw, prices)
        except Exception as error:
            details = error.details if isinstance(error, ProviderError) else {
                "kind": type(error).__name__, "message": "Falha ao validar resposta; conferir saída bruta"}
            event = {"event": "finished", "call_id": call_id, "at_utc": now(),
                     "duration_seconds": round(time.monotonic() - start, 3), "raw_response": raw,
                     "error": details, "cost_micro_usd": None}
            with self.lock:
                append_event(self.path, event)
                self.finishes[call_id] = event
                self.in_flight -= reserved
                self.unknown += reserved
            raise RuntimeError(f"Chamada {call_id} falhou; reserva mantida, sem retry automático") from None
        event = {"event": "finished", "call_id": call_id, "at_utc": now(),
                 "duration_seconds": round(time.monotonic() - start, 3), "raw_response": raw,
                 "response_headers": headers, "normalized": normalized,
                 "cost_micro_usd": normalized["estimated_cost_micro_usd"]}
        with self.lock:
            append_event(self.path, event)
            self.finishes[call_id] = event
            self.in_flight -= reserved
            self.known += event["cost_micro_usd"]
        self.validate_response(model, normalized, reserved)
        return normalized

    @staticmethod
    def validate_response(model, response, reserved):
        require(response["model_returned"] in model.get("response_model_ids", [model["model"]]),
                "Provedor retornou outro modelo; não misturar resultados")
        require(response["estimated_cost_micro_usd"] <= reserved,
                "Custo informado excedeu a reserva; revisar antes de retomar")
