# DARKZ CHESS Web

Cliente web estático que compartilha o backend oficial do DARKZ CHESS: darkz-chess-api.enzolas140.workers.dev.

## Implementado nesta primeira entrega
- DARK LOGIN: cadastro, login, sessão persistente e logout.
- Perfil com rating Rapid, vitórias, partidas classificadas e DARK POINTS.
- Matchmaking casual e ranqueado no servidor.
- Partidas ao vivo por WebSocket: sincronização do tabuleiro, lances validados no servidor, relógios, PGN, empate e desistência.
- Retomada de fila e partida após recarregar.
- PGN Studio: importar PGN e navegar pelos lances.
- Preferências visuais e layout responsivo.

## Limitações reais do backend atual
O Worker não oferece APIs de amigos, chat, convites, histórico completo ou recuperação de senha. A página Amigos informa isso sem fabricar dados. O treinador e a análise Stockfish do cliente Python/R36S ainda não foram portados para WebAssembly.

## Segurança WebSocket
Browsers não permitem definir Authorization manualmente na abertura de WebSocket. O site envia a sessão em um subprotocolo darkz-auth seguido do token; o Worker valida a mesma sessão e negocia o subprotocolo público darkz-v1. O token não vai na URL.

## GitHub Pages
O workflow deploy-web.yml publica o conteúdo desta pasta no Pages quando há push na branch feature/darkz-chess-web-pages.
