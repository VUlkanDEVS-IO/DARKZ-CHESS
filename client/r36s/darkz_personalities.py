from __future__ import annotations

import time

BOT_PROFILES = {
    "nova": {
        "name": "NOVA",
        "tagline": "A estrategista",
        "style": "Calma, precisa e observadora.",
        "lines": {
            "start": ("Vamos pensar alguns lances à frente.", "Boa partida. Cada casa importa."),
            "move": ("Desenvolvimento antes do ataque.", "A posição está ficando interessante."),
            "capture": ("Uma peça a menos para defender.", "Troca calculada."),
            "check": ("Xeque. Procure a saída com calma.", "Seu rei precisa de atenção."),
            "brilliant": ("Muito bem calculado!", "Esse lance mudou a posição."),
            "mistake": ("Há uma defesa mais forte nessa posição.", "Vale revisar esse lance."),
            "win": ("Estratégia concluída.", "Uma partida bem construída."),
            "loss": ("Você encontrou boas ideias. Continue treinando.", "Na próxima, vamos mais fundo."),
            "draw": ("Equilíbrio encontrado.", "Nenhum lado conseguiu vantagem decisiva.")
        }
    },
    "brasa": {
        "name": "BRASA",
        "tagline": "A atacante",
        "style": "Agressiva, energética e tática.",
        "lines": {
            "start": ("Vamos abrir essa posição!", "Prepare-se: gosto de iniciativa."),
            "move": ("Pressão no centro!", "Não vou deixar essa posição esfriar."),
            "capture": ("Essa peça já era!", "A troca abriu caminho."),
            "check": ("XEQUE! E agora?", "Seu rei entrou na mira."),
            "brilliant": ("Que lance! Essa foi bonita.", "Você calculou a tática inteira!"),
            "mistake": ("Essa peça ficou solta.", "Você deixou uma oportunidade passar."),
            "win": ("FOGO NO TABULEIRO!", "Ataque convertido em vitória."),
            "loss": ("Boa! Você segurou a pressão.", "Hoje o ataque não funcionou."),
            "draw": ("Ninguém cedeu terreno.", "Empate depois de muita luta.")
        }
    },
    "nox": {
        "name": "MESTRE NOX",
        "tagline": "O veterano",
        "style": "Reservado, paciente e didático.",
        "lines": {
            "start": ("Observe o tabuleiro antes de agir.", "O melhor lance nem sempre é o mais óbvio."),
            "move": ("A estrutura de peões conta uma história.", "Pequenas vantagens também vencem."),
            "capture": ("Uma decisão irreversível.", "Pense no equilíbrio material."),
            "check": ("O rei está em xeque.", "Primeiro resolva a ameaça."),
            "brilliant": ("Excelente visão.", "Um recurso difícil de encontrar."),
            "mistake": ("Revise as casas vulneráveis.", "A segurança das peças importa."),
            "win": ("Uma lição bem executada.", "O plano foi superior."),
            "loss": ("Toda derrota ensina algo.", "Revise o momento crítico."),
            "draw": ("Um resultado justo.", "A defesa sustentou a posição.")
        }
    }
}


class BotPersonality:
    def __init__(self, profile="nova", enabled=True, cooldown=8.0):
        self.profile = profile if profile in BOT_PROFILES else "nova"
        self.enabled = bool(enabled)
        self.cooldown = max(3.0, float(cooldown))
        self.last_spoke = 0.0
        self.counters = {}

    @property
    def data(self):
        return BOT_PROFILES[self.profile]

    def choose_line(self, event, context=None, now=None):
        if not self.enabled:
            return None
        event = str(event or "").lower()
        lines = self.data["lines"].get(event)
        if not lines:
            return None
        current = time.monotonic() if now is None else float(now)
        if self.last_spoke and current - self.last_spoke < self.cooldown:
            return None
        index = self.counters.get(event, 0) % len(lines)
        self.counters[event] = index + 1
        self.last_spoke = current
        return lines[index]
